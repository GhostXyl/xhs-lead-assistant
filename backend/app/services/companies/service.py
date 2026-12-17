import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...config import get_settings
from ...errors import DomainError
from ...models import (
    Company,
    CompanyAlias,
    CompanyFact,
    CompanyIdentifier,
    DataSource,
    DuplicateCandidate,
    EvidenceItem,
    Lead,
    RawRecord,
    User,
)
from ..audit.service import append_audit


@dataclass
class ResolutionResult:
    company: Company
    created: bool
    candidates: int


def normalize_company_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"\s+", "", normalized)
    for suffix in (
        "股份有限公司",
        "有限责任公司",
        "有限公司",
        "corporation",
        "company",
        "limited",
        "ltd",
        "inc",
        "corp",
        "co",
    ):
        if normalized.endswith(suffix) and len(normalized) > len(suffix):
            normalized = normalized[: -len(suffix)]
            break
    return normalized.strip(" ._-")


def normalize_identifier(scheme: str, value: str) -> tuple[str, str]:
    normalized_scheme = unicodedata.normalize("NFKC", scheme).strip().upper()
    normalized_value = re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).upper())
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,29}", normalized_scheme) or not normalized_value:
        raise DomainError(422, "VALIDATION_ERROR", "企业标识符格式无效")
    return normalized_scheme, normalized_value


def append_source_facts(db, company, values, evidence, actor_id):
    for field in ("region", "qualification", "website", "industry", "company_size_band", "country_code"):
        value = values.get(field)
        if value not in (None, ""):
            db.add(
                CompanyFact(
                    company_id=company.id,
                    field_name=field,
                    value_json=value,
                    fact_kind="source_observed",
                    evidence_id=evidence.id,
                    created_by=actor_id,
                )
            )


def candidate_prefilter_threshold(value: str, threshold: float) -> float:
    if re.search(r"[\u3400-\u9fff]", value):
        return min(threshold, 0.20)
    return threshold


def find_fuzzy_candidates(db, company: Company) -> int:
    threshold = get_settings().candidate_threshold
    candidates = []
    if db.bind.dialect.name == "postgresql":
        similarity = func.similarity(Company.normalized_name, company.normalized_name)
        statement = (
            select(Company, similarity.label("score"))
            .where(
                Company.org_id == company.org_id,
                Company.country_code == company.country_code,
                Company.status == "active",
                Company.id != company.id,
                similarity >= candidate_prefilter_threshold(company.normalized_name, threshold),
            )
            .order_by(similarity.desc())
            .limit(100)
        )
        candidates = [
            (item, SequenceMatcher(None, company.normalized_name, item.normalized_name).ratio())
            for item, _database_score in db.execute(statement).all()
        ]
    else:
        companies = db.scalars(
            select(Company).where(
                Company.org_id == company.org_id,
                Company.country_code == company.country_code,
                Company.status == "active",
                Company.id != company.id,
            )
        ).all()
        candidates = [
            (item, SequenceMatcher(None, company.normalized_name, item.normalized_name).ratio()) for item in companies
        ]
    created = 0
    for candidate, score in candidates:
        if score < threshold:
            continue
        if company.region and candidate.region and company.region != candidate.region:
            continue
        pair = db.scalar(
            select(DuplicateCandidate).where(
                DuplicateCandidate.company_id == company.id,
                DuplicateCandidate.candidate_company_id == candidate.id,
            )
        )
        if not pair:
            db.add(
                DuplicateCandidate(
                    org_id=company.org_id,
                    company_id=company.id,
                    candidate_company_id=candidate.id,
                    score=float(score),
                )
            )
            created += 1
    return created


def resolve_company(
    db: Session,
    values: dict,
    source: DataSource,
    raw_record: RawRecord | None,
    evidence: EvidenceItem,
    actor_id: UUID,
) -> ResolutionResult:
    legal_name = str(values.get("legal_name") or "").strip()
    if not legal_name:
        raise DomainError(422, "VALIDATION_ERROR", "企业名称不能为空")
    normalized = normalize_company_name(legal_name)
    country = str(values.get("country_code") or "CN").upper()
    identifier = None
    if values.get("identifier_scheme") and values.get("identifier_value"):
        identifier = normalize_identifier(values["identifier_scheme"], values["identifier_value"])
        company = db.scalar(
            select(Company)
            .join(CompanyIdentifier, CompanyIdentifier.company_id == Company.id)
            .where(
                Company.org_id == source.org_id,
                Company.status == "active",
                CompanyIdentifier.scheme == identifier[0],
                CompanyIdentifier.value_normalized == identifier[1],
                CompanyIdentifier.verification_status != "invalid",
            )
        )
    else:
        company = None
    created = False
    identifier_conflict = False
    if not company:
        company = db.scalar(
            select(Company).where(
                Company.org_id == source.org_id,
                Company.country_code == country,
                Company.normalized_name == normalized,
                Company.status == "active",
            )
        )
        if company and identifier:
            conflict = db.scalar(
                select(CompanyIdentifier).where(
                    CompanyIdentifier.company_id == company.id,
                    CompanyIdentifier.scheme == identifier[0],
                    CompanyIdentifier.value_normalized != identifier[1],
                    CompanyIdentifier.verification_status != "invalid",
                )
            )
            if conflict:
                company = None
                identifier_conflict = True
    if not company:
        company = Company(
            org_id=source.org_id,
            legal_name=legal_name,
            normalized_name=normalized,
            country_code=country,
            region=values.get("region") or None,
            website=values.get("website") or None,
        )
        db.add(company)
        db.flush()
        created = True
    else:
        if not company.region and values.get("region"):
            company.region = values["region"]
        if not company.website and values.get("website"):
            company.website = values["website"]

    if identifier:
        existing_identifier = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.scheme == identifier[0],
                CompanyIdentifier.value_normalized == identifier[1],
            )
        )
        if not existing_identifier:
            db.add(
                CompanyIdentifier(
                    org_id=company.org_id,
                    company_id=company.id,
                    scheme=identifier[0],
                    value_normalized=identifier[1],
                    raw_record_id=raw_record.id if raw_record else None,
                )
            )
    if legal_name != company.legal_name:
        db.add(
            CompanyAlias(
                company_id=company.id,
                alias=legal_name,
                normalized_alias=normalized,
                raw_record_id=raw_record.id if raw_record else None,
            )
        )
    append_source_facts(db, company, values, evidence, actor_id)
    candidates = find_fuzzy_candidates(db, company) if created else 0
    if identifier_conflict:
        for candidate in db.scalars(
            select(DuplicateCandidate).where(DuplicateCandidate.company_id == company.id)
        ).all():
            candidate.reason = "identifier_conflict"
    db.flush()
    return ResolutionResult(company, created, candidates)


def merge_companies(
    db: Session,
    source_id: UUID,
    target_id: UUID,
    actor: User,
    version: int,
    reason: str,
    field_selection: dict,
) -> Company:
    source = db.get(Company, source_id)
    target = db.get(Company, target_id)
    if (
        not source
        or not target
        or source.id == target.id
        or source.org_id != actor.org_id
        or target.org_id != actor.org_id
    ):
        raise DomainError(404, "NOT_FOUND", "待合并企业不存在")
    if source.version != version or source.status != "active" or target.status != "active":
        raise DomainError(409, "MERGE_CONFLICT", "企业版本或状态不允许合并")
    if not reason.strip():
        raise DomainError(422, "VALIDATION_ERROR", "合并原因不能为空")
    for field, choice in field_selection.items():
        if field in {"legal_name", "region", "website"} and choice == "source":
            setattr(target, field, getattr(source, field))
    target.normalized_name = normalize_company_name(target.legal_name)
    for lead in db.scalars(select(Lead).where(Lead.company_id == source.id)).all():
        lead.company_id = target.id
        lead.version += 1
    for model in (CompanyAlias, CompanyFact):
        for item in db.scalars(select(model).where(model.company_id == source.id)).all():
            item.company_id = target.id
    target_keys = {
        (item.scheme, item.value_normalized)
        for item in db.scalars(select(CompanyIdentifier).where(CompanyIdentifier.company_id == target.id)).all()
    }
    for item in db.scalars(select(CompanyIdentifier).where(CompanyIdentifier.company_id == source.id)).all():
        key = (item.scheme, item.value_normalized)
        if key in target_keys:
            item.verification_status = "invalid"
        item.company_id = target.id
        target_keys.add(key)
    for candidate in db.scalars(
        select(DuplicateCandidate).where(
            (DuplicateCandidate.company_id == source.id) | (DuplicateCandidate.candidate_company_id == source.id)
        )
    ).all():
        candidate.status = "merged"
        candidate.resolved_by = actor.id
    before = {"status": source.status, "version": source.version}
    source.status = "merged"
    source.merged_into = target.id
    source.version += 1
    target.version += 1
    append_audit(
        db,
        actor.id,
        "company.merge",
        "company",
        source.id,
        before=before,
        after={"status": "merged", "merged_into": str(target.id)},
        metadata_safe={"reason": reason, "field_selection": field_selection},
    )
    db.flush()
    return source
