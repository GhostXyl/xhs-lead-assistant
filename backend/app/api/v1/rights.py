from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import RightsRequest, User, utc_now
from ...schemas.rights import RightsUpdate
from ...security import decrypt_contact_value, mask_contact_value
from ...services.audit.service import append_audit
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/rights-requests", tags=["rights"])


def payload(item: RightsRequest) -> dict:
    return {
        "id": str(item.id),
        "masked_contact": mask_contact_value("email", decrypt_contact_value(item.contact_ciphertext)),
        "request_type": item.request_type,
        "status": item.status,
        "due_at": item.due_at.isoformat(),
        "resolution": item.resolution,
        "version": item.version,
        "created_at": item.created_at.isoformat(),
    }


@router.get("")
def list_requests(db: Session = Depends(get_db), actor: User = Depends(require_roles("approver"))):
    items = db.scalars(
        select(RightsRequest).where(RightsRequest.org_id == actor.org_id).order_by(RightsRequest.created_at.desc())
    ).all()
    return {"items": [payload(item) for item in items]}


@router.patch("/{request_id}")
def update_request(
    request_id: str,
    body: RightsUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    try:
        item = db.get(RightsRequest, UUID(request_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "权利请求不存在") from error
    if not item or item.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "权利请求不存在")
    if item.version != body.version:
        raise DomainError(409, "VERSION_CONFLICT", "权利请求版本已变化")
    transitions = {
        ("received", "verifying"),
        ("verifying", "processing"),
        ("processing", "completed"),
        ("received", "rejected"),
        ("verifying", "rejected"),
        ("processing", "rejected"),
    }
    if (item.status, body.status) not in transitions:
        raise DomainError(409, "INVALID_STATE_TRANSITION", "权利请求必须按核验和处理流程流转")
    before = {"status": item.status, "version": item.version}
    item.status = body.status
    item.resolution = body.resolution
    item.version += 1
    if body.status in {"completed", "rejected"}:
        item.completed_at = utc_now()
    append_audit(
        db,
        actor.id,
        "rights.update",
        "rights_request",
        item.id,
        before=before,
        after={"status": item.status, "version": item.version},
    )
    db.commit()
    return payload(item)
