import hashlib
import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import (
    Company,
    CompanyAlias,
    CompanyFact,
    CompanyIdentifier,
    Contact,
    ContactPoint,
    DataSource,
    DuplicateCandidate,
    EvidenceItem,
    Lead,
    User,
)
from ...schemas.companies import CompanyCreate, FactConfirm, LeadCreate, MergeRequest
from ...security import decrypt_contact_value, mask_contact_value
from ...services.audit.service import append_audit
from ...services.companies.service import merge_companies, resolve_company
from ...services.prospecting.service import create_candidate_lead
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/companies", tags=["companies"])


def company_payload(company: Company) -> dict:
    return {
        "id": str(company.id),
        "legal_name": company.legal_name,
        "normalized_name": company.normalized_name,
        "country_code": company.country_code,
        "region": company.region,
        "website": company.website,
        "status": company.status,
        "merged_into": str(company.merged_into) if company.merged_into else None,
        "version": company.version,
    }


def find_company(db: Session, company_id: str, actor: User) -> Company:
    try:
        company = db.get(Company, UUID(company_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "企业不存在") from error
    if not company or company.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "企业不存在")
    return company


def lead_payload(lead: Lead) -> dict:
    return {
        "id": str(lead.id),
        "company_id": str(lead.company_id),
        "primary_contact_id": str(lead.primary_contact_id) if lead.primary_contact_id else None,
        "origin": lead.origin,
        "status": lead.status,
        "version": lead.version,
    }


@router.get("")
def list_companies(
    search: str | None = None,
    country_code: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    statement = select(Company).where(Company.org_id == actor.org_id, Company.status == "active")
    if search:
        statement = statement.where(Company.normalized_name.contains(search.strip().casefold()))
    if country_code:
        statement = statement.where(Company.country_code == country_code.upper())
    companies = db.scalars(
        statement.order_by(Company.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [company_payload(company) for company in companies], "page": page, "page_size": page_size}


@router.post("", status_code=201)
def create_company(
    payload: CompanyCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    source = db.get(DataSource, payload.source_id)
    if not source or source.org_id != actor.org_id or not source.enabled:
        raise DomainError(409, "SOURCE_DISABLED", "内部来源不可用")
    values = payload.model_dump(exclude={"source_id"})
    canonical = json.dumps(values, sort_keys=True, default=str)
    evidence = EvidenceItem(
        org_id=actor.org_id,
        source_id=source.id,
        sha256=hashlib.sha256(canonical.encode()).hexdigest(),
        media_type="application/json",
        excerpt=payload.legal_name,
    )
    db.add(evidence)
    db.flush()
    result = resolve_company(db, values, source, None, evidence, actor.id)
    db.commit()
    return company_payload(result.company)


@router.get("/{company_id}")
def get_company(company_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    company = find_company(db, company_id, actor)
    facts = db.scalars(select(CompanyFact).where(CompanyFact.company_id == company.id)).all()
    aliases = db.scalars(select(CompanyAlias).where(CompanyAlias.company_id == company.id)).all()
    identifiers = db.scalars(select(CompanyIdentifier).where(CompanyIdentifier.company_id == company.id)).all()
    leads = db.scalars(select(Lead).where(Lead.company_id == company.id, Lead.org_id == actor.org_id)).all()
    contacts = db.scalars(select(Contact).where(Contact.company_id == company.id, Contact.org_id == actor.org_id)).all()
    return {
        **company_payload(company),
        "facts": [
            {
                "id": str(fact.id),
                "field_name": fact.field_name,
                "value_json": fact.value_json,
                "fact_kind": fact.fact_kind,
                "evidence_id": str(fact.evidence_id) if fact.evidence_id else None,
                "supersedes_id": str(fact.supersedes_id) if fact.supersedes_id else None,
            }
            for fact in facts
        ],
        "aliases": [{"alias": item.alias, "normalized_alias": item.normalized_alias} for item in aliases],
        "identifiers": [
            {"scheme": item.scheme, "value_normalized": item.value_normalized, "status": item.verification_status}
            for item in identifiers
        ],
        "leads": [lead_payload(lead) for lead in leads],
        "contacts": [
            {
                "id": str(contact.id),
                "full_name": contact.full_name,
                "source_kind": contact.source_kind,
                "points": [
                    {
                        "id": str(point.id),
                        "masked_value": mask_contact_value(point.kind, decrypt_contact_value(point.value_ciphertext)),
                        "outreach_eligibility": point.outreach_eligibility,
                        "version": point.version,
                    }
                    for point in db.scalars(select(ContactPoint).where(ContactPoint.contact_id == contact.id)).all()
                ],
            }
            for contact in contacts
        ],
    }


@router.post("/{company_id}/facts/{fact_id}/confirm", status_code=201)
def confirm_fact(
    company_id: str,
    fact_id: str,
    payload: FactConfirm,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "operator")(actor)
    company = find_company(db, company_id, actor)
    try:
        original = db.get(CompanyFact, UUID(fact_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "企业事实不存在") from error
    if not original or original.company_id != company.id:
        raise DomainError(404, "NOT_FOUND", "企业事实不存在")
    if company.version != payload.version:
        raise DomainError(409, "VERSION_CONFLICT", "企业版本已变化")
    confirmed = CompanyFact(
        company_id=company.id,
        field_name=original.field_name,
        value_json=payload.value_json if payload.value_json is not None else original.value_json,
        fact_kind="human_confirmed",
        evidence_id=original.evidence_id,
        supersedes_id=original.id,
        created_by=actor.id,
    )
    db.add(confirmed)
    db.flush()
    company.version += 1
    append_audit(
        db,
        actor.id,
        "company_fact.confirm",
        "company_fact",
        confirmed.id,
        after={"fact_kind": "human_confirmed", "supersedes_id": str(original.id)},
    )
    db.commit()
    return {
        "id": str(confirmed.id),
        "field_name": confirmed.field_name,
        "value_json": confirmed.value_json,
        "fact_kind": confirmed.fact_kind,
        "supersedes_id": str(confirmed.supersedes_id),
    }


@router.get("/{company_id}/evidence")
def company_evidence(company_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    company = find_company(db, company_id, actor)
    facts = db.scalars(select(CompanyFact).where(CompanyFact.company_id == company.id)).all()
    ids = [fact.evidence_id for fact in facts if fact.evidence_id]
    evidence = db.scalars(select(EvidenceItem).where(EvidenceItem.id.in_(ids))).all() if ids else []
    return {
        "items": [
            {
                "id": str(item.id),
                "sha256": item.sha256,
                "media_type": item.media_type,
                "excerpt": item.excerpt,
                "metadata_safe": item.metadata_safe,
                "fetched_at": item.fetched_at.isoformat(),
            }
            for item in evidence
        ]
    }


@router.get("/{company_id}/duplicates")
def duplicates(company_id: str, db: Session = Depends(get_db), actor: User = Depends(require_roles("operator"))):
    company = find_company(db, company_id, actor)
    candidates = db.scalars(
        select(DuplicateCandidate).where(
            DuplicateCandidate.org_id == actor.org_id,
            DuplicateCandidate.status == "pending",
            (DuplicateCandidate.company_id == company.id) | (DuplicateCandidate.candidate_company_id == company.id),
        )
    ).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "company_id": str(item.company_id),
                "candidate_company_id": str(item.candidate_company_id),
                "candidate_name": db.get(Company, item.candidate_company_id).legal_name,
                "score": item.score,
                "status": item.status,
            }
            for item in candidates
        ]
    }


@router.post("/{company_id}/merge")
def merge(
    company_id: str,
    payload: MergeRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    source = find_company(db, company_id, actor)
    result = merge_companies(
        db,
        source.id,
        payload.target_company_id,
        actor,
        payload.version,
        payload.reason,
        payload.field_selection,
    )
    db.commit()
    return company_payload(result)


@router.post("/{company_id}/leads", status_code=201)
def create_lead(
    company_id: str,
    payload: LeadCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "operator")(actor)
    company = find_company(db, company_id, actor)
    key = f"lead:{company.id}:{idempotency_key}"
    lead = create_candidate_lead(db, company, actor, payload.origin, key)
    db.commit()
    return lead_payload(lead)
