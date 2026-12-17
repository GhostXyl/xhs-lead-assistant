from uuid import UUID

from sqlalchemy.orm import sessionmaker

from ...db import SessionLocal
from ...errors import DomainError
from ...models import BackgroundJob, utc_now
from ..imports.service import execute_import


def execute_job(job_id: str, session_factory: sessionmaker = SessionLocal, mail_provider=None) -> dict:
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
        elif job.job_type == "score":
            from ..prospecting.service import score_lead

            score = score_lead(session, UUID(job.payload["lead_id"]), UUID(job.payload["rule_id"]))
            result = {
                "id": str(score.id),
                "total_score": score.total_score,
                "missing_fields": score.missing_fields,
                "breakdown": score.breakdown,
            }
        elif job.job_type == "draft":
            from ..outreach.service import generate_draft

            result = generate_draft(job.payload["task_id"], session_factory=session_factory)
        elif job.job_type == "send":
            from ..outreach.service import send_task

            result = send_task(job.payload["task_id"], session_factory=session_factory, mail_provider=mail_provider)
        elif job.job_type == "export":
            from ...services.exports import export_companies

            result = export_companies(session, job)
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
