"""Tests for full job lifecycle, engine failure, cancel/retry, and worker restart recovery."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Job
from app.reconstruction.base import EngineTaskStatus
from app.storage.local import LocalDiskStorage
from app.worker.tasks import execute_job, reconcile_active_jobs
from tests.conftest import FakeEngine, make_jpeg_bytes


def _create_ready_project(client: TestClient, *, with_gps: bool = True) -> str:
    proj = client.post("/api/v1/projects", json={"name": "Bridge Survey"}).json()
    pid = proj["id"]
    coords = [(33.746, 72.787), (33.7465, 72.7875), (33.747, 72.788)]
    for i, color in enumerate(((10, 20, 30), (40, 50, 60), (70, 80, 90))):
        data = make_jpeg_bytes(color=color, gps_lat_lon=coords[i] if with_gps else None)
        init = client.post(
            f"/api/v1/projects/{pid}/uploads/init",
            json={"filename": f"photo_{i}.jpg", "total_size_bytes": len(data), "chunk_size_bytes": len(data)},
        ).json()
        client.put(f"/api/v1/projects/{pid}/uploads/{init['id']}/chunks/0", content=data)
        client.post(f"/api/v1/projects/{pid}/uploads/{init['id']}/complete")
    return pid


def test_full_job_run_logs_and_download(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
    queued_job_ids: list[str],
) -> None:
    pid = _create_ready_project(client, with_gps=True)
    resp = client.post(
        f"/api/v1/projects/{pid}/jobs",
        json={"requested_outputs": ["orthomosaic", "dsm", "dtm", "pointcloud"]},
    )
    assert resp.status_code == 202
    job_id = resp.json()["id"]
    assert queued_job_ids == [job_id]

    execute_job(job_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["state"] == "complete"
    assert job["progress_pct"] == 100
    assert job["registered_image_count"] == 3
    assert job["disk_used_mb"] is not None

    logs = client.get(f"/api/v1/jobs/{job_id}/logs").json()
    assert any("Reconstructed 3 images" in entry["message"] for entry in logs)

    outputs = client.get(f"/api/v1/projects/{pid}/outputs").json()
    assert len(outputs) == 4
    assert all(o["available"] is True for o in outputs)

    ortho_id = next(o["id"] for o in outputs if o["output_type"] == "orthomosaic")
    dl = client.get(f"/api/v1/outputs/{ortho_id}/download")
    assert dl.status_code == 200
    assert dl.content.startswith(b"II*\x00")


def test_missing_gps_marks_georef_outputs_unavailable_honestly(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    fake_engine.produce_georef = False
    pid = _create_ready_project(client, with_gps=False)
    job_id = client.post(
        f"/api/v1/projects/{pid}/jobs",
        json={"requested_outputs": ["orthomosaic", "dsm", "dtm", "pointcloud"]},
    ).json()["id"]

    execute_job(job_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)

    outputs = client.get(f"/api/v1/projects/{pid}/outputs").json()
    ortho = next(o for o in outputs if o["output_type"] == "orthomosaic")
    pc = next(o for o in outputs if o["output_type"] == "pointcloud")
    assert ortho["available"] is False
    assert "gps" in ortho["unavailable_reason"].lower()
    assert pc["available"] is True


def test_engine_failure_and_retry(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    pid = _create_ready_project(client, with_gps=True)
    job_id = client.post(f"/api/v1/projects/{pid}/jobs", json={}).json()["id"]

    fake_engine.fail_on_create = True
    execute_job(job_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)

    failed = client.get(f"/api/v1/jobs/{job_id}").json()
    assert failed["state"] == "failed"
    assert "crashed" in failed["error_message"].lower()

    retry_resp = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert retry_resp.status_code == 202
    retry_id = retry_resp.json()["id"]
    assert retry_resp.json()["attempt_number"] == 2

    fake_engine.fail_on_create = False
    execute_job(retry_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)
    assert client.get(f"/api/v1/jobs/{retry_id}").json()["state"] == "complete"


def test_cancel_queued_job(client: TestClient) -> None:
    pid = _create_ready_project(client, with_gps=True)
    job_id = client.post(f"/api/v1/projects/{pid}/jobs", json={}).json()["id"]
    resp = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert resp.status_code == 200
    assert resp.json()["state"] == "cancelled"
    assert resp.json()["cancel_requested"] is True


def test_worker_restart_reconciliation_recovers_in_flight_job(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    pid = _create_ready_project(client, with_gps=True)
    job_id = client.post(
        f"/api/v1/projects/{pid}/jobs",
        json={"requested_outputs": ["orthomosaic", "pointcloud"]},
    ).json()["id"]

    # Simulate worker crash right after submitting task to NodeODM.
    job = db_session.get(Job, job_id)
    assert job is not None
    job.state = "running"
    job.engine_task_id = "existing-nodeodm-uuid"
    db_session.commit()

    fake_engine.task_status = EngineTaskStatus(state="complete", progress_pct=100)
    recovered = reconcile_active_jobs(db_session, storage, fake_engine)
    assert job_id in recovered

    after = client.get(f"/api/v1/jobs/{job_id}").json()
    assert after["state"] == "complete"
    assert after["engine_task_id"] == "existing-nodeodm-uuid"


def test_worker_restart_marks_unsubmitted_running_job_failed(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    pid = _create_ready_project(client, with_gps=True)
    job_id = client.post(f"/api/v1/projects/{pid}/jobs", json={}).json()["id"]

    job = db_session.get(Job, job_id)
    assert job is not None
    job.state = "running"
    job.engine_task_id = None
    db_session.commit()

    recovered = reconcile_active_jobs(db_session, storage, fake_engine)
    assert job_id in recovered
    after = client.get(f"/api/v1/jobs/{job_id}").json()
    assert after["state"] == "failed"
    assert "restarted before the job was submitted" in after["error_message"].lower()
