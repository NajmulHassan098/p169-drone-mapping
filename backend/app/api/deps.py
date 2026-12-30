"""FastAPI dependency providers (easy to override in pytest)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from redis import Redis
from rq import Queue

from app.config import settings
from app.reconstruction.base import ReconstructionEngine
from app.reconstruction.nodeodm import build_engine
from app.storage.base import StorageBackend
from app.storage.local import build_storage
from app.worker.tasks import execute_job
from app.auth.security import get_current_user
from app.db.models import User
from app.db.session import get_db


def get_storage() -> StorageBackend:
    return build_storage(settings.storage_root)


def get_engine() -> ReconstructionEngine:
    return build_engine()


def enqueue_job_rq(job_id: str) -> str:
    redis_conn = Redis.from_url(settings.redis_url)
    queue = Queue(settings.rq_queue_name, connection=redis_conn)
    rq_job = queue.enqueue(execute_job, job_id, job_timeout="6h")
    return str(rq_job.id)


def enqueue_job_local_thread(job_id: str) -> str:
    """
    Option C hybrid helper: runs the exact same execute_job() in a background thread
    when connecting from a dev laptop to a remote NodeODM instance without local Redis.
    Never runs reconstruction inside the HTTP request thread.
    """
    thread_name = f"p169-local-job-{job_id[:8]}"
    thread = threading.Thread(
        target=execute_job,
        args=(job_id,),
        name=thread_name,
        daemon=True,
    )
    thread.start()
    return thread_name


def get_job_enqueuer() -> Callable[[str], str]:
    mode = settings.job_runner_mode.strip().lower()
    if mode == "local_thread":
        return enqueue_job_local_thread
    return enqueue_job_rq


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    return get_current_user(db, request)
