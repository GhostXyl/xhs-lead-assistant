from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import ContactPoint, SuppressionEntry, User
from ...schemas.outreach import SuppressionCreate
from ...security import (
    contact_value_hash,
    decrypt_contact_value,
    encrypt_contact_value,
    mask_contact_value,
    normalize_email,
    normalize_phone,
)
from ...services.outreach.service import suppress_contact_point
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/suppressions", tags=["suppressions"])


def payload(item: SuppressionEntry) -> dict:
    value = decrypt_contact_value(item.value_ciphertext)
    return {
        "id": str(item.id),
        "channel": item.channel,
        "masked_value": mask_contact_value(item.channel, value),
        "reason": item.reason,
        "active": item.active,
        "created_at": item.created_at.isoformat(),
    }


@router.get("")
def list_suppressions(db: Session = Depends(get_db), actor: User = Depends(require_roles("approver"))):
    items = db.scalars(
        select(SuppressionEntry)
        .where(SuppressionEntry.org_id == actor.org_id)
        .order_by(SuppressionEntry.created_at.desc())
    ).all()
    return {"items": [payload(item) for item in items]}


@router.post("", status_code=201)
def create_suppression(
    body: SuppressionCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    try:
        value = normalize_email(body.value) if body.channel == "email" else normalize_phone(body.value)
    except ValueError as error:
        raise DomainError(422, "VALIDATION_ERROR", "抑制联系点格式无效") from error
    value_hash = contact_value_hash(body.channel, value)
    point = db.scalar(
        select(ContactPoint).where(
            ContactPoint.org_id == actor.org_id,
            ContactPoint.kind == body.channel,
            ContactPoint.value_hash == value_hash,
        )
    )
    if point:
        item = suppress_contact_point(db, point, body.reason, actor.id)
    else:
        item = SuppressionEntry(
            org_id=actor.org_id,
            channel=body.channel,
            value_hash=value_hash,
            value_ciphertext=encrypt_contact_value(value),
            reason=body.reason,
            created_by=actor.id,
        )
        db.add(item)
        db.flush()
    db.commit()
    return payload(item)
