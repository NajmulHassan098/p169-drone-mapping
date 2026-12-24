"""RQ worker entrypoint that reconciles in-flight jobs on startup."""

from __future__ import annotations

import logging

from redis import Redis
from rq import Queue, Worker

from app.config import settings
from app.db.session import SessionLocal
from app.reconstruction.nodeodm import build_engine
from app.storage.local import build_storage
from app.worker.tasks import reconcile_active_jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("p169.worker")


def main() -> None:
    logger.info("Starting P169 worker (queue=%s, nodeodm=%s:%s)", settings.rq_queue_name, settings.nodeodm_host, settings.nodeodm_port)
    storage = build_storage(settings.storage_root)
    engine = build_engine()

    with SessionLocal() as db:
        recovered = reconcile_active_jobs(db, storage, engine)
        if recovered:
            logger.info("Reconciled %d in-flight job(s): %s", len(recovered), recovered)

    redis_conn = Redis.from_url(settings.redis_url)
    queue = Queue(settings.rq_queue_name, connection=redis_conn)
    worker = Worker([queue], connection=redis_conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
