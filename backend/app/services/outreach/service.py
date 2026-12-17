import hashlib
import json
import time
from datetime import UTC, timedelta
from email.message import EmailMessage
from email.utils import formataddr
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ...config import get_settings
from ...db import SessionLocal
from ...errors import DomainError
from ...models import (
    AIRun,
    BackgroundJob,
    Company,
    CompanyFact,
    ContactPoint,
    EvidenceItem,
    Interaction,
    Lead,
    OutboxEvent,
    OutreachApproval,
    OutreachTask,
    ProcessingRecord,
    SendAttempt,
    SuppressionEntry,
    UnsubscribeToken,
    User,
    utc_now,
)
from ...providers.ai.base import AIRequest, validate_evidence_ids
from ...providers.ai.registry import get_ai_provider
from ...providers.mail.registry import get_mail_provider
from ...schemas.ai import EmailDraft, EmailDraftInput
from ...security import decrypt_contact_value, generate_token, token_digest
from ..audit.service import append_audit
from ..jobs.service import enqueue_background_job
from .locks import acquire_send_locks, lock_contact_for_suppression, release_send_locks

ELIGIBILITY_BY_PURPOSE = {
    "requested_followup": {"eligible_for_requested_followup", "eligible_with_recorded_consent"},
    "marketing_updates": {"eligible_with_recorded_consent"},
    "service_message": {
        "eligible_for_service_message",
        "eligible_for_requested_followup",
        "eligible_with_recorded_consent",
    },
}


def compute_content_hash(subject: str, body_text: str, contact_point_id: UUID, purpose: str) -> str:
    canonical = json.dumps(
        [subject, body_text, str(contact_point_id), purpose],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate_eligibility(db: Session, point: ContactPoint, purpose: str) -> None:
    if purpose not in ELIGIBILITY_BY_PURPOSE or point.outreach_eligibility not in ELIGIBILITY_BY_PURPOSE[purpose]:
        raise DomainError(409, "CONTACT_INELIGIBLE", "联系点不具备当前目的的触达资格")
    record = db.scalar(
        select(ProcessingRecord)
        .where(
            ProcessingRecord.subject_type == "contact_point",
            ProcessingRecord.subject_id == point.id,
            ProcessingRecord.purpose == purpose,
            ProcessingRecord.withdrawn_at.is_(None),
            ProcessingRecord.expires_at.is_not(None),
            ProcessingRecord.expires_at > utc_now(),
        )
        .order_by(ProcessingRecord.occurred_at.desc())
    )
    if not record:
        raise DomainError(409, "CONTACT_INELIGIBLE", "没有有效且未撤回的处理依据")


def create_draft_task(
    db: Session,
    lead: Lead,
    point: ContactPoint,
    actor: User,
    purpose: str,
    template_version: str,
    key: str,
    provider_name: str = "mock",
) -> OutreachTask:
    existing = db.scalar(select(OutreachTask).where(OutreachTask.draft_idempotency_key == key))
    if existing:
        return existing
    if lead.status not in {"qualified", "nurturing"} or lead.org_id != actor.org_id:
        raise DomainError(409, "LEAD_INELIGIBLE", "只有合格线索可以创建草稿")
    if point.contact_id != lead.primary_contact_id or point.org_id != actor.org_id:
        raise DomainError(422, "VALIDATION_ERROR", "联系点不属于该线索")
    task = OutreachTask(
        org_id=lead.org_id,
        lead_id=lead.id,
        contact_point_id=point.id,
        created_by=actor.id,
        ai_provider=provider_name,
        purpose=purpose,
        template_version=template_version,
        draft_idempotency_key=key,
    )
    db.add(task)
    db.flush()
    return task


def generate_draft(task_id: UUID | str, session_factory: sessionmaker = SessionLocal, provider=None) -> dict:
    session = session_factory()
    started = time.monotonic()
    try:
        task = session.get(OutreachTask, UUID(str(task_id)))
        if not task:
            raise DomainError(404, "NOT_FOUND", "触达任务不存在")
        if task.status == "draft" and task.ai_run_id:
            return {"task_id": str(task.id), "ai_run_id": str(task.ai_run_id), "status": task.status}
        lead = session.get(Lead, task.lead_id)
        company = session.get(Company, lead.company_id)
        facts = session.scalars(select(CompanyFact).where(CompanyFact.company_id == company.id)).all()
        evidence_ids = sorted({str(fact.evidence_id) for fact in facts if fact.evidence_id})
        evidence = (
            session.scalars(
                select(EvidenceItem).where(EvidenceItem.id.in_([UUID(item) for item in evidence_ids]))
            ).all()
            if evidence_ids
            else []
        )
        snippets = [{"id": str(item.id), "excerpt": (item.excerpt or "")[:500]} for item in evidence]
        request = AIRequest(
            purpose="email_draft",
            template_version=task.template_version,
            payload=EmailDraftInput(
                company_name=company.legal_name,
                purpose=task.purpose,
                evidence_snippets=snippets,
            ),
            response_model=EmailDraft,
            evidence_ids=evidence_ids,
        )
        generator = provider or get_ai_provider(task.ai_provider)
        result = generator.generate(request)
        validate_evidence_ids(request.evidence_ids, result.output.evidence_ids)
        ai_run = AIRun(
            org_id=task.org_id,
            provider=result.provider,
            model=result.model,
            purpose="email_draft",
            schema_version="email_draft_v1",
            prompt_template_version=task.template_version,
            input_evidence_ids=evidence_ids,
            output=result.output.model_dump(),
            validation_status="valid",
            latency_ms=int((time.monotonic() - started) * 1000),
            generator_label=result.generator_label,
        )
        session.add(ai_run)
        session.flush()
        task.ai_run_id = ai_run.id
        task.subject = result.output.subject
        task.body_text = result.output.body_text
        task.content_sha256 = compute_content_hash(task.subject, task.body_text, task.contact_point_id, task.purpose)
        task.status = "draft"
        task.version += 1
        append_audit(
            session,
            task.created_by,
            "ai.generate",
            "ai_run",
            ai_run.id,
            after={"provider": result.provider, "validation_status": "valid"},
        )
        session.commit()
        return {"task_id": str(task.id), "ai_run_id": str(ai_run.id), "status": task.status}
    except DomainError:
        session.rollback()
        raise
    except Exception as error:
        session.rollback()
        raise DomainError(422, "AI_SCHEMA_INVALID", "AI 草稿未通过结构化校验") from error
    finally:
        session.close()


def edit_task(db: Session, task: OutreachTask, actor: User, values: dict, version: int) -> OutreachTask:
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    if task.status not in {"draft", "pending_review", "approved", "rejected"}:
        raise DomainError(409, "INVALID_STATE_TRANSITION", "当前状态不能编辑")
    old_hash = task.content_sha256
    for field in ("subject", "body_text", "contact_point_id", "purpose"):
        if field in values and values[field] is not None:
            setattr(task, field, values[field])
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, task.contact_point_id, task.purpose)
    task.status = "draft"
    task.approved_by = None
    task.approved_at = None
    task.idempotency_key = None
    task.version += 1
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=actor.id,
            action="edit",
            content_sha256=old_hash,
            note="编辑使旧审批失效",
        )
    )
    append_audit(db, actor.id, "outreach.edit", "outreach_task", task.id, after={"version": task.version})
    return task


def submit_review(db: Session, task: OutreachTask, actor: User, version: int) -> OutreachTask:
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    if task.status != "draft" or not task.subject.strip() or not task.body_text.strip():
        raise DomainError(409, "INVALID_STATE_TRANSITION", "完整草稿才能提交审批")
    task.status = "pending_review"
    task.version += 1
    db.add(OutreachApproval(task_id=task.id, actor_id=actor.id, action="submit", content_sha256=task.content_sha256))
    return task


def approve_task(
    db: Session,
    task: OutreachTask,
    actor: User,
    version: int,
    content_sha256: str,
    note: str | None = None,
) -> OutreachTask:
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    current_hash = compute_content_hash(task.subject, task.body_text, task.contact_point_id, task.purpose)
    if task.status != "pending_review" or current_hash != content_sha256 or task.content_sha256 != content_sha256:
        raise DomainError(409, "APPROVAL_HASH_MISMATCH", "审批内容与当前内容不一致")
    lead = db.get(Lead, task.lead_id)
    point = db.get(ContactPoint, task.contact_point_id)
    if lead.status not in {"qualified", "nurturing"}:
        raise DomainError(409, "LEAD_INELIGIBLE", "线索已不合格")
    validate_eligibility(db, point, task.purpose)
    if active_suppression(db, point):
        raise DomainError(409, "SUPPRESSED", "联系点已在抑制名单")
    task.status = "approved"
    task.approved_by = actor.id
    task.approved_at = utc_now()
    task.version += 1
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=actor.id,
            action="approve",
            content_sha256=content_sha256,
            note=note,
        )
    )
    append_audit(db, actor.id, "outreach.approve", "outreach_task", task.id, after={"hash": content_sha256})
    return task


def reject_task(db: Session, task: OutreachTask, actor: User, version: int, reason: str) -> OutreachTask:
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    if task.status != "pending_review" or not reason.strip():
        raise DomainError(409, "INVALID_STATE_TRANSITION", "驳回需要待审批状态和原因")
    task.status = "rejected"
    task.version += 1
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=actor.id,
            action="reject",
            content_sha256=task.content_sha256,
            note=reason,
        )
    )
    return task


def enqueue_task(db: Session, task: OutreachTask, actor: User, key: str):
    if task.status != "approved":
        raise DomainError(409, "APPROVAL_INVALID", "任务尚未批准")
    approval = db.scalar(
        select(OutreachApproval)
        .where(OutreachApproval.task_id == task.id, OutreachApproval.action == "approve")
        .order_by(OutreachApproval.created_at.desc())
    )
    if not approval or approval.content_sha256 != task.content_sha256:
        raise DomainError(409, "APPROVAL_INVALID", "审批已失效")
    idempotency_key = f"send:{task.id}:{key}"
    job = enqueue_background_job(
        db,
        "send",
        idempotency_key,
        {"task_id": str(task.id)},
        "outreach",
        org_id=task.org_id,
    )
    task.status = "queued"
    task.idempotency_key = idempotency_key
    task.scheduled_at = utc_now()
    task.version += 1
    append_audit(db, actor.id, "outreach.enqueue", "outreach_task", task.id, after={"status": "queued"})
    return job


def cancel_task(db: Session, task: OutreachTask, actor: User, version: int, reason: str) -> OutreachTask:
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    if task.status not in {"draft", "pending_review", "approved", "queued", "rejected"}:
        raise DomainError(409, "INVALID_STATE_TRANSITION", "当前任务不能取消")
    task.status = "cancelled"
    task.last_error = reason[:100]
    task.version += 1
    append_audit(db, actor.id, "outreach.cancel", "outreach_task", task.id, after={"reason": reason})
    return task


def active_suppression(db: Session, point: ContactPoint) -> SuppressionEntry | None:
    return db.scalar(
        select(SuppressionEntry).where(
            SuppressionEntry.org_id == point.org_id,
            SuppressionEntry.channel == point.kind,
            SuppressionEntry.value_hash == point.value_hash,
            SuppressionEntry.active.is_(True),
        )
    )


def suppress_contact_point(db: Session, point: ContactPoint, reason: str, actor_id: UUID | None) -> SuppressionEntry:
    lock_contact_for_suppression(db, point.id)
    suppression = active_suppression(db, point)
    if not suppression:
        suppression = SuppressionEntry(
            org_id=point.org_id,
            channel=point.kind,
            value_hash=point.value_hash,
            value_ciphertext=point.value_ciphertext,
            reason=reason,
            created_by=actor_id,
        )
        db.add(suppression)
        db.flush()
    point.outreach_eligibility = "blocked_permanently"
    point.version += 1
    tasks = db.scalars(
        select(OutreachTask).where(
            OutreachTask.contact_point_id == point.id,
            OutreachTask.status.in_(["draft", "pending_review", "approved", "queued", "sending"]),
        )
    ).all()
    for task in tasks:
        task.status = "suppressed"
        task.last_error = "SUPPRESSED"
        task.version += 1
        db.add(
            Interaction(
                org_id=task.org_id,
                lead_id=task.lead_id,
                contact_id=point.contact_id,
                type="opt_out",
                direction="inbound",
                metadata_safe={"reason": reason, "task_id": str(task.id)},
            )
        )
    append_audit(
        db,
        actor_id,
        "suppression.create",
        "suppression_entry",
        suppression.id,
        after={"active": True, "reason": reason},
        org_id=point.org_id,
    )
    return suppression


def schedule_send_retry(session: Session, task: OutreachTask, reason: str, available_at) -> BackgroundJob:
    task.status = "queued"
    task.last_error = reason
    task.scheduled_at = available_at
    task.version += 1
    job = enqueue_background_job(
        session,
        "send",
        f"send:{task.id}:retry:{task.version}",
        {"task_id": str(task.id)},
        "outreach",
        org_id=task.org_id,
    )
    session.flush()
    event = session.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == str(job.id)))
    event.available_at = available_at
    append_audit(
        session,
        task.approved_by,
        "outreach.retry_scheduled",
        "outreach_task",
        task.id,
        after={"reason": reason, "scheduled_at": available_at.isoformat()},
        org_id=task.org_id,
    )
    return job


def stable_message_id(task: OutreachTask) -> str:
    digest = hashlib.sha256(f"{task.id}:{task.content_sha256}".encode()).hexdigest()[:32]
    return f"<{digest}@ai-sales.local>"


def validate_send_environment() -> None:
    settings = get_settings()
    if settings.mail_provider == "smtp" and not settings.enable_real_sending:
        raise DomainError(409, "REAL_SENDING_DISABLED", "真实外发未启用")
    if not settings.mail_from_address or not settings.mail_from_name or not settings.app_base_url:
        raise DomainError(409, "UNSUBSCRIBE_MISSING", "发送者或退订信息不完整")


def send_task(
    task_id: UUID | str,
    session_factory: sessionmaker = SessionLocal,
    mail_provider=None,
) -> dict:
    session = session_factory()
    attempt = None
    task = None
    lock_keys = []
    try:
        statement = select(OutreachTask).where(OutreachTask.id == UUID(str(task_id)))
        task = session.scalar(statement)
        if not task:
            raise DomainError(404, "NOT_FOUND", "触达任务不存在")
        if task.status in {"sent", "suppressed", "cancelled", "sending"}:
            return {"status": task.status, "task_id": str(task.id)}
        lock_keys = acquire_send_locks(session, task.org_id, task.lead_id, task.contact_point_id)
        if session.bind.dialect.name == "postgresql":
            task = session.scalar(statement.with_for_update().execution_options(populate_existing=True))
        if task.status in {"sent", "suppressed", "cancelled", "sending"}:
            return {"status": task.status, "task_id": str(task.id)}
        if task.status != "queued":
            raise DomainError(409, "APPROVAL_INVALID", "任务不在待发送状态")
        if task.scheduled_at:
            scheduled_at = task.scheduled_at if task.scheduled_at.tzinfo else task.scheduled_at.replace(tzinfo=UTC)
            if scheduled_at > utc_now():
                return {"status": "scheduled", "task_id": str(task.id), "scheduled_at": scheduled_at.isoformat()}
        try:
            validate_send_environment()
            lead = session.get(Lead, task.lead_id)
            point = session.get(ContactPoint, task.contact_point_id)
            current_hash = compute_content_hash(task.subject, task.body_text, task.contact_point_id, task.purpose)
            approval = session.scalar(
                select(OutreachApproval)
                .where(OutreachApproval.task_id == task.id, OutreachApproval.action == "approve")
                .order_by(OutreachApproval.created_at.desc())
            )
            if (
                not approval
                or approval.content_sha256 != current_hash
                or task.content_sha256 != current_hash
                or not task.approved_by
                or not task.approved_at
            ):
                raise DomainError(409, "APPROVAL_HASH_MISMATCH", "审批内容与当前内容不一致")
            if lead.status not in {"qualified", "nurturing"}:
                raise DomainError(409, "LEAD_INELIGIBLE", "线索已不合格")
            validate_eligibility(session, point, task.purpose)
            suppression = active_suppression(session, point)
            if suppression:
                task.status = "suppressed"
                task.last_error = "SUPPRESSED"
                task.version += 1
                session.commit()
                return {"status": "suppressed", "task_id": str(task.id)}
            settings = get_settings()
            start_day = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
            sent_today = session.scalar(
                select(func.count(SendAttempt.id))
                .join(OutreachTask, SendAttempt.task_id == OutreachTask.id)
                .where(
                    OutreachTask.org_id == task.org_id,
                    SendAttempt.status == "succeeded",
                    SendAttempt.created_at >= start_day,
                )
            )
            if sent_today >= settings.outreach_daily_limit:
                raise DomainError(409, "GLOBAL_RATE_LIMIT", "已达到每日发送上限")
            cooldown = utc_now() - timedelta(days=settings.outreach_recipient_cooldown_days)
            recent = session.scalar(
                select(OutreachTask).where(
                    OutreachTask.contact_point_id == point.id,
                    OutreachTask.id != task.id,
                    OutreachTask.status == "sent",
                    OutreachTask.sent_at >= cooldown,
                )
            )
            if recent:
                raise DomainError(409, "RECIPIENT_COOLDOWN", "收件联系点仍在冷却期")
            attempt_no = (
                session.scalar(select(func.max(SendAttempt.attempt_no)).where(SendAttempt.task_id == task.id)) or 0
            )
            if attempt_no >= settings.outreach_max_attempts:
                raise DomainError(409, "MAIL_PERMANENT_FAILURE", "任务已达到最大尝试次数")
            task.status = "sending"
            task.last_error = None
            attempt = SendAttempt(task_id=task.id, attempt_no=attempt_no + 1, status="sending")
            session.add(attempt)
            raw_token, token_hash = generate_token()
            unsubscribe = UnsubscribeToken(
                org_id=task.org_id,
                task_id=task.id,
                contact_point_id=point.id,
                token_hash=token_hash,
                expires_at=utc_now() + timedelta(days=30),
            )
            session.add(unsubscribe)
            session.commit()
        except DomainError as error:
            session.rollback()
            if error.code in {"GLOBAL_RATE_LIMIT", "RECIPIENT_COOLDOWN"}:
                available_at = (
                    utc_now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                    if error.code == "GLOBAL_RATE_LIMIT"
                    else utc_now() + timedelta(hours=1)
                )
                schedule_send_retry(session, task, error.code, available_at)
                session.commit()
                return {"status": "retry_scheduled", "task_id": str(task.id), "scheduled_at": available_at.isoformat()}
            task.last_error = error.code
            task.version += 1
            if error.code in {"APPROVAL_HASH_MISMATCH", "APPROVAL_INVALID"}:
                task.status = "draft"
                task.approved_by = None
                task.approved_at = None
            elif error.code in {"CONTACT_INELIGIBLE", "LEAD_INELIGIBLE"}:
                task.status = "cancelled"
            session.commit()
            raise

        recipient = decrypt_contact_value(point.value_ciphertext)
        settings = get_settings()
        unsubscribe_url = f"{settings.app_base_url}/unsubscribe?token={raw_token}"
        message = EmailMessage()
        message["From"] = formataddr((settings.mail_from_name, settings.mail_from_address))
        message["To"] = recipient
        message["Subject"] = task.subject
        message["Message-ID"] = stable_message_id(task)
        message["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        message.set_content(
            f"{task.body_text}\n\n发送者：{settings.mail_from_name} "
            f"<{settings.mail_from_address}>\n退订：{unsubscribe_url}\n"
        )
        try:
            result = (mail_provider or get_mail_provider()).send(message)
        except DomainError as error:
            session.rollback()
            attempt.status = "failed"
            attempt.error_safe = error.code
            if error.code == "MAIL_TEMPORARY_FAILURE" and attempt.attempt_no < get_settings().outreach_max_attempts:
                available_at = utc_now() + timedelta(seconds=60 * attempt.attempt_no)
                schedule_send_retry(session, task, error.code, available_at)
                session.commit()
                return {"status": "retry_scheduled", "task_id": str(task.id), "scheduled_at": available_at.isoformat()}
            task.status = "failed"
            task.last_error = error.code
            session.commit()
            raise
        task.status = "sent"
        task.sent_at = utc_now()
        task.version += 1
        attempt.status = "succeeded"
        attempt.provider_message_id = result.provider_message_id
        session.add(
            Interaction(
                org_id=task.org_id,
                lead_id=task.lead_id,
                contact_id=point.contact_id,
                type="email",
                direction="outbound",
                content_text=f"{task.subject}\n\n{task.body_text}",
                metadata_safe={"provider_message_id": result.provider_message_id, "provider": settings.mail_provider},
            )
        )
        append_audit(
            session,
            task.approved_by,
            "outreach.send",
            "outreach_task",
            task.id,
            after={"status": "sent", "provider": settings.mail_provider},
        )
        session.commit()
        return {
            "status": "sent",
            "task_id": str(task.id),
            "provider_message_id": result.provider_message_id,
            "delivery_mode": "local_capture" if settings.mail_provider == "mailpit" else "smtp",
        }
    finally:
        release_send_locks(session, lock_keys)
        session.close()


def unsubscribe_with_token(db: Session, raw_token: str) -> None:
    token = db.scalar(select(UnsubscribeToken).where(UnsubscribeToken.token_hash == token_digest(raw_token)))
    if not token or token.purpose != "unsubscribe":
        raise DomainError(404, "NOT_FOUND", "退订链接无效")
    if token.revoked_at:
        return
    expires = token.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= utc_now():
        raise DomainError(404, "NOT_FOUND", "退订链接已过期")
    point = db.get(ContactPoint, token.contact_point_id)
    suppress_contact_point(db, point, "email_unsubscribe", None)
    token.revoked_at = utc_now()
