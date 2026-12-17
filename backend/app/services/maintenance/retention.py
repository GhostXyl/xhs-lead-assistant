from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select

from ...config import get_settings
from ...models import (
    AIRun,
    BackgroundJob,
    ContactPoint,
    DataSource,
    EvidenceItem,
    FormSubmission,
    OutreachTask,
    ProcessingRecord,
    RawRecord,
    utc_now,
)


def delete_storage_file(root, name: str | None) -> None:
    if not name:
        return
    root = root.resolve()
    path = (root / name).resolve()
    if path.is_relative_to(root):
        path.unlink(missing_ok=True)


def cleanup_expired_records(db) -> dict:
    now = utc_now()
    expired_processing = db.scalars(
        select(ProcessingRecord).where(
            ProcessingRecord.cleaned_at.is_(None),
            or_(
                and_(ProcessingRecord.expires_at.is_not(None), ProcessingRecord.expires_at <= now),
                ProcessingRecord.withdrawn_at.is_not(None),
            ),
        )
    ).all()
    for record in expired_processing:
        record.cleaned_at = now
        if record.subject_type != "contact_point":
            continue
        point = db.get(ContactPoint, record.subject_id)
        valid_record = None
        if point:
            valid_record = db.scalar(
                select(ProcessingRecord).where(
                    ProcessingRecord.subject_id == point.id,
                    ProcessingRecord.id != record.id,
                    ProcessingRecord.purpose == record.purpose,
                    ProcessingRecord.withdrawn_at.is_(None),
                    ProcessingRecord.expires_at.is_not(None),
                    ProcessingRecord.expires_at > now,
                )
            )
        if point and not valid_record:
            if point.outreach_eligibility not in {"blocked_permanently", "blocked_pending_review"}:
                point.outreach_eligibility = "blocked_pending_review"
                point.version += 1
            tasks = db.scalars(
                select(OutreachTask).where(
                    OutreachTask.contact_point_id == point.id,
                    OutreachTask.status.in_(["draft", "pending_review", "approved", "queued"]),
                )
            ).all()
            for task in tasks:
                task.status = "cancelled"
                task.last_error = "CONTACT_INELIGIBLE"
                task.version += 1
        submissions = db.scalars(select(FormSubmission).where(FormSubmission.processing_record_id == record.id)).all()
        for submission in submissions:
            submission.payload = {"redacted": True, "consent": submission.payload.get("consent", {})}

    expired_evidence = []
    expired_paths = set()
    for evidence in db.scalars(select(EvidenceItem)).all():
        source = db.get(DataSource, evidence.source_id)
        if not source or not source.retention_days:
            continue
        observed = evidence.fetched_at
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        if observed <= now - timedelta(days=source.retention_days):
            expired_evidence.append(evidence)
            if evidence.storage_path:
                expired_paths.add(evidence.storage_path)
            evidence.excerpt = None
            evidence.storage_path = None
            if evidence.raw_record_id:
                raw = db.get(RawRecord, evidence.raw_record_id)
                if raw:
                    raw.payload = {"redacted": True}
    expired_evidence_ids = {str(item.id) for item in expired_evidence}
    for run in db.scalars(select(AIRun)).all():
        created = run.created_at if run.created_at.tzinfo else run.created_at.replace(tzinfo=UTC)
        if expired_evidence_ids.intersection(
            str(item) for item in run.input_evidence_ids
        ) or created <= now - timedelta(days=30):
            run.output = {"redacted": True}
            run.validation_status = "redacted"
    for path_name in expired_paths:
        remaining = db.scalar(select(func.count(EvidenceItem.id)).where(EvidenceItem.storage_path == path_name))
        if not remaining:
            delete_storage_file(get_settings().import_storage_path, path_name)

    expired_exports = 0
    for job in db.scalars(select(BackgroundJob).where(BackgroundJob.job_type == "export")).all():
        expires = job.result.get("expires_at")
        if not expires:
            continue
        expiry = datetime.fromisoformat(expires)
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=UTC)
        if expiry <= now and job.result.get("status") != "expired":
            delete_storage_file(get_settings().export_storage_path, job.result.get("file_name"))
            job.result = {**job.result, "status": "expired"}
            expired_exports += 1
    return {
        "processing_records": len(expired_processing),
        "evidence_items": len(expired_evidence),
        "exports": expired_exports,
    }
