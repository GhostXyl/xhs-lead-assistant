from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_db
from ...errors import DomainError
from ...models import BackgroundJob, User
from ...services.audit.service import append_audit
from ...services.jobs.service import enqueue_background_job
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/exports", tags=["exports"])


@router.post("/companies", status_code=202)
def export_company_csv(db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("operator")(actor)
    job = enqueue_background_job(
        db,
        "export",
        f"export:{actor.org_id}:{actor.id}:{uuid4()}",
        {},
        "maintenance",
        org_id=actor.org_id,
    )
    append_audit(db, actor.id, "export.request", "background_job", job.id, after={"type": "companies_csv"})
    db.commit()
    return {"job_id": str(job.id), "status": job.status, "download_url": f"/api/v1/exports/{job.id}/download"}


@router.get("/{job_id}/download")
def download_export(job_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    try:
        job = db.get(BackgroundJob, UUID(job_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "导出任务不存在") from error
    if not job or job.org_id != actor.org_id or job.job_type != "export" or job.status != "completed":
        raise DomainError(404, "NOT_FOUND", "导出文件不存在")
    root = get_settings().export_storage_path.resolve()
    path = (root / job.result.get("file_name", "")).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise DomainError(404, "NOT_FOUND", "导出文件不存在")
    return FileResponse(path, media_type="text/csv", filename="companies.csv")
