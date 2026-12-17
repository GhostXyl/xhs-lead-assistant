from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import DomainError
from ..models import Organization, RightsRequest, utc_now
from ..schemas.rights import PublicRightsRequest
from ..security import contact_value_hash, encrypt_contact_value, normalize_email
from ..services.inbound.service import check_public_rate_limit
from .public import body_limit

router = APIRouter(prefix="/api/public/v1", tags=["public-rights"])


@router.post("/rights-requests", status_code=202, dependencies=[Depends(body_limit)])
def create_rights_request(
    payload: PublicRightsRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    organization = db.scalar(
        select(Organization).where(Organization.public_id == payload.public_id, Organization.status == "active")
    )
    if not organization:
        raise DomainError(503, "EVIDENCE_UNAVAILABLE", "请求入口暂不可用")
    try:
        email = normalize_email(payload.email)
    except ValueError as error:
        raise DomainError(422, "VALIDATION_ERROR", "邮箱格式无效") from error
    check_public_rate_limit(db, "rights", request.client.host if request.client else "unknown")
    item = RightsRequest(
        org_id=organization.id,
        subject_key=contact_value_hash("email", email),
        contact_ciphertext=encrypt_contact_value(email),
        request_type=payload.request_type,
        due_at=utc_now() + timedelta(days=30),
        payload={"correction": payload.correction} if payload.correction else {},
    )
    db.add(item)
    db.commit()
    return {"status": "accepted", "message": "请求已受理，后续需要完成身份核验"}
