from datetime import timedelta

import pytest

from app.config import get_settings
from app.models import BackgroundJob, EvidenceItem, ImportBatch, RawRecord, utc_now
from app.services.maintenance.retention import cleanup_expired_records
from tests.integration.test_eligibility import eligibility_context as shared_eligibility_context
from tests.integration.test_eligibility import processing_record


@pytest.fixture
def eligibility_context(db, admin_user, source, organization):
    return shared_eligibility_context.__wrapped__(db, admin_user, source, organization)


def test_retention_cleanup_is_idempotent(db, admin_user, source, eligibility_context, tmp_path, monkeypatch):
    context = eligibility_context
    source.retention_days = 1
    context["point"].outreach_eligibility = "eligible_for_requested_followup"
    batch = ImportBatch(
        org_id=source.org_id,
        source_id=source.id,
        created_by=admin_user.id,
        original_filename="expired.csv",
        storage_path="expired.csv",
        media_type="text/csv",
        file_sha256="d" * 64,
        mapping={},
        counts={},
        errors=[],
    )
    db.add(batch)
    db.flush()
    raw = RawRecord(
        batch_id=batch.id,
        source_record_key="expired-row",
        payload={"contact_email": "public@example.invalid"},
        payload_sha256="e" * 64,
        location={"row": 2},
    )
    db.add(raw)
    db.flush()
    evidence = context["evidence"]
    evidence.raw_record_id = raw.id
    evidence.storage_path = "expired.csv"
    evidence.excerpt = "public@example.invalid"
    evidence.fetched_at = utc_now() - timedelta(days=2)
    record = processing_record(context, expires_at=utc_now() - timedelta(seconds=1))
    db.add(record)
    import_root = tmp_path / "imports"
    import_root.mkdir()
    (import_root / "expired.csv").write_text("synthetic", encoding="utf-8")
    export_root = tmp_path / "exports"
    export_root.mkdir()
    (export_root / "expired.csv").write_text("synthetic", encoding="utf-8")
    export_job = BackgroundJob(
        org_id=source.org_id,
        job_type="export",
        queue_name="maintenance",
        status="completed",
        idempotency_key="expired-export",
        payload={},
        result={"file_name": "expired.csv", "expires_at": (utc_now() - timedelta(days=1)).isoformat()},
    )
    db.add(export_job)
    db.commit()
    monkeypatch.setattr(get_settings(), "import_storage_path", import_root)
    monkeypatch.setattr(get_settings(), "export_storage_path", export_root)

    cleanup_expired_records(db)
    db.commit()
    db.expire_all()
    assert raw.payload == {"redacted": True}
    assert evidence.excerpt is None
    assert not (import_root / "expired.csv").exists()
    assert not (export_root / "expired.csv").exists()
    assert export_job.result["status"] == "expired"
    assert context["point"].outreach_eligibility == "blocked_pending_review"

    cleanup_expired_records(db)
    db.commit()
    assert db.query(RawRecord).count() == 1
    assert db.query(EvidenceItem).count() == 1


def test_new_valid_record_prevents_old_expired_record_from_blocking_again(db, eligibility_context):
    context = eligibility_context
    old = processing_record(context, expires_at=utc_now() - timedelta(days=1))
    db.add(old)
    db.commit()
    cleanup_expired_records(db)
    db.commit()
    assert context["point"].outreach_eligibility == "blocked_pending_review"

    renewed = processing_record(context, expires_at=utc_now() + timedelta(days=30))
    db.add(renewed)
    context["point"].outreach_eligibility = "eligible_for_requested_followup"
    db.commit()
    cleanup_expired_records(db)
    db.commit()

    assert context["point"].outreach_eligibility == "eligible_for_requested_followup"
    assert old.cleaned_at is not None


def test_renewal_still_redacts_expired_submission(db, admin_user, source, eligibility_context):
    from app.models import FormDefinition, FormSubmission

    context = eligibility_context
    old = processing_record(context, expires_at=utc_now() - timedelta(days=1))
    renewed = processing_record(context, expires_at=utc_now() + timedelta(days=30))
    form = FormDefinition(
        org_id=source.org_id,
        source_id=source.id,
        slug="renewal-retention",
        name="续期保留测试",
        fields=[],
        notice_version="notice-v1",
        notice_text="synthetic",
        settings={},
        created_by=admin_user.id,
        status="published",
    )
    db.add_all([old, renewed, form])
    db.flush()
    submission = FormSubmission(
        org_id=source.org_id,
        form_id=form.id,
        payload={"values": {"name": "旧提交联系人", "email": "public@example.invalid"}, "consent": {}},
        payload_hash="b" * 64,
        dedupe_key="expired-submission",
        processing_record_id=old.id,
    )
    db.add(submission)
    context["point"].outreach_eligibility = "eligible_for_requested_followup"
    db.commit()

    cleanup_expired_records(db)
    db.commit()

    assert context["point"].outreach_eligibility == "eligible_for_requested_followup"
    assert submission.payload["redacted"] is True
    assert "public@example.invalid" not in str(submission.payload)
    assert old.cleaned_at is not None


def test_valid_record_for_another_purpose_does_not_prevent_blocking(db, eligibility_context):
    context = eligibility_context
    expired = processing_record(
        context,
        purpose="marketing_updates",
        expires_at=utc_now() - timedelta(days=1),
    )
    renewed = processing_record(context, purpose="requested_followup")
    context["point"].outreach_eligibility = "eligible_with_recorded_consent"
    db.add_all([expired, renewed])
    db.commit()

    cleanup_expired_records(db)
    db.commit()

    assert context["point"].outreach_eligibility == "blocked_pending_review"
    assert expired.cleaned_at is not None
