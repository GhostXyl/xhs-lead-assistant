from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_db
from ...errors import DomainError
from ...models import (
    AIRun,
    ContactPoint,
    Lead,
    OutreachApproval,
    OutreachTask,
    SendAttempt,
    User,
)
from ...schemas.outreach import ApprovalRequest, DraftCreate, RecoverRequest, RejectRequest, TaskEdit, VersionRequest
from ...security import decrypt_contact_value, mask_contact_value
from ...services.jobs.service import enqueue_background_job
from ...services.outreach.recovery import recover_unknown_task
from ...services.outreach.service import (
    approve_task,
    cancel_task,
    create_draft_task,
    edit_task,
    enqueue_task,
    reject_task,
    submit_review,
)
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/outreach", tags=["outreach"])
ai_router = APIRouter(prefix="/ai-runs", tags=["ai"])


def find_task(db: Session, task_id: str, actor: User) -> OutreachTask:
    try:
        task = db.get(OutreachTask, UUID(task_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "触达任务不存在") from error
    if not task or task.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "触达任务不存在")
    return task


def task_payload(db: Session, task: OutreachTask) -> dict:
    ai_run = db.get(AIRun, task.ai_run_id) if task.ai_run_id else None
    point = db.get(ContactPoint, task.contact_point_id)
    return {
        "id": str(task.id),
        "lead_id": str(task.lead_id),
        "contact_point_id": str(point.id),
        "contact_id": str(point.contact_id),
        "contact_eligibility": point.outreach_eligibility,
        "contact_point_version": point.version,
        "recipient": mask_contact_value(point.kind, decrypt_contact_value(point.value_ciphertext)),
        "purpose": task.purpose,
        "subject": task.subject,
        "body_text": task.body_text,
        "status": task.status,
        "content_sha256": task.content_sha256,
        "version": task.version,
        "last_error": task.last_error,
        "delivery_mode": "local_capture" if get_settings().mail_provider == "mailpit" else "smtp",
        "ai_run": {
            "id": str(ai_run.id),
            "provider": ai_run.provider,
            "model": ai_run.model,
            "generator_label": ai_run.generator_label,
            "validation_status": ai_run.validation_status,
            "evidence_ids": ai_run.input_evidence_ids,
            "warnings": ai_run.output.get("warnings", []),
        }
        if ai_run
        else None,
    }


@router.post("/drafts", status_code=202)
def create_draft(
    payload: DraftCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "operator")(actor)
    lead = db.get(Lead, payload.lead_id)
    point = db.get(ContactPoint, payload.contact_point_id)
    if not lead or not point or lead.org_id != actor.org_id or point.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "线索或联系点不存在")
    key = f"draft:{lead.id}:{idempotency_key}"
    task = create_draft_task(
        db,
        lead,
        point,
        actor,
        payload.purpose,
        payload.template_version,
        key,
        payload.provider or get_settings().ai_provider,
    )
    job = enqueue_background_job(
        db,
        "draft",
        f"draft-task:{task.id}:{idempotency_key}",
        {"task_id": str(task.id)},
        "ai",
        org_id=task.org_id,
    )
    db.commit()
    return {"task_id": str(task.id), "job_id": str(job.id), "status": task.status}


@router.get("/tasks")
def list_tasks(
    status: str | None = None,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    statement = select(OutreachTask).where(OutreachTask.org_id == actor.org_id)
    if status:
        statement = statement.where(OutreachTask.status == status)
    tasks = db.scalars(statement.order_by(OutreachTask.created_at.desc()).limit(100)).all()
    return {"items": [task_payload(db, task) for task in tasks]}


@router.get("/tasks/{task_id}")
def get_task(task_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    task = find_task(db, task_id, actor)
    approvals = db.scalars(
        select(OutreachApproval).where(OutreachApproval.task_id == task.id).order_by(OutreachApproval.created_at)
    ).all()
    attempts = db.scalars(select(SendAttempt).where(SendAttempt.task_id == task.id)).all()
    return {
        **task_payload(db, task),
        "approvals": [
            {
                "actor_id": str(item.actor_id),
                "action": item.action,
                "content_sha256": item.content_sha256,
                "note": item.note,
                "created_at": item.created_at.isoformat(),
            }
            for item in approvals
        ],
        "attempts": [
            {
                "attempt_no": item.attempt_no,
                "status": item.status,
                "provider_message_id": item.provider_message_id,
                "error_safe": item.error_safe,
            }
            for item in attempts
        ],
    }


@router.patch("/tasks/{task_id}")
def patch_task(
    task_id: str,
    payload: TaskEdit,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "approver")(actor)
    task = find_task(db, task_id, actor)
    values = payload.model_dump(exclude={"version"}, exclude_unset=True)
    if payload.contact_point_id:
        point = db.get(ContactPoint, payload.contact_point_id)
        lead = db.get(Lead, task.lead_id)
        if not point or point.org_id != actor.org_id or point.contact_id != lead.primary_contact_id:
            raise DomainError(422, "VALIDATION_ERROR", "联系点不属于该线索")
    edit_task(db, task, actor, values, payload.version)
    db.commit()
    return task_payload(db, task)


@router.post("/tasks/{task_id}/submit-review")
def submit(
    task_id: str,
    payload: VersionRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "approver")(actor)
    task = submit_review(db, find_task(db, task_id, actor), actor, payload.version)
    db.commit()
    return task_payload(db, task)


@router.post("/tasks/{task_id}/approve")
def approve(
    task_id: str,
    payload: ApprovalRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    task = approve_task(
        db,
        find_task(db, task_id, actor),
        actor,
        payload.version,
        payload.content_sha256,
        payload.note,
    )
    db.commit()
    return task_payload(db, task)


@router.post("/tasks/{task_id}/reject")
def reject(
    task_id: str,
    payload: RejectRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    task = reject_task(db, find_task(db, task_id, actor), actor, payload.version, payload.reason)
    db.commit()
    return task_payload(db, task)


@router.post("/tasks/{task_id}/enqueue", status_code=202)
def enqueue(
    task_id: str,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "approver")(actor)
    task = find_task(db, task_id, actor)
    job = enqueue_task(db, task, actor, idempotency_key)
    db.commit()
    return {"job_id": str(job.id), "status": task.status}


@router.post("/tasks/{task_id}/cancel")
def cancel(
    task_id: str,
    payload: RejectRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("sales", "approver")(actor)
    task = cancel_task(db, find_task(db, task_id, actor), actor, payload.version, payload.reason)
    db.commit()
    return task_payload(db, task)


@router.post("/tasks/{task_id}/recover", status_code=202)
def recover(
    task_id: str,
    payload: RecoverRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("approver")(actor)
    task = find_task(db, task_id, actor)
    job = recover_unknown_task(db, task, actor, payload.version, payload.provider_outcome)
    db.commit()
    return {"job_id": str(job.id), "status": task.status}


@ai_router.get("/{run_id}")
def get_ai_run(run_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    try:
        run = db.get(AIRun, UUID(run_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "AI 运行记录不存在") from error
    if not run or run.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "AI 运行记录不存在")
    return {
        "id": str(run.id),
        "provider": run.provider,
        "model": run.model,
        "purpose": run.purpose,
        "schema_version": run.schema_version,
        "prompt_template_version": run.prompt_template_version,
        "input_evidence_ids": run.input_evidence_ids,
        "output": run.output,
        "validation_status": run.validation_status,
        "latency_ms": run.latency_ms,
        "generator_label": run.generator_label,
    }
