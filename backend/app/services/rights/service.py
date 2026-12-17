import json
from uuid import uuid4

from sqlalchemy import select

from ...config import get_settings
from ...errors import DomainError
from ...models import (
    Contact,
    ContactPoint,
    ContactPointRawRecord,
    EvidenceItem,
    FormSubmission,
    Interaction,
    ProcessingRecord,
    RawRecord,
    RightsRequest,
    User,
    utc_now,
)
from ...security import decrypt_contact_value, encrypt_contact_value, mask_contact_value, token_digest
from ..audit.service import append_audit
from ..outreach.service import suppress_contact_point


def find_request_point(db, request: RightsRequest) -> ContactPoint | None:
    return db.scalar(
        select(ContactPoint).where(
            ContactPoint.org_id == request.org_id,
            ContactPoint.kind == "email",
            ContactPoint.value_hash == request.subject_key,
        )
    )


def withdraw_records(db, request: RightsRequest, point: ContactPoint | None) -> None:
    if not point:
        return
    records = db.scalars(select(ProcessingRecord).where(ProcessingRecord.subject_id == point.id)).all()
    for record in records:
        record.withdrawn_at = record.withdrawn_at or utc_now()


def execute_rights_request(db, request: RightsRequest, actor: User) -> dict:
    if not request.verified_by or not request.verified_at or not (request.verification_evidence or "").strip():
        raise DomainError(409, "IDENTITY_VERIFICATION_REQUIRED", "完成前必须记录身份核验")
    point = find_request_point(db, request)
    report_path = None
    if request.request_type in {"withdrawal", "restriction"}:
        withdraw_records(db, request, point)
        if point:
            suppress_contact_point(db, point, f"rights_{request.request_type}", actor.id)
        summary = "已撤回关联处理记录并创建抑制" if point else "未发现关联联系点，已记录完成"
    elif request.request_type == "deletion":
        if point:
            suppress_contact_point(db, point, "rights_deletion", actor.id)
            withdraw_records(db, request, point)
            contact = db.get(Contact, point.contact_id)
            contact.full_name = "已删除联系人"
            contact.role_title = None
            contact.review_status = "deleted"
            contact.version += 1
            records = db.scalars(select(ProcessingRecord).where(ProcessingRecord.subject_id == point.id)).all()
            record_ids = [record.id for record in records]
            submissions = (
                db.scalars(select(FormSubmission).where(FormSubmission.processing_record_id.in_(record_ids))).all()
                if record_ids
                else []
            )
            for submission in submissions:
                submission.payload = {"redacted": True, "consent": submission.payload.get("consent", {})}
            for interaction in db.scalars(select(Interaction).where(Interaction.contact_id == contact.id)).all():
                interaction.content_text = None
            raw_record_ids = set(
                db.scalars(
                    select(ContactPointRawRecord.raw_record_id).where(
                        ContactPointRawRecord.contact_point_id == point.id
                    )
                ).all()
            )
            if point.raw_record_id:
                raw_record_ids.add(point.raw_record_id)
            for raw_record_id in raw_record_ids:
                raw = db.get(RawRecord, raw_record_id)
                if raw:
                    raw.payload = {"redacted": True}
                evidence_items = db.scalars(
                    select(EvidenceItem).where(EvidenceItem.raw_record_id == raw_record_id)
                ).all()
                for evidence in evidence_items:
                    evidence.excerpt = None
                    if evidence.storage_path:
                        root = get_settings().import_storage_path.resolve()
                        original = (root / evidence.storage_path).resolve()
                        if not original.is_relative_to(root):
                            raise DomainError(422, "EVIDENCE_UNAVAILABLE", "原始文件路径无效")
                        shared = db.scalars(
                            select(EvidenceItem).where(EvidenceItem.storage_path == evidence.storage_path)
                        ).all()
                        for item in shared:
                            item.storage_path = None
                        original.unlink(missing_ok=True)
                    evidence.storage_path = None
            point.value_hash = token_digest(uuid4().hex)
            point.value_ciphertext = encrypt_contact_value("deleted")
            point.outreach_eligibility = "blocked_permanently"
            point.version += 1
            request.contact_ciphertext = encrypt_contact_value("deleted")
        summary = "已匿名化关联明文；保留有期限的最小抑制哈希以防止再次营销" if point else "未发现关联明文，已记录完成"
    elif request.request_type == "access":
        records = (
            db.scalars(select(ProcessingRecord).where(ProcessingRecord.subject_id == point.id)).all() if point else []
        )
        content = {
            "request_id": str(request.id),
            "contact": mask_contact_value("email", decrypt_contact_value(point.value_ciphertext)) if point else None,
            "processing": [
                {
                    "purpose": record.purpose,
                    "basis_type": record.basis_type,
                    "notice_version": record.notice_version,
                    "withdrawn_at": record.withdrawn_at.isoformat() if record.withdrawn_at else None,
                }
                for record in records
            ],
        }
        root = get_settings().export_storage_path.resolve() / "rights"
        root.mkdir(parents=True, exist_ok=True)
        path = (root / f"{request.id}.json").resolve()
        if not path.is_relative_to(root):
            raise DomainError(422, "EVIDENCE_UNAVAILABLE", "报告路径无效")
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        report_path = path.name
        request.report_path = report_path
        summary = "已生成受控的脱敏查阅报告"
    elif request.request_type == "correction":
        full_name = request.payload.get("correction", {}).get("full_name")
        if not point or not full_name:
            raise DomainError(422, "VALIDATION_ERROR", "更正需要关联联系人和更正后的姓名")
        contact = db.get(Contact, point.contact_id)
        before = {"full_name": contact.full_name, "version": contact.version}
        contact.full_name = full_name
        contact.version += 1
        append_audit(
            db,
            actor.id,
            "contact.correct",
            "contact",
            contact.id,
            before=before,
            after={"full_name": full_name, "version": contact.version},
        )
        summary = "已按核验请求更正联系人并生成新版本"
    else:
        raise DomainError(422, "VALIDATION_ERROR", "不支持的权利请求类型")
    append_audit(
        db,
        actor.id,
        "rights.execute",
        "rights_request",
        request.id,
        after={"request_type": request.request_type, "summary": summary},
        org_id=request.org_id,
    )
    return {"summary": summary, "report_path": report_path}
