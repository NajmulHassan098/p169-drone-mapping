"""Tests for owner-only PDF project reports."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Job
from app.storage.local import LocalDiskStorage
from app.worker.tasks import execute_job
from tests.conftest import FakeEngine
from tests.test_jobs_and_recovery import _create_ready_project


def _create_reportable_job(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
    *,
    fail: bool,
) -> tuple[str, str]:
    project_id = _create_ready_project(client, with_gps=True)
    response = client.post(
        f"/api/v1/projects/{project_id}/jobs",
        json={
            "requested_outputs": ["orthomosaic", "dsm", "pointcloud"],
            "engine_options": {},
        },
    )
    assert response.status_code == 202
    job_id = response.json()["id"]
    fake_engine.fail_on_create = fail
    execute_job(job_id, db=db_session, storage=storage, engine=fake_engine, poll_interval_s=0)
    return project_id, job_id


def test_project_report_includes_stored_failed_job_details(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    project_id, job_id = _create_reportable_job(
        client,
        db_session,
        storage,
        fake_engine,
        fail=True,
    )
    job = db_session.get(Job, job_id)
    assert job is not None
    assert job.state == "failed"
    assert job.error_message

    response = client.get(f"/api/v1/projects/{project_id}/report")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert b"EngineError: Engine crashed while accepting task." in response.content
    assert b"Requested outputs" in response.content
    assert b"Accuracy was not evaluated." in response.content


def test_project_report_lists_outputs_with_files_in_storage(
    client: TestClient,
    db_session: Session,
    storage: LocalDiskStorage,
    fake_engine: FakeEngine,
) -> None:
    project_id, _ = _create_reportable_job(
        client,
        db_session,
        storage,
        fake_engine,
        fail=False,
    )

    response = client.get(f"/api/v1/projects/{project_id}/report")

    assert response.status_code == 200
    assert b"Available; file exists in storage." in response.content
    assert b"orthomosaic" in response.content


def test_project_report_marks_missing_persisted_data(
    client: TestClient,
) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "Empty Report Project"},
    ).json()

    response = client.get(f"/api/v1/projects/{project['id']}/report")

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert b"Not available" in response.content
    assert b"no uploaded image records are stored" in response.content
    assert b"no validation run is stored" in response.content
    assert b"no processing jobs are stored" in response.content
    assert b"no output records are stored" in response.content
    assert b"Accuracy was not evaluated." in response.content


def test_another_user_cannot_download_project_report(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "Private Report"},
    ).json()

    second_user = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Second User",
            "email": "report-second@example.com",
            "organisation": "Test Org",
            "password": "SecurePass123!",
            "confirm_password": "SecurePass123!",
        },
    )
    assert second_user.status_code == 201

    response = client.get(f"/api/v1/projects/{project['id']}/report")

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."
