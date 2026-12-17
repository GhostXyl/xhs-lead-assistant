from datetime import timedelta
from uuid import UUID

import pytest

from app.errors import DomainError
from app.models import (
    Company,
    Contact,
    ContactPoint,
    EvidenceItem,
    Lead,
    ProcessingRecord,
    utc_now,
)
from app.security import contact_value_hash, encrypt_contact_value
from app.services.outreach.service import validate_eligibility
from app.workers.jobs import execute_job
from tests.conftest import TestingSessionLocal, csrf_headers, login


@pytest.fixture
def eligibility_context(db, admin_user, source, organization):
    evidence = EvidenceItem(
        org_id=organization.id, source_id=source.id, sha256="b" * 64, media_type="text/plain", excerpt="合成证据"
    )
    company = Company(
        org_id=organization.id, legal_name="资格测试企业", normalized_name="资格测试企业", country_code="CN"
    )
    db.add_all([evidence, company])
    db.flush()
    contact = Contact(
        org_id=organization.id, company_id=company.id, full_name="公开联系人", source_kind="imported_public"
    )
    db.add(contact)
    db.flush()
    email = "public@example.invalid"
    point = ContactPoint(
        org_id=organization.id,
        contact_id=contact.id,
        kind="email",
        value_ciphertext=encrypt_contact_value(email),
        value_hash=contact_value_hash("email", email),
        outreach_eligibility="blocked_pending_review",
    )
    db.add(point)
    db.flush()
    lead = Lead(org_id=organization.id, company_id=company.id, origin="prospecting")
    db.add(lead)
    db.commit()
    return {"evidence": evidence, "company": company, "contact": contact, "point": point, "lead": lead}


def processing_record(context, **changes):
    values = {
        "org_id": context["point"].org_id,
        "subject_type": "contact_point",
        "subject_id": context["point"].id,
        "purpose": "requested_followup",
        "basis_type": "active_request",
        "notice_version": "test-v1",
        "notice_text_hash": "c" * 64,
        "evidence_id": context["evidence"].id,
        "expires_at": utc_now() + timedelta(days=30),
    }
    values.update(changes)
    record = ProcessingRecord(**values)
    return record


def test_expired_processing_record_blocks_eligibility(db, eligibility_context):
    context = eligibility_context
    context["point"].outreach_eligibility = "eligible_for_requested_followup"
    db.add(processing_record(context, expires_at=utc_now() - timedelta(seconds=1)))
    db.commit()

    with pytest.raises(DomainError) as error:
        validate_eligibility(db, context["point"], "requested_followup")

    assert error.value.code == "CONTACT_INELIGIBLE"


def test_withdrawn_processing_record_blocks_eligibility(db, eligibility_context):
    context = eligibility_context
    context["point"].outreach_eligibility = "eligible_for_requested_followup"
    db.add(processing_record(context, withdrawn_at=utc_now(), expires_at=utc_now() + timedelta(days=1)))
    db.commit()

    with pytest.raises(DomainError):
        validate_eligibility(db, context["point"], "requested_followup")


def test_bind_review_and_approve_imported_lead(client, db, admin_user, eligibility_context):
    context = eligibility_context
    login(client)
    bound = client.post(
        f"/api/v1/leads/{context['lead'].id}/bind-contact",
        json={"contact_id": str(context["contact"].id), "version": 1},
        headers=csrf_headers(client),
    )
    assert bound.status_code == 200, bound.text
    confirmed = client.post(
        f"/api/v1/leads/{context['lead'].id}/confirm",
        json={"version": bound.json()["version"], "reason": "人工确认拓客线索"},
        headers=csrf_headers(client),
    )
    assert confirmed.status_code == 200
    created = client.post(
        "/api/v1/outreach/drafts",
        json={
            "lead_id": str(context["lead"].id),
            "contact_point_id": str(context["point"].id),
            "purpose": "requested_followup",
            "template_version": "followup_v1",
            "provider": None,
        },
        headers={**csrf_headers(client), "Idempotency-Key": "review-imported-lead"},
    )
    assert created.status_code == 202, created.text
    execute_job(created.json()["job_id"], session_factory=TestingSessionLocal)
    from app.models import OutreachTask

    task = db.get(OutreachTask, UUID(created.json()["task_id"]))
    submitted = client.post(
        f"/api/v1/outreach/tasks/{task.id}/submit-review",
        json={"version": task.version},
        headers=csrf_headers(client),
    )
    blocked = client.post(
        f"/api/v1/outreach/tasks/{task.id}/approve",
        json={"version": submitted.json()["version"], "content_sha256": submitted.json()["content_sha256"]},
        headers=csrf_headers(client),
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CONTACT_INELIGIBLE"

    reviewed = client.post(
        f"/api/v1/contacts/{context['contact'].id}/review-eligibility",
        json={
            "contact_point_id": str(context["point"].id),
            "version": context["point"].version,
            "eligibility": "eligible_for_requested_followup",
            "purpose": "requested_followup",
            "basis_type": "human_review",
            "evidence_id": str(context["evidence"].id),
            "expires_at": (utc_now() + timedelta(days=30)).isoformat(),
        },
        headers=csrf_headers(client),
    )
    assert reviewed.status_code == 200, reviewed.text
    approved = client.post(
        f"/api/v1/outreach/tasks/{task.id}/approve",
        json={"version": submitted.json()["version"], "content_sha256": submitted.json()["content_sha256"]},
        headers=csrf_headers(client),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
