from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import Contact, ContactPoint, ICPRule, Lead, LeadStateHistory, ScoreResult, User
from ...schemas.companies import LeadAction, ScoreRequest
from ...schemas.inbound import BindContactRequest
from ...security import decrypt_contact_value, mask_contact_value
from ...services.audit.service import append_audit
from ...services.jobs.service import enqueue_background_job
from ...services.prospecting.service import change_lead_state
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/leads", tags=["leads"])


def score_payload(result: ScoreResult | None) -> dict | None:
    if not result:
        return None
    return {
        "total_score": result.total_score,
        "breakdown": result.breakdown,
        "missing_fields": result.missing_fields,
        "evidence_ids": result.evidence_ids,
        "rule_id": str(result.rule_id),
        "created_at": result.created_at.isoformat(),
    }


def lead_payload(lead: Lead, score: ScoreResult | None = None) -> dict:
    return {
        "id": str(lead.id),
        "company_id": str(lead.company_id),
        "primary_contact_id": str(lead.primary_contact_id) if lead.primary_contact_id else None,
        "origin": lead.origin,
        "status": lead.status,
        "owner_id": str(lead.owner_id) if lead.owner_id else None,
        "qualified_by": str(lead.qualified_by) if lead.qualified_by else None,
        "version": lead.version,
        "score": score_payload(score),
    }


def find_lead(db: Session, lead_id: str, actor: User) -> Lead:
    try:
        lead = db.get(Lead, UUID(lead_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "线索不存在") from error
    if not lead or lead.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "线索不存在")
    return lead


@router.get("")
def list_leads(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    latest = (
        select(ScoreResult.lead_id, func.max(ScoreResult.created_at).label("latest"))
        .group_by(ScoreResult.lead_id)
        .subquery()
    )
    statement = (
        select(Lead, ScoreResult)
        .outerjoin(latest, latest.c.lead_id == Lead.id)
        .outerjoin(
            ScoreResult,
            and_(ScoreResult.lead_id == Lead.id, ScoreResult.created_at == latest.c.latest),
        )
        .where(Lead.org_id == actor.org_id)
    )
    if status:
        statement = statement.where(Lead.status == status)
    rows = db.execute(statement.order_by(Lead.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [lead_payload(lead, score) for lead, score in rows], "page": page}


@router.get("/{lead_id}")
def get_lead(lead_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lead = find_lead(db, lead_id, actor)
    scores = db.scalars(
        select(ScoreResult).where(ScoreResult.lead_id == lead.id).order_by(ScoreResult.created_at.desc())
    ).all()
    history = db.scalars(
        select(LeadStateHistory).where(LeadStateHistory.lead_id == lead.id).order_by(LeadStateHistory.created_at)
    ).all()
    contact = db.get(Contact, lead.primary_contact_id) if lead.primary_contact_id else None
    points = db.scalars(select(ContactPoint).where(ContactPoint.contact_id == contact.id)).all() if contact else []
    return {
        **lead_payload(lead, scores[0] if scores else None),
        "contact": {
            "id": str(contact.id),
            "full_name": contact.full_name,
            "points": [
                {
                    "id": str(point.id),
                    "kind": point.kind,
                    "masked_value": mask_contact_value(point.kind, decrypt_contact_value(point.value_ciphertext)),
                    "outreach_eligibility": point.outreach_eligibility,
                    "version": point.version,
                }
                for point in points
            ],
        }
        if contact
        else None,
        "score_history": [score_payload(score) for score in scores],
        "state_history": [
            {
                "from_status": item.from_status,
                "to_status": item.to_status,
                "actor_id": str(item.actor_id),
                "reason": item.reason,
                "created_at": item.created_at.isoformat(),
            }
            for item in history
        ],
    }


@router.post("/{lead_id}/bind-contact")
def bind_contact(
    lead_id: str,
    payload: BindContactRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales")(actor)
    lead = find_lead(db, lead_id, actor)
    contact = db.get(Contact, payload.contact_id)
    if not contact or contact.org_id != actor.org_id or contact.company_id != lead.company_id:
        raise DomainError(422, "VALIDATION_ERROR", "联系人不属于该线索企业")
    lead = db.scalar(select(Lead).where(Lead.id == lead.id).with_for_update().execution_options(populate_existing=True))
    if lead.version != payload.version:
        raise DomainError(409, "VERSION_CONFLICT", "线索版本已变化")
    point = db.scalar(select(ContactPoint).where(ContactPoint.contact_id == contact.id))
    if not point:
        raise DomainError(422, "VALIDATION_ERROR", "联系人没有可用联系点")
    lead.primary_contact_id = contact.id
    lead.version += 1
    append_audit(
        db,
        actor.id,
        "lead.bind_contact",
        "lead",
        lead.id,
        after={"primary_contact_id": str(contact.id), "version": lead.version},
    )
    db.commit()
    return lead_payload(lead)


@router.post("/{lead_id}/score", status_code=202)
def score(
    lead_id: str,
    payload: ScoreRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "operator")(actor)
    lead = find_lead(db, lead_id, actor)
    rule = db.get(ICPRule, payload.rule_id)
    if lead.version != payload.version:
        raise DomainError(409, "VERSION_CONFLICT", "线索版本已变化")
    if not rule or rule.org_id != actor.org_id or rule.status != "published":
        raise DomainError(422, "VALIDATION_ERROR", "评分规则不可用")
    key = f"score:{lead.id}:{idempotency_key}"
    job = enqueue_background_job(
        db,
        "score",
        key,
        {"lead_id": str(lead.id), "rule_id": str(rule.id)},
        "enrichment",
        org_id=lead.org_id,
    )
    db.commit()
    return {"job_id": str(job.id), "status": job.status}


@router.post("/{lead_id}/confirm")
def confirm(
    lead_id: str,
    payload: LeadAction,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales")(actor)
    lead = change_lead_state(db, find_lead(db, lead_id, actor), actor, "confirm", payload.reason, payload.version)
    db.commit()
    return lead_payload(lead)


@router.post("/{lead_id}/disqualify")
def disqualify(
    lead_id: str,
    payload: LeadAction,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales")(actor)
    lead = change_lead_state(db, find_lead(db, lead_id, actor), actor, "disqualify", payload.reason, payload.version)
    db.commit()
    return lead_payload(lead)


@router.post("/{lead_id}/start-nurturing")
def nurture(
    lead_id: str,
    payload: LeadAction,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales")(actor)
    lead = change_lead_state(
        db, find_lead(db, lead_id, actor), actor, "start_nurturing", payload.reason, payload.version
    )
    db.commit()
    return lead_payload(lead)
