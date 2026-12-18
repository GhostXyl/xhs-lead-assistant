import os

import pytest
import redis
from rq import Queue
from rq.job import Job

from app.models import BackgroundJob, OutboxEvent
from app.services.jobs.service import dispatch_outbox_once, enqueue_background_job
from tests.conftest import IS_SQLITE, TestingSessionLocal

pytestmark = pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Outbox recovery requires Linux Redis/RQ")


def test_outbox_redispatches_after_commit_crash_without_duplicate_redis_job(db, admin_user, organization):
    redis_url = "redis://localhost:6379/15"
    connection = redis.Redis.from_url(redis_url)
    connection.flushdb()
    queue_prefix = "stage7_recovery_"
    job = enqueue_background_job(
        db,
        "import",
        "stage7-outbox-commit-crash",
        {},
        "imports",
        org_id=organization.id,
    )
    db.commit()
    event = db.query(OutboxEvent).filter_by(aggregate_id=str(job.id)).one()

    class CommitCrashSession:
        def __init__(self):
            self.session = TestingSessionLocal()

        def __getattr__(self, name):
            return getattr(self.session, name)

        def commit(self):
            raise RuntimeError("Synthetic commit crash after Redis enqueue")

        def rollback(self):
            self.session.rollback()

        def close(self):
            self.session.close()

    with pytest.raises(RuntimeError, match="Synthetic commit crash"):
        dispatch_outbox_once(
            session_factory=CommitCrashSession,
            redis_url=redis_url,
            queue_prefix=queue_prefix,
        )

    db.expire_all()
    assert db.get(OutboxEvent, event.id).status == "pending"
    queue = Queue(f"{queue_prefix}imports", connection=connection)
    assert queue.get_job_ids() == [str(job.id)]
    assert Job.fetch(str(job.id), connection=connection).id == str(job.id)

    published = dispatch_outbox_once(
        session_factory=TestingSessionLocal,
        redis_url=redis_url,
        queue_prefix=queue_prefix,
    )

    assert published == 1
    assert db.query(BackgroundJob).filter_by(idempotency_key="stage7-outbox-commit-crash").count() == 1
    db.expire_all()
    assert db.get(OutboxEvent, event.id).status == "published"
    assert queue.get_job_ids() == [str(job.id)]
    connection.flushdb()
