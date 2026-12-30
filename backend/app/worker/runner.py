"""RQ worker entrypoint that reconciles in-flight jobs on startup."""

from __future__ import annotations

import logging

from redis import Redis
from rq import Queue, Worker
from sqlalchemy import select

from app.config import settings
from app.db.session import SessionLocal
from app.db.models import Job
from app.reconstruction.nodeodm import build_engine
from app.storage.local import build_storage
from app.worker.tasks import execute_job, reconcile_active_jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("p169.worker")


def main() -> None:
    logger.info("Starting P169 worker (queue=%s, nodeodm=%s:%s)", settings.rq_queue_name, settings.nodeodm_host, settings.nodeodm_port)
    storage = build_storage(settings.storage_root)
    engine = build_engine()

    with SessionLocal() as db:
        active_job_ids = [
            str(job_id)
            for job_id in db.scalars(
                select(Job.id).where(Job.state.in_(["running", "queued"]))
            ).all()
        ]
        recovered = reconcile_active_jobs(db, storage, engine)
        if recovered:
            logger.info("Reconciled %d in-flight job(s): %s", len(recovered), recovered)

    redis_conn = Redis.from_url(settings.redis_url)
    queue = Queue(settings.rq_queue_name, connection=redis_conn)
    for job_id in active_job_ids:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if job and job.state in ("running", "queued") and job.engine_task_id:
                queue.enqueue(execute_job, job.id, job_timeout="6h")
                logger.info("Requeued active job %s after reconciliation", job.id)
    worker = Worker([queue], connection=redis_conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
