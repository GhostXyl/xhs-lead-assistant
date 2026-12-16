from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_db
from ...errors import DomainError
from ...models import BackgroundJob, DataSource, ImportBatch, User
from ...schemas.imports import MappingRequest
from ...services.imports.service import create_import_batch, preview_import, update_mapping
from ...services.jobs.service import enqueue_background_job
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/imports", tags=["imports"])


def batch_payload(batch: ImportBatch) -> dict:
    return {
        "id": str(batch.id),
        "source_id": str(batch.source_id),
        "original_filename": batch.original_filename,
        "file_sha256": batch.file_sha256,
        "mapping": batch.mapping,
        "status": batch.status,
        "counts": batch.counts,
        "errors": batch.errors,
        "version": batch.version,
    }


def find_batch(db: Session, batch_id: str, actor: User) -> ImportBatch:
    try:
        batch = db.get(ImportBatch, UUID(batch_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "导入批次不存在") from error
    if not batch or batch.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "导入批次不存在")
    return batch


@router.get("")
def list_imports(db: Session = Depends(get_db), actor: User = Depends(require_roles("operator"))):
    batches = db.scalars(
        select(ImportBatch).where(ImportBatch.org_id == actor.org_id).order_by(ImportBatch.created_at.desc()).limit(100)
    ).all()
    return {"items": [batch_payload(batch) for batch in batches]}


@router.post("", status_code=201)
async def upload_import(
    source_id: UUID = Form(),
    file: UploadFile = File(),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    max_bytes = get_settings().import_max_file_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    await file.close()
    batch = create_import_batch(db, source_id, file.filename or "upload", content, actor.id)
    db.commit()
    return batch_payload(batch)


@router.get("/{batch_id}/preview")
def preview(batch_id: str, db: Session = Depends(get_db), actor: User = Depends(require_roles("operator"))):
    return preview_import(find_batch(db, batch_id, actor))


@router.put("/{batch_id}/mapping")
def mapping(
    batch_id: str,
    payload: MappingRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    batch = update_mapping(db, find_batch(db, batch_id, actor), payload.mapping, payload.version)
    db.commit()
    return batch_payload(batch)


@router.post("/{batch_id}/start", status_code=202)
def start(
    batch_id: str,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    batch = find_batch(db, batch_id, actor)
    key = f"import:{batch.id}:{idempotency_key}"
    existing = db.scalar(select(BackgroundJob).where(BackgroundJob.idempotency_key == key))
    if existing:
        return {"job_id": str(existing.id), "status": existing.status}
    if batch.status != "mapped":
        raise DomainError(409, "INVALID_STATE_TRANSITION", "批次必须先保存字段映射")
    source = db.get(DataSource, batch.source_id)
    if not source or not source.enabled:
        raise DomainError(409, "SOURCE_DISABLED", "数据源已禁用")
    job = enqueue_background_job(
        db,
        "import",
        key,
        {"batch_id": str(batch.id)},
        "imports",
        org_id=batch.org_id,
    )
    batch.idempotency_key = key
    batch.status = "queued"
    batch.version += 1
    db.commit()
    return {"job_id": str(job.id), "status": job.status}


@router.get("/{batch_id}")
def get_import(batch_id: str, db: Session = Depends(get_db), actor: User = Depends(require_roles("operator"))):
    return batch_payload(find_batch(db, batch_id, actor))
