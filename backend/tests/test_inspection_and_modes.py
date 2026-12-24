"""Tests for Option C local_thread runner mode and honest inspection endpoints."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import enqueue_job_local_thread, enqueue_job_rq, get_job_enqueuer
from app.config import settings
from app.storage.local import LocalDiskStorage
from app.worker.tasks import execute_job
from tests.conftest import FakeEngine, make_jpeg_bytes


def _seed_complete_project(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> tuple[str, list[dict]]:
    proj = client.post("/api/v1/projects", json={"name": "Inspection Test"}).json()
    pid = proj["id"]
    for i, color in enumerate(((10, 20, 30), (40, 50, 60), (70, 80, 90))):
        data = make_jpeg_bytes(color=color, gps_lat_lon=(33.746 + i * 0.001, 72.787 + i * 0.001))
        init = client.post(
            f"/api/v1/projects/{pid}/uploads/init",
            json={"filename": f"img_{i}.jpg", "total_size_bytes": len(data), "chunk_size_bytes": len(data)},
        ).json()
        client.put(f"/api/v1/projects/{pid}/uploads/{init['id']}/chunks/0", content=data)
        client.post(f"/api/v1/projects/{pid}/uploads/{init['id']}/complete")
    job_id = client.post(
        f"/api/v1/projects/{pid}/jobs",
        json={"requested_outputs": ["orthomosaic", "dsm", "pointcloud"]},
    ).json()["id"]
    execute_job(job_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)
    outputs = client.get(f"/api/v1/projects/{pid}/outputs").json()
    return pid, outputs


def test_job_runner_mode_selection() -> None:
    with patch.object(settings, "job_runner_mode", "local_thread"):
        assert get_job_enqueuer() is enqueue_job_local_thread
    with patch.object(settings, "job_runner_mode", "rq"):
        assert get_job_enqueuer() is enqueue_job_rq


def test_health_reports_job_runner_mode(client: TestClient) -> None:
    with patch.object(settings, "job_runner_mode", "local_thread"):
        resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["job_runner_mode"] == "local_thread"
    assert body["redis"]["required"] is False


def test_output_info_tile_and_points_behave_honestly(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    _, outputs = _seed_complete_project(client, db_session, storage, fake_engine)
    ortho = next(o for o in outputs if o["output_type"] == "orthomosaic")
    pc = next(o for o in outputs if o["output_type"] == "pointcloud")

    # Wrong output type for tiles/points returns 400.
    assert client.get(f"/api/v1/outputs/{pc['id']}/tiles/10/512/512.png").status_code == 400
    assert client.get(f"/api/v1/outputs/{ortho['id']}/points").status_code == 400
    assert client.get(f"/api/v1/outputs/{ortho['id']}/tiles/99/0/0.png").status_code == 400

    # When GDAL / rasterio / laspy are absent, backend returns honest 501 (never fake data).
    with patch("app.inspection.rasters.shutil.which", return_value=None):
        info_resp = client.get(f"/api/v1/outputs/{ortho['id']}/info")
        assert info_resp.status_code == 501
        assert "gdal" in info_resp.json()["detail"].lower()

    tile_resp = client.get(f"/api/v1/outputs/{ortho['id']}/tiles/10/512/512.png")
    assert tile_resp.status_code in (200, 501)

    pts_resp = client.get(f"/api/v1/outputs/{pc['id']}/points")
    assert pts_resp.status_code in (200, 501)
