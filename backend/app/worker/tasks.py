"""RQ job execution and worker/engine restart recovery logic."""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Job, JobLog, Project, UploadedFile
from app.db.session import SessionLocal
from app.reconstruction.base import EngineError, ReconstructionEngine
from app.reconstruction.nodeodm import build_engine
from app.reconstruction.service import build_verified_options, catalogue_downloaded_outputs
from app.storage.base import StorageBackend
from app.storage.local import build_storage

_REGISTERED_RE = re.compile(r"Reconstructed\s+(\d+)\s+images", re.IGNORECASE)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _append_log(db: Session, job_id: str, message: str, *, level: str = "info", source: str = "worker") -> None:
    db.add(JobLog(job_id=job_id, level=level, source=source, message=message[:4000]))
    db.commit()


def _parse_registered_images(log_lines: list[str]) -> int | None:
    for line in reversed(log_lines):
        m = _REGISTERED_RE.search(line)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                return None
    return None


def _current_process_ram_mb() -> float | None:
    try:
        import psutil

        return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
    except Exception:  # noqa: BLE001
        return None


def _poll_and_finalize(
    db: Session,
    storage: StorageBackend,
    engine: ReconstructionEngine,
    job: Job,
    project: Project,
    *,
    poll_interval_s: float,
    max_polls: int | None = None,
) -> None:
    """Poll an already-submitted engine task until terminal state, cancel, or download outputs."""
    assert job.engine_task_id is not None
    log_offset = 0
    collected_logs: list[str] = []
    polls = 0

    while True:
        db.refresh(job)
        if job.cancel_requested:
            _append_log(db, job.id, "Cancellation requested; notifying engine...")
            try:
                engine.cancel_task(job.engine_task_id)
            except EngineError as exc:
                _append_log(db, job.id, f"Engine cancel warning: {exc}", level="warn")
            job.state = "cancelled"
            job.ended_at = _utcnow()
            project.status = "draft"
            db.commit()
            _append_log(db, job.id, "Job marked cancelled.")
            return

        status = engine.get_status(job.engine_task_id)
        job.progress_pct = status.progress_pct
        if status.state in ("queued", "running"):
            job.state = "running" if status.state == "running" else "queued"
        db.commit()

        try:
            new_lines = engine.get_logs(job.engine_task_id, line_offset=log_offset)
            for line in new_lines:
                _append_log(db, job.id, line, source="engine")
                collected_logs.append(line)
            log_offset += len(new_lines)
        except EngineError as exc:
            _append_log(db, job.id, f"Could not fetch engine logs: {exc}", level="warn")

        if status.state == "complete":
            _append_log(db, job.id, "Reconstruction complete. Downloading outputs...")
            raw_prefix = f"{project.id}/outputs/raw/{job.id}"
            raw_dir = storage.resolve_local_path(raw_prefix)
            engine.download_assets(job.engine_task_id, raw_dir)

            # Save plain-text log file in project logs/ directory too.
            storage.write_bytes(
                f"{project.id}/logs/job_{job.id}.log",
                "\n".join(collected_logs).encode("utf-8"),
            )

            outputs = catalogue_downloaded_outputs(project, job, raw_dir, raw_prefix)
            for out in outputs:
                db.add(out)

            reg = _parse_registered_images(collected_logs)
            if reg is not None:
                job.registered_image_count = reg
            job.disk_used_mb = round(
                storage.directory_size_bytes(project.id) / (1024 * 1024), 2
            )
            # Note: measures worker RSS only; container peak RAM is measured via docker stats in Phase 1/5.
            if job.peak_ram_mb is None:
                job.peak_ram_mb = _current_process_ram_mb()
            job.progress_pct = 100
            job.state = "complete"
            job.ended_at = _utcnow()
            project.status = "complete"
            db.commit()
            _append_log(db, job.id, f"Saved {sum(1 for o in outputs if o.available)} output(s).")
            return

        if status.state == "failed":
            job.state = "failed"
            job.error_message = status.error_message or "NodeODM reported task failure."
            job.ended_at = _utcnow()
            project.status = "failed"
            db.commit()
            _append_log(db, job.id, job.error_message, level="error")
            return

        if status.state == "cancelled":
            job.state = "cancelled"
            job.ended_at = _utcnow()
            project.status = "draft"
            db.commit()
            _append_log(db, job.id, "Engine reported task was cancelled.")
            return

        polls += 1
        if max_polls is not None and polls >= max_polls:
            return
        time.sleep(poll_interval_s)


def execute_job(
    job_id: str,
    *,
    db: Session | None = None,
    storage: StorageBackend | None = None,
    engine: ReconstructionEngine | None = None,
    poll_interval_s: float | None = None,
) -> None:
    """RQ entry point: run or resume a reconstruction job."""
    owns_db = db is None
    session = db or SessionLocal()
    store = storage or build_storage(settings.storage_root)
    eng = engine or build_engine()
    interval = poll_interval_s if poll_interval_s is not None else settings.nodeodm_poll_interval_seconds

    try:
        job = session.get(Job, job_id)
        if not job:
            return
        project = session.get(Project, job.project_id)
        if not project:
            return

        if job.cancel_requested:
            job.state = "cancelled"
            job.ended_at = _utcnow()
            session.commit()
            return

        # Re-attach if engine_task_id was already saved before a worker crash/restart.
        if job.engine_task_id:
            _append_log(session, job.id, f"Reattaching to existing engine task {job.engine_task_id}.")
            _poll_and_finalize(session, store, eng, job, project, poll_interval_s=interval)
            return

        valid_files = list(
            session.scalars(
                select(UploadedFile).where(
                    UploadedFile.project_id == project.id,
                    UploadedFile.is_valid.is_(True),
                    UploadedFile.is_duplicate.is_(False),
                )
            ).all()
        )
        image_paths = [store.resolve_local_path(f.storage_key) for f in valid_files]
        if len(image_paths) < settings.min_images_for_reconstruction:
            raise EngineError(
                f"Only {len(image_paths)} valid images available; need at least "
                f"{settings.min_images_for_reconstruction}."
            )

        job.state = "running"
        job.started_at = _utcnow()
        job.input_image_count = len(image_paths)
        project.status = "processing"
        session.commit()

        live_options = eng.get_options()
        verified_options = build_verified_options(
            live_options,
            job.requested_outputs,
            job.engine_options,
        )
        job.engine_options = verified_options
        session.commit()

        _append_log(
            session,
            job.id,
            f"Submitting {len(image_paths)} image(s) to {eng.engine_name} with verified options {verified_options}.",
        )
        # Persist engine_task_id immediately so worker restarts never lose track of the job.
        engine_task_id = eng.create_task(image_paths, verified_options)
        job.engine_task_id = engine_task_id
        session.commit()
        _append_log(session, job.id, f"Engine task created: {engine_task_id}")

        _poll_and_finalize(session, store, eng, job, project, poll_interval_s=interval)

    except Exception as exc:  # noqa: BLE001
        job = session.get(Job, job_id)
        if job and job.state not in ("complete", "cancelled"):
            job.state = "failed"
            job.error_message = f"{type(exc).__name__}: {exc}"
            job.ended_at = _utcnow()
            project = session.get(Project, job.project_id)
            if project:
                project.status = "failed"
            session.commit()
            _append_log(session, job.id, job.error_message, level="error")
    finally:
        if owns_db:
            session.close()


def reconcile_active_jobs(
    db: Session,
    storage: StorageBackend,
    engine: ReconstructionEngine,
) -> list[str]:
    """
    Recover jobs left in 'running' or 'queued' state after a worker or engine restart.

    - If engine_task_id is missing and state was 'running', mark failed with a clear message.
    - If engine_task_id exists, query the engine:
      - If still running/queued, leave ready to resume polling.
      - If complete/failed/cancelled, finalize immediately.
      - If engine unreachable, log warning and leave state intact for retry/manual inspection.
    """
    recovered_ids: list[str] = []
    stale_jobs = list(
        db.scalars(select(Job).where(Job.state.in_(["running", "queued"]))).all()
    )
    for job in stale_jobs:
        project = db.get(Project, job.project_id)
        if not project:
            continue

        if job.state == "running" and not job.engine_task_id:
            job.state = "failed"
            job.error_message = (
                "Worker restarted before the job was submitted to the engine. Please click Retry."
            )
            job.ended_at = _utcnow()
            project.status = "failed"
            db.commit()
            _append_log(db, job.id, job.error_message, level="error")
            recovered_ids.append(job.id)
            continue

        if not job.engine_task_id:
            continue

        try:
            _poll_and_finalize(
                db,
                storage,
                engine,
                job,
                project,
                poll_interval_s=0,
                max_polls=1,
            )
            recovered_ids.append(job.id)
        except EngineError as exc:
            _append_log(
                db,
                job.id,
                f"Startup reconciliation could not reach engine yet: {exc}",
                level="warn",
            )
    return recovered_ids
