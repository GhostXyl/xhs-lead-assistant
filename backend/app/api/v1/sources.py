from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import DataSource, User
from ...schemas.sources import SourceCreate, SourceUpdate
from ...services.audit.service import append_audit
from ...services.sources.service import enable_source, review_source
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/sources", tags=["sources"])


def source_payload(source: DataSource) -> dict:
    return {
        "id": str(source.id),
        "name": source.name,
        "publisher": source.publisher,
        "mode": source.mode,
        "source_type": source.source_type,
        "homepage_url": source.homepage_url,
        "terms_url": source.terms_url,
        "acquisition_method": source.acquisition_method,
        "allowed_use": source.allowed_use,
        "commercial_use": source.commercial_use,
        "automation_allowed": source.automation_allowed,
        "personal_data": source.personal_data,
        "retention_days": source.retention_days,
        "attribution_text": source.attribution_text,
        "reviewed_at": source.reviewed_at.isoformat() if source.reviewed_at else None,
        "reviewed_by": str(source.reviewed_by) if source.reviewed_by else None,
        "review_due_at": source.review_due_at.isoformat() if source.review_due_at else None,
        "enabled": source.enabled,
        "version": source.version,
    }


def find_source(db: Session, source_id: str, actor: User) -> DataSource:
    try:
        source = db.get(DataSource, UUID(source_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "数据源不存在") from error
    if not source or source.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "数据源不存在")
    return source


@router.get("")
def list_sources(db: Session = Depends(get_db), actor: User = Depends(require_roles("admin"))):
    sources = db.scalars(
        select(DataSource).where(DataSource.org_id == actor.org_id).order_by(DataSource.created_at)
    ).all()
    return {"items": [source_payload(source) for source in sources]}


@router.post("", status_code=201)
def create_source(
    payload: SourceCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("admin")(actor)
    source = DataSource(org_id=actor.org_id, enabled=False, **payload.model_dump())
    db.add(source)
    db.flush()
    append_audit(db, actor.id, "source.create", "data_source", source.id, after={"enabled": False})
    db.commit()
    return source_payload(source)


@router.get("/{source_id}")
def get_source(source_id: str, db: Session = Depends(get_db), actor: User = Depends(require_roles("admin"))):
    return source_payload(find_source(db, source_id, actor))


@router.patch("/{source_id}")
def patch_source(
    source_id: str,
    payload: SourceUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("admin")(actor)
    source = find_source(db, source_id, actor)
    values = payload.model_dump(exclude={"version", "mark_reviewed"}, exclude_unset=True)
    review_source(db, source, actor, values, payload.version, payload.mark_reviewed)
    db.commit()
    return source_payload(source)


@router.post("/{source_id}/enable")
def enable(source_id: str, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("admin")(actor)
    source = find_source(db, source_id, actor)
    enable_source(db, source, actor)
    db.commit()
    return source_payload(source)


@router.post("/{source_id}/disable")
def disable_source(source_id: str, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("admin")(actor)
    source = find_source(db, source_id, actor)
    before = {"enabled": source.enabled, "version": source.version}
    source.enabled = False
    source.version += 1
    append_audit(
        db,
        actor.id,
        "source.disable",
        "data_source",
        source.id,
        before=before,
        after={"enabled": source.enabled, "version": source.version},
    )
    db.commit()
    return source_payload(source)
