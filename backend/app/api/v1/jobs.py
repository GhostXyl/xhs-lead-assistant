from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import BackgroundJob, User
from ..deps import get_current_user

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    try:
        job = db.get(BackgroundJob, UUID(job_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "后台任务不存在") from error
    if not job or job.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "后台任务不存在")
    return {
        "id": str(job.id),
        "job_type": job.job_type,
        "status": job.status,
        "progress": job.progress,
        "error_safe": job.error_safe,
        "result": job.result,
    }
