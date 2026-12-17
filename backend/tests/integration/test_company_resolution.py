from uuid import uuid4

from sqlalchemy import select

from app.models import (
    AuditLog,
    Company,
    CompanyFact,
    DuplicateCandidate,
    EvidenceItem,
    Lead,
)
from app.services.companies.service import merge_companies, resolve_company


def evidence(db, source):
    item = EvidenceItem(
        org_id=source.org_id,
        source_id=source.id,
        sha256=uuid4().hex + uuid4().hex,
        media_type="application/json",
        excerpt="synthetic",
    )
    db.add(item)
    db.flush()
    return item


def resolve(db, source, actor, **values):
    return resolve_company(db, values, source, None, evidence(db, source), actor.id)


def test_identifier_scheme_controls_exact_association(db, source, admin_user):
    first = resolve(
        db,
        source,
        admin_user,
        legal_name="甲公司",
        country_code="CN",
        identifier_scheme="CN_USCC",
        identifier_value="SHARED123",
    )
    same_identifier = resolve(
        db,
        source,
        admin_user,
        legal_name="甲公司别名",
        country_code="CN",
        identifier_scheme="CN_USCC",
        identifier_value="SHARED123",
    )
    different_scheme = resolve(
        db,
        source,
        admin_user,
        legal_name="完全不同的企业",
        country_code="CN",
        identifier_scheme="LEI",
        identifier_value="SHARED123",
    )

    assert same_identifier.company.id == first.company.id
    assert different_scheme.company.id != first.company.id


def test_fuzzy_name_only_creates_review_candidate(db, source, admin_user):
    first = resolve(db, source, admin_user, legal_name="云川智造示例有限公司", country_code="CN", region="北京市")
    second = resolve(db, source, admin_user, legal_name="云川智能示例有限公司", country_code="CN", region="北京市")

    assert first.company.id != second.company.id
    candidate = db.scalar(select(DuplicateCandidate).where(DuplicateCandidate.company_id == second.company.id))
    if candidate is None:
        from sqlalchemy import func

        database_score = db.scalar(
            select(func.similarity(Company.normalized_name, second.company.normalized_name)).where(
                Company.id == first.company.id
            )
        )
        raise AssertionError(
            f"candidate missing: first={first.company.normalized_name}, "
            f"second={second.company.normalized_name}, database_score={database_score}"
        )
    assert candidate.candidate_company_id == first.company.id
    assert candidate.status == "pending"
    assert candidate.score >= 0.80


def test_manual_merge_is_audited_and_moves_lead(db, source, admin_user):
    source_result = resolve(db, source, admin_user, legal_name="源企业", country_code="CN", region="北京市")
    target_result = resolve(db, source, admin_user, legal_name="目标企业", country_code="CN", region="上海市")
    lead = Lead(org_id=source.org_id, company_id=source_result.company.id, origin="prospecting")
    db.add(lead)
    db.commit()

    merged = merge_companies(
        db,
        source_result.company.id,
        target_result.company.id,
        admin_user,
        source_result.company.version,
        "人工核验为同一主体",
        {"region": "source"},
    )
    db.commit()

    assert merged.merged_into == target_result.company.id
    assert merged.status == "merged"
    assert target_result.company.region == "北京市"
    assert lead.company_id == target_result.company.id
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "company.merge"))
    assert audit.actor_id == admin_user.id
    assert audit.metadata_safe["reason"] == "人工核验为同一主体"


def test_human_fact_confirmation_creates_version(client, db, source, admin_user):
    from sqlalchemy import select

    from tests.conftest import csrf_headers, login

    result = resolve(
        db,
        source,
        admin_user,
        legal_name="资质确认企业",
        country_code="CN",
        qualification="合成待确认资质",
    )
    original = db.scalar(select(CompanyFact).where(CompanyFact.company_id == result.company.id))
    db.commit()
    login(client)

    response = client.post(
        f"/api/v1/companies/{result.company.id}/facts/{original.id}/confirm",
        json={"version": result.company.version, "value_json": "人工确认后的合成资质"},
        headers=csrf_headers(client),
    )

    assert response.status_code == 201, response.text
    assert response.json()["fact_kind"] == "human_confirmed"
    assert response.json()["supersedes_id"] == str(original.id)
    assert original.fact_kind == "source_observed"
    db.refresh(result.company)
    assert result.company.version == 2


def test_same_name_with_conflicting_identifier_stays_independent(db, source, admin_user):
    first = resolve(
        db,
        source,
        admin_user,
        legal_name="同名冲突企业",
        country_code="CN",
        identifier_scheme="CN_USCC",
        identifier_value="IDENTIFIER-A",
    )
    second = resolve(
        db,
        source,
        admin_user,
        legal_name="同名冲突企业",
        country_code="CN",
        identifier_scheme="CN_USCC",
        identifier_value="IDENTIFIER-B",
    )

    assert first.company.id != second.company.id
    candidate = db.scalar(select(DuplicateCandidate).where(DuplicateCandidate.company_id == second.company.id))
    assert candidate.reason == "identifier_conflict"
