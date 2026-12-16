from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import DataSource, User
from ...services.audit.service import append_audit
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/sources", tags=["sources"])


@router.post("/{source_id}/disable")
def disable_source(
    source_id: str,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("admin")(actor)
    try:
        source_uuid = UUID(source_id)
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "数据源不存在") from error
    source = db.get(DataSource, source_uuid)
    if not source or source.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "数据源不存在")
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
    return {"id": str(source.id), "enabled": source.enabled, "version": source.version}
