from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from ...errors import DomainError
from ...models import ContactPoint, Lead, OutreachTask, User, utc_now
from ..audit.service import append_audit
from .service import active_suppression, enqueue_task, validate_eligibility


def mark_stale_sending(db, timeout_seconds: int = 300) -> int:
    cutoff = utc_now() - timedelta(seconds=timeout_seconds)
    tasks = db.scalars(
        select(OutreachTask).where(OutreachTask.status == "sending", OutreachTask.updated_at < cutoff)
    ).all()
    for task in tasks:
        task.status = "failed"
        task.last_error = "MAIL_UNKNOWN_RESULT"
        task.version += 1
        append_audit(
            db,
            None,
            "outreach.unknown_result",
            "outreach_task",
            task.id,
            after={"status": "failed", "reason": "MAIL_UNKNOWN_RESULT"},
            org_id=task.org_id,
        )
    return len(tasks)


def recover_unknown_task(db, task: OutreachTask, actor: User, version: int, provider_outcome: str):
    if task.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "触达任务版本已变化")
    if task.status != "failed" or task.last_error != "MAIL_UNKNOWN_RESULT":
        raise DomainError(409, "INVALID_STATE_TRANSITION", "只有结果未知的任务可以恢复")
    if provider_outcome != "not_delivered":
        raise DomainError(422, "VALIDATION_ERROR", "必须先人工确认 Provider 未接受邮件")
    lead = db.get(Lead, task.lead_id)
    point = db.get(ContactPoint, task.contact_point_id)
    if lead.status not in {"qualified", "nurturing"}:
        raise DomainError(409, "LEAD_INELIGIBLE", "线索已不合格")
    validate_eligibility(db, point, task.purpose)
    if active_suppression(db, point):
        raise DomainError(409, "SUPPRESSED", "联系点已在抑制名单")
    task.status = "approved"
    task.last_error = None
    task.version += 1
    append_audit(
        db, actor.id, "outreach.recover", "outreach_task", task.id, after={"provider_outcome": provider_outcome}
    )
    return enqueue_task(db, task, actor, f"recovery:{uuid4()}")
