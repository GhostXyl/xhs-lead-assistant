from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_db
from ...errors import DomainError
from ...models import RightsRequest, User, utc_now
from ...schemas.rights import RightsUpdate
from ...security import decrypt_contact_value, mask_contact_value
from ...services.audit.service import append_audit
from ...services.rights.service import execute_rights_request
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
        "verified_by": str(item.verified_by) if item.verified_by else None,
        "verified_at": item.verified_at.isoformat() if item.verified_at else None,
        "report_path": item.report_path,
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
    if body.status == "processing":
        if not body.verification_evidence or not body.verification_evidence.strip():
            raise DomainError(422, "IDENTITY_VERIFICATION_REQUIRED", "进入处理前必须提供身份核验依据")
        item.verified_by = actor.id
        item.verified_at = utc_now()
        item.verification_evidence = body.verification_evidence.strip()
    result = execute_rights_request(db, item, actor) if body.status == "completed" else None
    item.status = body.status
    item.resolution = body.resolution + (f"；{result['summary']}" if result else "")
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


@router.get("/{request_id}/report")
def download_rights_report(
    request_id: str,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("approver")),
):
    try:
        item = db.get(RightsRequest, UUID(request_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "权利请求不存在") from error
    if not item or item.org_id != actor.org_id or not item.report_path:
        raise DomainError(404, "NOT_FOUND", "查阅报告不存在")
    root = get_settings().export_storage_path.resolve() / "rights"
    path = (root / item.report_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise DomainError(404, "NOT_FOUND", "查阅报告不存在")
    return FileResponse(path, media_type="application/json", filename="rights-report.json")
