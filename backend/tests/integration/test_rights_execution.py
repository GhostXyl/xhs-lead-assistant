from datetime import timedelta

import pytest

from app.errors import DomainError
from app.models import ProcessingRecord, SuppressionEntry, utc_now
from tests.conftest import csrf_headers, login
from tests.integration import test_eligibility
from tests.integration.test_eligibility import processing_record


@pytest.fixture
def eligibility_context(db, admin_user, source, organization):
    return test_eligibility.eligibility_context.__wrapped__(db, admin_user, source, organization)


def test_withdrawal_completion_withdraws_records_and_suppresses(client, db, admin_user, eligibility_context):
    context = eligibility_context
    db.add(processing_record(context))
    db.commit()
    from app.models import Organization

    organization = db.get(Organization, admin_user.org_id)
    created = client.post(
        "/api/public/v1/rights-requests",
        json={
            "email": "public@example.invalid",
            "request_type": "withdrawal",
            "public_id": str(organization.public_id),
        },
    )
    assert created.status_code == 202, created.text
    login(client)
    listing = client.get("/api/v1/rights-requests")
    item = listing.json()["items"][0]
    for status in ("verifying", "processing", "completed"):
        response = client.patch(
            f"/api/v1/rights-requests/{item['id']}",
            json={
                "version": item["version"],
                "status": status,
                "resolution": f"合成{status}核验与执行",
                "verification_evidence": "合成身份核验材料-001" if status == "processing" else None,
            },
            headers=csrf_headers(client),
        )
        assert response.status_code == 200, response.text
        item = response.json()

    db.expire_all()
    assert context["point"].outreach_eligibility == "blocked_permanently"
    assert db.query(ProcessingRecord).one().withdrawn_at is not None
    assert db.query(SuppressionEntry).filter_by(active=True).count() == 1
    assert item["verified_by"] == str(admin_user.id)


def test_processing_requires_actual_verification_evidence(client, db, admin_user, eligibility_context):
    from app.models import Organization, RightsRequest

    organization = db.get(Organization, admin_user.org_id)
    created = client.post(
        "/api/public/v1/rights-requests",
        json={"email": "public@example.invalid", "request_type": "deletion", "public_id": str(organization.public_id)},
    )
    assert created.status_code == 202
    login(client)
    item = client.get("/api/v1/rights-requests").json()["items"][0]
    verifying = client.patch(
        f"/api/v1/rights-requests/{item['id']}",
        json={"version": item["version"], "status": "verifying", "resolution": "开始核验"},
        headers=csrf_headers(client),
    )
    assert verifying.json()["verified_at"] is None

    processing = client.patch(
        f"/api/v1/rights-requests/{item['id']}",
        json={"version": verifying.json()["version"], "status": "processing", "resolution": "无证据核验"},
        headers=csrf_headers(client),
    )

    assert processing.status_code == 422
    assert processing.json()["error"]["code"] == "IDENTITY_VERIFICATION_REQUIRED"
    assert db.get(RightsRequest, __import__("uuid").UUID(item["id"])).status == "verifying"


def test_imported_contact_deletion_redacts_raw_evidence_and_file(
    client, db, admin_user, source, eligibility_context, tmp_path, monkeypatch
):
    from app.config import get_settings
    from app.models import Contact, EvidenceItem, ImportBatch, Organization, RawRecord

    context = eligibility_context
    batch = ImportBatch(
        org_id=source.org_id,
        source_id=source.id,
        created_by=admin_user.id,
        original_filename="rights.csv",
        storage_path="rights.csv",
        media_type="text/csv",
        file_sha256="f" * 64,
        mapping={},
        counts={},
        errors=[],
    )
    db.add(batch)
    db.flush()
    raw = RawRecord(
        batch_id=batch.id,
        source_record_key="rights-row",
        payload={"contact_email": "public@example.invalid"},
        payload_sha256="a" * 64,
        location={"row": 2},
    )
    db.add(raw)
    db.flush()
    context["point"].raw_record_id = raw.id
    context["evidence"].raw_record_id = raw.id
    context["evidence"].storage_path = "rights.csv"
    context["evidence"].excerpt = "public@example.invalid"
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "rights.csv").write_text("public@example.invalid", encoding="utf-8")
    from app.services.inbound.service import create_imported_contact

    create_imported_contact(
        db, context["company"], "公开联系人", "public@example.invalid", source, admin_user.id, raw_record=raw
    )
    second_batch = ImportBatch(
        org_id=source.org_id,
        source_id=source.id,
        created_by=admin_user.id,
        original_filename="rights-2.csv",
        storage_path="rights-2.csv",
        media_type="text/csv",
        file_sha256="b" * 64,
        mapping={},
        counts={},
        errors=[],
    )
    db.add(second_batch)
    db.flush()
    second_raw = RawRecord(
        batch_id=second_batch.id,
        source_record_key="rights-row-2",
        payload={"contact_email": "public@example.invalid"},
        payload_sha256="c" * 64,
        location={"row": 2},
    )
    db.add(second_raw)
    db.flush()
    second_evidence = EvidenceItem(
        org_id=source.org_id,
        source_id=source.id,
        raw_record_id=second_raw.id,
        storage_path="rights-2.csv",
        sha256="c" * 64,
        media_type="text/csv",
        excerpt="public@example.invalid",
    )
    db.add(second_evidence)
    create_imported_contact(
        db, context["company"], "公开联系人", "public@example.invalid", source, admin_user.id, raw_record=second_raw
    )
    (tmp_path / "rights-2.csv").write_text("public@example.invalid", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "import_storage_path", tmp_path)
    organization = db.get(Organization, admin_user.org_id)
    db.commit()
    created = client.post(
        "/api/public/v1/rights-requests",
        json={"email": "public@example.invalid", "request_type": "deletion", "public_id": str(organization.public_id)},
    )
    assert created.status_code == 202
    login(client)
    item = client.get("/api/v1/rights-requests").json()["items"][0]
    for status in ("verifying", "processing", "completed"):
        response = client.patch(
            f"/api/v1/rights-requests/{item['id']}",
            json={
                "version": item["version"],
                "status": status,
                "resolution": f"合成{status}处理",
                "verification_evidence": "合成身份核验材料-002" if status == "processing" else None,
            },
            headers=csrf_headers(client),
        )
        assert response.status_code == 200, response.text
        item = response.json()

    db.expire_all()
    assert raw.payload == {"redacted": True}
    assert second_raw.payload == {"redacted": True}
    assert second_evidence.excerpt is None
    assert not (tmp_path / "rights-2.csv").exists()
    assert context["evidence"].excerpt is None
    assert not (tmp_path / "rights.csv").exists()
    assert "public@example.invalid" not in context["point"].value_ciphertext
    assert db.get(Contact, context["contact"].id).full_name == "已删除联系人"


def test_legacy_processing_request_without_evidence_cannot_execute(db, admin_user, eligibility_context):
    from app.models import RightsRequest
    from app.services.rights.service import execute_rights_request

    context = eligibility_context
    request = RightsRequest(
        org_id=admin_user.org_id,
        subject_key=context["point"].value_hash,
        contact_ciphertext=context["point"].value_ciphertext,
        request_type="withdrawal",
        status="processing",
        due_at=utc_now() + timedelta(days=30),
        verified_by=admin_user.id,
        verified_at=utc_now(),
        verification_evidence=None,
    )
    db.add(request)
    db.commit()

    with pytest.raises(DomainError) as error:
        execute_rights_request(db, request, admin_user)

    assert error.value.code == "IDENTITY_VERIFICATION_REQUIRED"
    assert context["point"].outreach_eligibility != "blocked_permanently"
