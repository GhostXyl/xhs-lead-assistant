from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Contact, ContactPermission, Conversation, Lead, Message, OutboxMessage, SuppressionEntry
from .state_machine import transition
from .time import utcnow

ALLOWED_DM_PERMISSIONS = {"INBOUND_DM", "USER_CONSENTED"}
HUMAN_ONLY_PERMISSIONS = {"AD_LEAD"}
OPT_OUT_WORDS = ("不要再发", "别联系我", "不要联系", "停止联系", "退订", "不需要了")


def current_permission(db: Session, contact_id: str) -> ContactPermission | None:
    return db.scalar(
        select(ContactPermission)
        .where(ContactPermission.contact_id == contact_id)
        .order_by(ContactPermission.created_at.desc(), ContactPermission.id.desc())
        .limit(1)
    )


def set_permission(
    db: Session,
    contact: Contact,
    permission: str,
    evidence_ref: str,
    purpose: str | None = None,
) -> ContactPermission:
    current = current_permission(db, contact.id)
    if current and current.permission in {"OPT_OUT", "BLOCKED"}:
        return current
    if current and current.permission == "INBOUND_DM" and permission == "COMMENT_ONLY":
        return current
    if current and current.permission == permission:
        return current
    item = ContactPermission(
        contact_id=contact.id,
        channel_account_id=contact.channel_account_id,
        permission=permission,
        purpose=purpose,
        evidence_ref=evidence_ref,
        granted_at=utcnow(),
    )
    db.add(item)
    db.flush()
    return item


def is_opt_out_text(text: str) -> bool:
    return any(word in text for word in OPT_OUT_WORDS)


def opt_out(db: Session, contact_id: str, reason: str) -> tuple[ContactPermission, int]:
    contact = db.get(Contact, contact_id)
    current = current_permission(db, contact_id)
    if current is None:
        raise ValueError("Contact permission is required before opt-out")
    if current.permission != "OPT_OUT":
        current.revoked_at = utcnow()
        permission = ContactPermission(
            contact_id=contact_id,
            channel_account_id=contact.channel_account_id,
            permission="OPT_OUT",
            purpose="stop_contact",
            evidence_ref="user_request",
            granted_at=utcnow(),
        )
        db.add(permission)
    else:
        permission = current
    if not db.scalar(select(SuppressionEntry).where(SuppressionEntry.contact_id == contact_id)):
        db.add(SuppressionEntry(contact_id=contact_id, reason=reason))

    conversations = db.scalars(select(Conversation).where(Conversation.contact_id == contact_id)).all()
    for conversation in conversations:
        if conversation.status != "CLOSED_OPT_OUT":
            transition(conversation, "CLOSED_OPT_OUT")
        lead = db.scalar(select(Lead).where(Lead.conversation_id == conversation.id))
        if lead:
            lead.status = "CLOSED_OPT_OUT"
            lead.next_action = None
            lead.next_action_at = None
            lead.version += 1

    pending = db.execute(
        select(OutboxMessage, Message)
        .join(Message, OutboxMessage.message_id == Message.id)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.contact_id == contact_id, OutboxMessage.status.in_(["PENDING", "RETRY"]))
    ).all()
    cancelled = 0
    for task, message in pending:
        task.status = "CANCELLED"
        task.last_error_code = "OPT_OUT"
        task.last_error_message = reason
        message.delivery_status = "CANCELLED"
        cancelled += 1
    db.flush()
    return permission, cancelled
