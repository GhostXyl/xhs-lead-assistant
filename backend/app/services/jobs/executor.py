from uuid import UUID

from sqlalchemy.orm import sessionmaker

from ...db import SessionLocal
from ...errors import DomainError
from ...models import BackgroundJob, utc_now
from ..imports.service import execute_import


def execute_job(job_id: str, session_factory: sessionmaker = SessionLocal) -> dict:
    session = session_factory()
    job = None
    try:
        job = session.get(BackgroundJob, UUID(str(job_id)))
        if not job:
            raise DomainError(404, "NOT_FOUND", "后台任务不存在")
        if job.status == "completed":
            return job.result
        job.status = "running"
        job.progress = 10
        job.error_safe = None
        session.commit()
        if job.job_type == "import":
            result = execute_import(job.payload["batch_id"], session_factory=session_factory)
        else:
            raise DomainError(422, "JOB_TYPE_UNSUPPORTED", "不支持的后台任务类型")
        job.status = "completed"
        job.progress = 100
        job.result = result
        job.finished_at = utc_now()
        session.commit()
        return result
    except DomainError as error:
        session.rollback()
        if job:
            job.status = "failed"
            job.error_safe = error.code
            job.finished_at = utc_now()
            session.commit()
        raise
    except Exception as error:
        session.rollback()
        if job:
            job.status = "failed"
            job.error_safe = type(error).__name__
            job.finished_at = utc_now()
            session.commit()
        raise
    finally:
        session.close()
