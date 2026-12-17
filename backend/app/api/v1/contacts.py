import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import Contact, ContactPoint, EvidenceItem, ProcessingRecord, User, utc_now
from ...schemas.inbound import ContactReviewRequest
from ...security import decrypt_contact_value, mask_contact_value
from ...services.audit.service import append_audit
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/contacts", tags=["contacts"])


def find_contact(db: Session, contact_id: str, actor: User) -> Contact:
    try:
        contact = db.get(Contact, UUID(contact_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "联系人不存在") from error
    if not contact or contact.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "联系人不存在")
    return contact


def contact_payload(db: Session, contact: Contact) -> dict:
    points = db.scalars(select(ContactPoint).where(ContactPoint.contact_id == contact.id)).all()
    return {
        "id": str(contact.id),
        "company_id": str(contact.company_id),
        "full_name": contact.full_name,
        "role_title": contact.role_title,
        "source_kind": contact.source_kind,
        "review_status": contact.review_status,
        "version": contact.version,
        "points": [
            {
                "id": str(point.id),
                "kind": point.kind,
                "masked_value": mask_contact_value(point.kind, decrypt_contact_value(point.value_ciphertext)),
                "outreach_eligibility": point.outreach_eligibility,
                "verification_status": point.verification_status,
                "version": point.version,
            }
            for point in points
        ],
    }


@router.get("/{contact_id}")
def get_contact(contact_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    return contact_payload(db, find_contact(db, contact_id, actor))


@router.post("/{contact_id}/review-eligibility")
def review_eligibility(
    contact_id: str,
    payload: ContactReviewRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    contact = find_contact(db, contact_id, actor)
    point = db.get(ContactPoint, payload.contact_point_id)
    evidence = db.get(EvidenceItem, payload.evidence_id)
    if not point or point.contact_id != contact.id or not evidence or evidence.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "联系点或复核证据不存在")
    if point.version != payload.version:
        raise DomainError(409, "VERSION_CONFLICT", "联系点版本已变化")
    allowed = {
        "blocked_pending_review",
        "eligible_for_service_message",
        "eligible_for_requested_followup",
        "eligible_with_recorded_consent",
        "blocked_permanently",
    }
    if payload.eligibility not in allowed:
        raise DomainError(422, "VALIDATION_ERROR", "触达资格无效")
    if point.outreach_eligibility == "blocked_permanently" and payload.eligibility != "blocked_permanently":
        raise DomainError(409, "SUPPRESSED", "永久阻断的联系点不能通过人工复核复活")
    if payload.expires_at.tzinfo is None or payload.expires_at <= utc_now():
        raise DomainError(422, "VALIDATION_ERROR", "复核有效期必须晚于当前时间")
    point.outreach_eligibility = payload.eligibility
    point.version += 1
    contact.review_status = "reviewed"
    contact.version += 1
    notice_hash = hashlib.sha256(f"manual-review:{payload.purpose}:{payload.basis_type}".encode()).hexdigest()
    record = ProcessingRecord(
        org_id=actor.org_id,
        subject_type="contact_point",
        subject_id=point.id,
        purpose=payload.purpose,
        basis_type=payload.basis_type,
        notice_version="manual-review",
        notice_text_hash=notice_hash,
        evidence_id=evidence.id,
        expires_at=payload.expires_at,
    )
    db.add(record)
    append_audit(
        db,
        actor.id,
        "contact.review_eligibility",
        "contact_point",
        point.id,
        after={
            "eligibility": point.outreach_eligibility,
            "purpose": payload.purpose,
            "expires_at": payload.expires_at.isoformat(),
        },
    )
    db.commit()
    return contact_payload(db, contact)
