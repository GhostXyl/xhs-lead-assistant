import hashlib
import json
from uuid import UUID

from sqlalchemy.orm import Session

from ...errors import request_id_context
from ...models import AuditLog


def state_hash(value: object) -> str | None:
    if value is None:
        return None
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_audit(
    db: Session,
    actor_id: UUID | None,
    action: str,
    object_type: str,
    object_id: UUID | str,
    before: object = None,
    after: object = None,
    metadata_safe: dict | None = None,
) -> AuditLog:
    record = AuditLog(
        actor_id=actor_id,
        action=action,
        object_type=object_type,
        object_id=str(object_id),
        request_id=request_id_context.get() or "system",
        before_hash=state_hash(before),
        after_hash=state_hash(after),
        metadata_safe=metadata_safe or {},
    )
    db.add(record)
    return record
