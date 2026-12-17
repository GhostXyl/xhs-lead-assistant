from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import AuditLog, User
from ..deps import require_roles

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
def list_audit_logs(
    action: str | None = None,
    object_type: str | None = None,
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "auditor")),
):
    statement = (
        select(AuditLog).where(AuditLog.org_id == actor.org_id).order_by(AuditLog.created_at.desc()).limit(page_size)
    )
    if action:
        statement = statement.where(AuditLog.action == action)
    if object_type:
        statement = statement.where(AuditLog.object_type == object_type)
    records = db.scalars(statement).all()
    return {
        "items": [
            {
                "id": str(record.id),
                "actor_id": str(record.actor_id) if record.actor_id else None,
                "action": record.action,
                "object_type": record.object_type,
                "object_id": record.object_id,
                "request_id": record.request_id,
                "before_hash": record.before_hash,
                "after_hash": record.after_hash,
                "metadata_safe": record.metadata_safe,
                "created_at": record.created_at.isoformat(),
            }
            for record in records
        ]
    }
