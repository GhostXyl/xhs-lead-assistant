from uuid import UUID

import redis
from rq import Queue
from rq.job import Job
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from ...db import SessionLocal
from ...models import BackgroundJob, OutboxEvent, utc_now


def enqueue_background_job(
    db,
    job_type: str,
    idempotency_key: str,
    payload: dict,
    queue_name: str,
    org_id,
) -> BackgroundJob:
    existing = db.scalar(select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key))
    if existing:
        return existing
    job = BackgroundJob(
        org_id=org_id,
        job_type=job_type,
        queue_name=queue_name,
        idempotency_key=idempotency_key,
        payload=payload,
        result={},
    )
    db.add(job)
    db.flush()
    db.add(
        OutboxEvent(
            org_id=org_id,
            event_type=job_type,
            aggregate_id=str(job.id),
            payload={"job_id": str(job.id)},
        )
    )
    return job


def dispatch_outbox_once(
    session_factory: sessionmaker = SessionLocal,
    redis_url: str | None = None,
    queue_prefix: str = "",
) -> int:
    from ...config import get_settings

    session = session_factory()
    connection = redis.Redis.from_url(redis_url or get_settings().redis_url)
    published = 0
    try:
        statement = (
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending", OutboxEvent.available_at <= utc_now())
            .order_by(OutboxEvent.created_at)
            .limit(100)
        )
        if session.bind.dialect.name == "postgresql":
            statement = statement.with_for_update(skip_locked=True)
        events = session.scalars(statement).all()
        for event in events:
            job = session.get(BackgroundJob, UUID(event.aggregate_id))
            if not job:
                event.status = "failed"
                continue
            queue = Queue(f"{queue_prefix}{job.queue_name}", connection=connection)
            try:
                Job.fetch(str(job.id), connection=connection)
            except Exception:
                queue.enqueue(
                    "app.workers.jobs.execute_job",
                    str(job.id),
                    job_id=str(job.id),
                    job_timeout=300,
                    result_ttl=3600,
                )
            job.rq_job_id = str(job.id)
            job.status = "queued"
            event.status = "published"
            event.published_at = utc_now()
            published += 1
        session.commit()
        return published
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
