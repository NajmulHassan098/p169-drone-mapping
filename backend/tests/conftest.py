"""Shared pytest fixtures using temp SQLite, temp local storage, and a fake engine."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from PIL.TiffImagePlugin import IFDRational
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_engine, get_job_enqueuer, get_storage
from app.db.session import Base, get_db
from app.main import create_app
from app.reconstruction.base import EngineError, EngineTaskStatus, ReconstructionEngine
from app.storage.local import LocalDiskStorage


class FakeEngine(ReconstructionEngine):
    engine_name = "fake-nodeodm"

    def __init__(self) -> None:
        self.reachable = True
        self.fail_on_create = False
        self.task_status = EngineTaskStatus(state="complete", progress_pct=100)
        self.logs: list[str] = [
            "Running SfM",
            "Reconstructed 3 images",
            "Done",
        ]
        self.cancelled_tasks: list[str] = []
        self.created_tasks: list[tuple[str, list[Path], dict[str, Any]]] = []
        self.produce_georef = True

    def health_check(self) -> dict[str, Any]:
        if not self.reachable:
            return {"reachable": False, "engine": self.engine_name, "error": "Offline"}
        return {"reachable": True, "engine": self.engine_name, "version": "test"}

    def get_options(self) -> list[dict[str, Any]]:
        return [
            {"name": "dsm", "type": "bool", "value": False},
            {"name": "dtm", "type": "bool", "value": False},
            {"name": "pc-classify", "type": "bool", "value": False},
            {"name": "pc-las", "type": "bool", "value": False},
        ]

    def create_task(self, image_paths: list[Path], options: dict[str, Any]) -> str:
        if self.fail_on_create:
            raise EngineError("Engine crashed while accepting task.")
        task_id = f"fake-task-{len(self.created_tasks) + 1}"
        self.created_tasks.append((task_id, image_paths, options))
        return task_id

    def get_status(self, engine_task_id: str) -> EngineTaskStatus:
        if not self.reachable:
            raise EngineError("Engine unreachable.")
        return self.task_status

    def get_logs(self, engine_task_id: str, line_offset: int = 0) -> list[str]:
        return self.logs[line_offset:]

    def cancel_task(self, engine_task_id: str) -> bool:
        self.cancelled_tasks.append(engine_task_id)
        return True

    def download_assets(self, engine_task_id: str, dest_dir: Path) -> list[Path]:
        files: list[Path] = []
        if self.produce_georef:
            ortho = dest_dir / "odm_orthophoto" / "odm_orthophoto.tif"
            dsm = dest_dir / "odm_dem" / "dsm.tif"
            dtm = dest_dir / "odm_dem" / "dtm.tif"
            for p in (ortho, dsm, dtm):
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"II*\x00fake-tiff-bytes-for-unit-test")
                files.append(p)
        laz = dest_dir / "odm_georeferencing" / "odm_georeferenced_model.laz"
        laz.parent.mkdir(parents=True, exist_ok=True)
        laz.write_bytes(b"LASFfake-laz-bytes")
        files.append(laz)
        return files


def make_jpeg_bytes(
    *,
    width: int = 800,
    height: int = 600,
    color: tuple[int, int, int] = (100, 140, 180),
    gps_lat_lon: tuple[float, float] | None = None,
) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    exif_bytes = b""
    if gps_lat_lon is not None:
        lat, lon = gps_lat_lon
        exif = img.getexif()
        lat_ref = "N" if lat >= 0 else "S"
        lon_ref = "E" if lon >= 0 else "W"

        def to_dms(val: float):
            v = abs(val)
            d = int(v)
            m = int((v - d) * 60)
            s = (v - d - m / 60) * 3600
            return (IFDRational(d, 1), IFDRational(m, 1), IFDRational(int(round(s * 1000)), 1000))

        # Populate GPSInfo IFD (tag 34853)
        gps_ifd = exif.get_ifd(34853)
        gps_ifd[1] = lat_ref
        gps_ifd[2] = to_dms(lat)
        gps_ifd[3] = lon_ref
        gps_ifd[4] = to_dms(lon)
        exif[271] = "TestCam"
        exif[272] = "ModelX"
        exif_bytes = exif.tobytes()

    if exif_bytes:
        img.save(buf, format="JPEG", exif=exif_bytes)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture()
def storage(tmp_path: Path) -> LocalDiskStorage:
    return LocalDiskStorage(tmp_path / "projects")


@pytest.fixture()
def fake_engine() -> FakeEngine:
    return FakeEngine()


@pytest.fixture()
def db_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def queued_job_ids() -> list[str]:
    return []


@pytest.fixture()
def client(
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
    queued_job_ids: list[str],
) -> TestClient:
    app = create_app()

    def _override_db():
        yield db_session

    def _fake_enqueue(job_id: str) -> str:
        queued_job_ids.append(job_id)
        return f"rq-{len(queued_job_ids)}"

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_engine] = lambda: fake_engine
    app.dependency_overrides[get_job_enqueuer] = lambda: _fake_enqueue
    test_client = TestClient(app)
    csrf = test_client.get("/api/v1/auth/csrf").json()["csrf_token"]
    test_client.headers.update({"X-CSRF-Token": csrf})
    signup = test_client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "organisation": "Test Organisation",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert signup.status_code == 201
    return test_client
