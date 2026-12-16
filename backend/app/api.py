from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .api_schemas import HumanMessageCreate, KnowledgeCreate, LeadPatch, OptOutRequest, ReviewDecision, VersionedAction
from .audit import record_audit
from .config import get_settings
from .db import get_db
from .crm import sync_captured_leads
from .errors import DomainError, not_found, version_conflict
from .knowledge import publish_knowledge
from .models import (
    AiRun,
    AuditLog,
    Contact,
    ContactPermission,
    Conversation,
    HandoffEvent,
    KnowledgeItem,
    Lead,
    Message,
    OutboxMessage,
    SendDecisionLog,
)
from .outbox import create_outbound, process_outbox
from .permissions import current_permission, opt_out
from .security import Actor, mask_sensitive, require_roles
from .state_machine import transition
from .time import utcnow

router = APIRouter(prefix="/api/v1")


def conversation_dict(item: Conversation, contact: Contact | None = None) -> dict:
    return {
        "id": item.id,
        "status": item.status,
        "source_type": item.source_type,
        "source_content_ref": item.source_content_ref,
        "contact_ref": contact.external_ref if contact else None,
        "contact_name": contact.display_name if contact else None,
        "assigned_agent_id": item.assigned_agent_id,
        "human_active": item.human_active,
        "last_user_message_at": item.last_user_message_at,
        "last_outbound_at": item.last_outbound_at,
        "updated_at": item.updated_at,
        "version": item.version,
    }


def lead_dict(item: Lead) -> dict:
    return {
        "id": item.id,
        "conversation_id": item.conversation_id,
        "product_id": item.product_id,
        "source_type": item.source_type,
        "source_content_ref": item.source_content_ref,
        "status": item.status,
        "score": item.score,
        "score_reasons": item.score_reasons,
        "extracted_fields": mask_sensitive(item.extracted_fields),
        "owner_agent_id": item.owner_agent_id,
        "next_action": item.next_action,
        "next_action_at": item.next_action_at,
        "crm_external_id": item.crm_external_id,
        "review_reason": item.review_reason,
        "updated_at": item.updated_at,
        "version": item.version,
    }


@router.get("/conversations")
def list_conversations(
    status: str | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    statement = select(Conversation, Contact).join(Contact, Conversation.contact_id == Contact.id)
    if status:
        statement = statement.where(Conversation.status == status)
    if q:
        statement = statement.where(or_(Contact.external_ref.contains(q), Contact.display_name.contains(q)))
    rows = db.execute(statement.order_by(Conversation.updated_at.desc()).limit(limit)).all()
    return {"items": [conversation_dict(item, contact) for item, contact in rows], "total": len(rows)}


@router.get("/conversations/{item_id}")
def get_conversation(
    item_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = db.get(Conversation, item_id)
    if item is None:
        raise not_found("会话")
    contact = db.get(Contact, item.contact_id)
    messages = db.scalars(select(Message).where(Message.conversation_id == item.id).order_by(Message.created_at)).all()
    lead = db.scalar(select(Lead).where(Lead.conversation_id == item.id))
    runs = db.scalars(select(AiRun).where(AiRun.conversation_id == item.id).order_by(AiRun.created_at)).all()
    decisions = db.scalars(select(SendDecisionLog).where(SendDecisionLog.conversation_id == item.id).order_by(SendDecisionLog.created_at)).all()
    permission = current_permission(db, item.contact_id)
    return {
        **conversation_dict(item, contact),
        "contact_permission": permission.permission if permission else "REVIEW_REQUIRED",
        "messages": [{
            "id": message.id,
            "direction": message.direction,
            "type": message.message_type,
            "content": message.content_json,
            "delivery_status": message.delivery_status,
            "provider_message_id": message.provider_message_id,
            "created_at": message.created_at,
        } for message in messages],
        "lead": lead_dict(lead) if lead else None,
        "ai_runs": [{
            "id": run.id,
            "message_id": run.message_id,
            "model": run.model,
            "prompt_version": run.prompt_version,
            "knowledge_refs": run.knowledge_refs,
            "output": run.output,
            "status": run.status,
            "latency_ms": run.latency_ms,
            "created_at": run.created_at,
        } for run in runs],
        "send_decisions": [{
            "actor_type": decision.actor_type,
            "allowed": decision.allowed,
            "reasons": decision.reasons,
            "policy_version": decision.policy_version,
            "created_at": decision.created_at,
        } for decision in decisions],
    }


def checked_conversation(db: Session, item_id: str, version: int) -> Conversation:
    item = db.get(Conversation, item_id)
    if item is None:
        raise not_found("会话")
    if item.version != version:
        raise version_conflict()
    return item


@router.post("/conversations/{item_id}/takeover")
def takeover(
    item_id: str,
    data: VersionedAction,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = checked_conversation(db, item_id, data.version)
    previous = item.status
    if item.status == "CLOSED_OPT_OUT":
        raise DomainError("退订会话不能接管发送", 409)
    transition(item, "HUMAN_ACTIVE")
    item.human_active = True
    item.assigned_agent_id = actor.id
    db.add(HandoffEvent(conversation_id=item.id, event_type="TAKEOVER", actor_id=actor.id, reason=data.reason, from_status=previous, to_status=item.status))
    record_audit(db, actor.id, "conversation.takeover", "conversation", item.id, {"reason": data.reason})
    db.commit()
    return conversation_dict(item, db.get(Contact, item.contact_id))


@router.post("/conversations/{item_id}/release")
def release(
    item_id: str,
    data: VersionedAction,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("supervisor")),
):
    item = checked_conversation(db, item_id, data.version)
    permission = current_permission(db, item.contact_id)
    if not permission or permission.permission not in {"INBOUND_DM", "USER_CONSENTED"}:
        raise DomainError("当前沟通授权不允许恢复 AI 私信", 422)
    previous = item.status
    transition(item, "AI_ACTIVE")
    item.human_active = False
    item.assigned_agent_id = None
    db.add(HandoffEvent(conversation_id=item.id, event_type="RELEASE", actor_id=actor.id, reason=data.reason, from_status=previous, to_status=item.status))
    record_audit(db, actor.id, "conversation.release", "conversation", item.id, {"reason": data.reason})
    db.commit()
    return conversation_dict(item, db.get(Contact, item.contact_id))


@router.post("/conversations/{item_id}/messages")
def human_reply(
    item_id: str,
    data: HumanMessageCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = checked_conversation(db, item_id, data.version)
    try:
        message, task = create_outbound(db, item, "human", actor.id, data.text)
    except DomainError:
        db.commit()
        raise
    db.commit()
    return {"message_id": message.id, "outbox_id": task.id, "status": task.status}


@router.post("/conversations/{item_id}/close")
def close_conversation(
    item_id: str,
    data: VersionedAction,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = checked_conversation(db, item_id, data.version)
    transition(item, "CLOSED")
    item.human_active = False
    tasks = db.execute(select(OutboxMessage, Message).join(Message, OutboxMessage.message_id == Message.id).where(
        Message.conversation_id == item.id,
        OutboxMessage.status.in_(["PENDING", "RETRY"]),
    )).all()
    for task, message in tasks:
        task.status = "CANCELLED"
        task.last_error_code = "CONVERSATION_CLOSED"
        message.delivery_status = "CANCELLED"
    record_audit(db, actor.id, "conversation.close", "conversation", item.id, {"reason": data.reason})
    db.commit()
    return conversation_dict(item, db.get(Contact, item.contact_id))


@router.get("/leads")
def list_leads(
    status: str | None = None,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor", "reviewer")),
):
    statement = select(Lead)
    if status:
        statement = statement.where(Lead.status == status)
    items = db.scalars(statement.order_by(Lead.score.desc(), Lead.updated_at.desc())).all()
    return {"items": [lead_dict(item) for item in items], "total": len(items)}


@router.patch("/leads/{item_id}")
def patch_lead(
    item_id: str,
    data: LeadPatch,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = db.get(Lead, item_id)
    if item is None:
        raise not_found("线索")
    if item.version != data.version:
        raise version_conflict()
    changes = data.model_dump(exclude_unset=True, exclude={"version"})
    if "status" in changes and changes["status"] in {"OPT_OUT", "CLOSED_OPT_OUT"}:
        raise DomainError("请使用 opt-out 接口完成退订", 400)
    for key, value in changes.items():
        setattr(item, key, value)
    item.version += 1
    record_audit(db, actor.id, "lead.update", "lead", item.id, {"fields": list(changes)})
    db.commit()
    return lead_dict(item)


@router.post("/leads/{item_id}/opt-out")
def lead_opt_out(
    item_id: str,
    data: OptOutRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    item = db.get(Lead, item_id)
    if item is None:
        raise not_found("线索")
    _, cancelled = opt_out(db, item.contact_id, data.reason)
    record_audit(db, actor.id, "lead.opt_out", "lead", item.id, {"cancelled_outbox": cancelled})
    db.commit()
    return {"status": "OPT_OUT", "cancelled_outbox": cancelled}


@router.get("/review-queue")
def review_queue(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("reviewer", "supervisor")),
):
    items = db.scalars(select(Lead).where(Lead.status == "REVIEW_REQUIRED").order_by(Lead.created_at)).all()
    return {"items": [lead_dict(item) for item in items], "total": len(items)}


@router.post("/review-queue/{item_id}/decision")
def review_decision(
    item_id: str,
    data: ReviewDecision,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("reviewer", "supervisor")),
):
    item = db.get(Lead, item_id)
    if item is None:
        raise not_found("审核线索")
    if item.status != "REVIEW_REQUIRED":
        raise DomainError("该线索不在待审核状态", 409)
    item.status = {"APPROVE": "NEW", "REJECT": "REJECTED", "IGNORE": "IGNORED"}[data.decision]
    item.review_reason = data.reason
    item.reviewed_at = utcnow()
    item.next_action = "仅允许人工公开回复或等待用户主动私信" if data.decision == "APPROVE" else None
    item.version += 1
    record_audit(db, actor.id, "lead.review", "lead", item.id, {"decision": data.decision, "reason": data.reason})
    db.commit()
    return lead_dict(item)


@router.get("/knowledge-items")
def list_knowledge(
    status: str | None = None,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor", "operator", "knowledge_reviewer")),
):
    statement = select(KnowledgeItem)
    if status:
        statement = statement.where(KnowledgeItem.status == status)
    items = db.scalars(statement.order_by(KnowledgeItem.note_ref, KnowledgeItem.version.desc())).all()
    return {"items": items, "total": len(items)}


@router.post("/knowledge-items", status_code=201)
def create_knowledge(
    data: KnowledgeCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("operator", "supervisor")),
):
    latest_version = db.scalar(select(func.max(KnowledgeItem.version)).where(KnowledgeItem.note_ref == data.note_ref)) or 0
    item = KnowledgeItem(**data.model_dump(), version=latest_version + 1, status="DRAFT")
    db.add(item)
    db.flush()
    record_audit(db, actor.id, "knowledge.create", "knowledge_item", item.id, {"note_ref": item.note_ref, "version": item.version})
    db.commit()
    return item


@router.post("/knowledge-items/{item_id}/publish")
def publish(
    item_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("knowledge_reviewer", "supervisor")),
):
    item = publish_knowledge(db, item_id, actor.id)
    record_audit(db, actor.id, "knowledge.publish", "knowledge_item", item.id, {"version": item.version})
    db.commit()
    return item


@router.get("/metrics/overview")
def metrics(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("agent", "supervisor")),
):
    counts = {}
    for key, model, column in [
        ("conversations", Conversation, Conversation.id),
        ("leads", Lead, Lead.id),
        ("lead_captured", Lead, Lead.id),
        ("human_handoffs", HandoffEvent, HandoffEvent.id),
        ("outbox_pending", OutboxMessage, OutboxMessage.id),
        ("outbox_failed", OutboxMessage, OutboxMessage.id),
        ("ai_runs", AiRun, AiRun.id),
        ("policy_denied", SendDecisionLog, SendDecisionLog.id),
    ]:
        statement = select(func.count(column))
        if key == "lead_captured":
            statement = statement.where(Lead.status.in_(["LEAD_CAPTURED", "CRM_SYNCED"]))
        elif key == "outbox_pending":
            statement = statement.where(OutboxMessage.status.in_(["PENDING", "RETRY", "SENDING"]))
        elif key == "outbox_failed":
            statement = statement.where(OutboxMessage.status.in_(["FAILED", "DEAD_LETTER"]))
        elif key == "policy_denied":
            statement = statement.where(SendDecisionLog.allowed.is_(False))
        counts[key] = db.scalar(statement) or 0
    return {**counts, "ai_auto_send_enabled": get_settings().ai_auto_send_enabled}


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("auditor", "supervisor")),
):
    items = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return {"items": items, "total": len(items)}


@router.post("/crm/process")
def process_crm_once(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("supervisor")),
):
    summary = sync_captured_leads(db, actor.id)
    record_audit(db, actor.id, "crm.process", "crm", "local", summary)
    db.commit()
    return summary


@router.post("/outbox/process")
def process_outbox_once(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("supervisor")),
):
    summary = process_outbox(db)
    record_audit(db, actor.id, "outbox.process", "outbox", "local", summary)
    db.commit()
    return summary
