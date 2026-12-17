import hashlib
import json
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from ...config import get_settings
from ...errors import DomainError
from ...models import (
    Company,
    Contact,
    ContactPoint,
    ContactPointRawRecord,
    DataSource,
    EvidenceItem,
    FormDefinition,
    FormSubmission,
    Interaction,
    Lead,
    ProcessingRecord,
    PublicRateLimit,
    User,
    utc_now,
)
from ...security import (
    contact_value_hash,
    encrypt_contact_value,
    normalize_email,
    normalize_phone,
    safe_identifier_hash,
)
from ..audit.service import append_audit
from ..companies.service import resolve_company
from ..prospecting.service import create_candidate_lead


def check_public_rate_limit(db: Session, slug: str, ip_address: str) -> None:
    window = utc_now().replace(minute=0, second=0, microsecond=0)
    key = safe_identifier_hash(f"form:{slug}:{ip_address}:{window.isoformat()}")
    insert = postgresql.insert if db.bind.dialect.name == "postgresql" else sqlite.insert
    statement = (
        insert(PublicRateLimit)
        .values(key_hash=key, window_start=window, count=1)
        .on_conflict_do_update(
            index_elements=["key_hash"],
            set_={"count": PublicRateLimit.count + 1},
        )
        .returning(PublicRateLimit.count)
    )
    count = db.execute(statement).scalar_one()
    if count > get_settings().public_form_rate_limit:
        raise DomainError(429, "RATE_LIMITED", "提交过于频繁，请稍后重试")


def link_imported_raw_record(db: Session, point: ContactPoint, raw_record) -> None:
    if raw_record is None:
        return
    existing = db.scalar(
        select(ContactPointRawRecord).where(
            ContactPointRawRecord.contact_point_id == point.id,
            ContactPointRawRecord.raw_record_id == raw_record.id,
        )
    )
    if existing is None:
        db.add(ContactPointRawRecord(contact_point_id=point.id, raw_record_id=raw_record.id))


def create_imported_contact(
    db: Session,
    company: Company,
    full_name: str | None,
    email: str,
    source: DataSource,
    actor_id: UUID,
    raw_record=None,
) -> Contact:
    try:
        normalized = normalize_email(email)
    except ValueError as error:
        raise DomainError(422, "VALIDATION_ERROR", "联系人邮箱格式无效") from error
    value_hash = contact_value_hash("email", normalized)
    existing = db.scalar(
        select(ContactPoint).where(
            ContactPoint.org_id == company.org_id,
            ContactPoint.kind == "email",
            ContactPoint.value_hash == value_hash,
        )
    )
    if existing:
        link_imported_raw_record(db, existing, raw_record)
        return db.get(Contact, existing.contact_id)
    contact = Contact(
        org_id=company.org_id,
        company_id=company.id,
        full_name=full_name or "待复核联系人",
        source_kind="imported_public",
        review_status="pending",
    )
    db.add(contact)
    db.flush()
    point = ContactPoint(
        org_id=company.org_id,
        contact_id=contact.id,
        kind="email",
        value_ciphertext=encrypt_contact_value(normalized),
        value_hash=value_hash,
        outreach_eligibility="blocked_pending_review",
        raw_record_id=raw_record.id if raw_record else None,
    )
    db.add(point)
    db.flush()
    link_imported_raw_record(db, point, raw_record)
    return contact


def validate_submission_values(form: FormDefinition, values: dict) -> dict:
    cleaned = {}
    for field in form.fields:
        name = field["name"]
        value = values.get(name)
        if field.get("required") and (value in (None, "", []) or (field["type"] == "checkbox" and value is not True)):
            raise DomainError(422, "VALIDATION_ERROR", "必填字段不完整")
        if value in (None, ""):
            cleaned[name] = value
            continue
        if field["type"] == "checkbox":
            if not isinstance(value, bool):
                raise DomainError(422, "VALIDATION_ERROR", "勾选字段必须是布尔值")
            cleaned[name] = value
            continue
        if field["type"] == "multiselect":
            if not isinstance(value, list) or any(
                not isinstance(item, str) or item not in field.get("options", []) for item in value
            ):
                raise DomainError(422, "VALIDATION_ERROR", "多选字段包含无效选项")
            cleaned[name] = value
            continue
        if not isinstance(value, str) or len(value) > 4000:
            raise DomainError(422, "VALIDATION_ERROR", "字段内容或长度无效")
        if field["type"] == "select" and value not in field.get("options", []):
            raise DomainError(422, "VALIDATION_ERROR", "单选字段包含无效选项")
        if field["type"] == "email":
            try:
                value = normalize_email(value)
            except ValueError as error:
                raise DomainError(422, "VALIDATION_ERROR", "邮箱格式无效") from error
        if field["type"] == "phone":
            try:
                value = normalize_phone(value)
            except ValueError as error:
                raise DomainError(422, "VALIDATION_ERROR", "电话格式无效") from error
        cleaned[name] = value
    return cleaned


def submit_form(
    db: Session,
    form: FormDefinition,
    values: dict,
    consent: dict,
    notice_version: str,
    dedupe_key: str,
    ip_address: str,
) -> FormSubmission:
    existing = db.scalar(
        select(FormSubmission).where(FormSubmission.form_id == form.id, FormSubmission.dedupe_key == dedupe_key)
    )
    if existing:
        return existing
    if notice_version != form.notice_version:
        raise DomainError(422, "VALIDATION_ERROR", "告知版本已变化，请刷新表单")
    if not consent.get("requested_followup") and not consent.get("marketing_updates"):
        raise DomainError(422, "VALIDATION_ERROR", "请选择需要的后续处理目的")
    cleaned = validate_submission_values(form, values)
    email_field = next((field["name"] for field in form.fields if field["type"] == "email"), None)
    if not email_field or not cleaned.get(email_field):
        raise DomainError(422, "VALIDATION_ERROR", "公开表单必须包含邮箱字段")
    check_public_rate_limit(db, form.slug, ip_address)
    source = db.get(DataSource, form.source_id)
    if not source or not source.enabled or source.org_id != form.org_id:
        raise DomainError(409, "SOURCE_DISABLED", "表单来源不可用")
    canonical = json.dumps({"values": cleaned, "consent": consent}, sort_keys=True, separators=(",", ":"))
    evidence = EvidenceItem(
        org_id=form.org_id,
        source_id=form.source_id,
        sha256=hashlib.sha256(canonical.encode()).hexdigest(),
        media_type="application/json",
        excerpt="Published form submission",
        metadata_safe={"form_version": form.version, "notice_version": form.notice_version},
    )
    db.add(evidence)
    db.flush()
    actor = db.get(User, form.created_by)
    resolution = resolve_company(
        db,
        {"legal_name": cleaned.get("company") or "未填写企业", "country_code": "CN"},
        source,
        None,
        evidence,
        actor.id,
    )
    normalized_email = cleaned[email_field]
    value_hash = contact_value_hash("email", normalized_email)
    point = db.scalar(
        select(ContactPoint).where(
            ContactPoint.org_id == form.org_id,
            ContactPoint.kind == "email",
            ContactPoint.value_hash == value_hash,
        )
    )
    marketing = bool(consent.get("marketing_updates"))
    eligibility = "eligible_with_recorded_consent" if marketing else "eligible_for_requested_followup"
    if point:
        contact = db.get(Contact, point.contact_id)
        company = db.get(Company, contact.company_id)
        if point.outreach_eligibility != "blocked_permanently":
            point.outreach_eligibility = eligibility
            point.version += 1
    else:
        company = resolution.company
        contact = Contact(
            org_id=form.org_id,
            company_id=company.id,
            full_name=cleaned.get("name") or "表单联系人",
            source_kind="own_form",
            review_status="purpose_recorded",
        )
        db.add(contact)
        db.flush()
        point = ContactPoint(
            org_id=form.org_id,
            contact_id=contact.id,
            kind="email",
            value_ciphertext=encrypt_contact_value(normalized_email),
            value_hash=value_hash,
            outreach_eligibility=eligibility,
        )
        db.add(point)
        db.flush()

    purposes = []
    if consent.get("requested_followup"):
        purposes.append(("requested_followup", "active_request"))
    if marketing:
        purposes.append(("marketing_updates", "recorded_consent"))
    records = []
    notice_hash = hashlib.sha256(form.notice_text.encode()).hexdigest()
    for purpose, basis in purposes:
        record = ProcessingRecord(
            org_id=form.org_id,
            subject_type="contact_point",
            subject_id=point.id,
            purpose=purpose,
            basis_type=basis,
            notice_version=form.notice_version,
            notice_text_hash=notice_hash,
            evidence_id=evidence.id,
            expires_at=utc_now() + timedelta(days=source.retention_days or 30),
        )
        db.add(record)
        db.flush()
        records.append(record)

    lead = db.scalar(
        select(Lead).where(
            Lead.org_id == form.org_id,
            Lead.primary_contact_id == contact.id,
            Lead.origin == "inbound",
            Lead.status.in_(["candidate", "qualified", "nurturing"]),
        )
    )
    if not lead:
        lead = create_candidate_lead(
            db,
            company,
            actor,
            "inbound",
            f"inbound:{form.id}:{dedupe_key}",
        )
        lead.primary_contact_id = contact.id
    submission = FormSubmission(
        org_id=form.org_id,
        form_id=form.id,
        payload={"values": cleaned, "consent": consent},
        payload_hash=hashlib.sha256(canonical.encode()).hexdigest(),
        dedupe_key=dedupe_key,
        processing_record_id=records[0].id,
        status="merged",
    )
    db.add(submission)
    db.flush()
    db.add(
        Interaction(
            org_id=form.org_id,
            lead_id=lead.id,
            company_id=company.id,
            contact_id=contact.id,
            type="form_submission",
            direction="inbound",
            content_text=cleaned.get("message"),
            metadata_safe={"form_version": form.version, "notice_version": form.notice_version},
        )
    )
    append_audit(
        db,
        None,
        "inbound.submit",
        "form_submission",
        submission.id,
        after={"status": "merged", "notice_version": form.notice_version},
        metadata_safe={"form_id": str(form.id), "payload_hash": submission.payload_hash},
        org_id=form.org_id,
    )
    return submission
