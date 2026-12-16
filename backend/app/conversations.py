from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai import run_ai_reception
from .channels.schemas import NormalizedEvent
from .comment_intent import assess_comment
from .errors import not_found
from .models import (
    ChannelAccount,
    Contact,
    Conversation,
    HandoffEvent,
    KnowledgeItem,
    Lead,
    LeadScoreEvent,
    Message,
)
from .permissions import is_opt_out_text, opt_out, set_permission
from .scoring import score_lead
from .state_machine import transition
from .time import utcnow


def _get_or_create_contact(db: Session, account: ChannelAccount, event: NormalizedEvent) -> Contact:
    contact = db.scalar(select(Contact).where(
        Contact.channel_account_id == account.id,
        Contact.external_ref == event.contact.external_ref,
    ))
    if contact is None:
        contact = Contact(
            channel_account_id=account.id,
            external_ref=event.contact.external_ref,
            display_name=event.contact.display_name,
        )
        db.add(contact)
        db.flush()
    return contact


def _get_or_create_conversation(
    db: Session, account: ChannelAccount, contact: Contact, event: NormalizedEvent
) -> Conversation:
    conversation = db.scalar(select(Conversation).where(
        Conversation.channel_account_id == account.id,
        Conversation.external_ref == event.conversation.external_ref,
    ))
    if conversation is None:
        conversation = Conversation(
            channel_account_id=account.id,
            contact_id=contact.id,
            external_ref=event.conversation.external_ref,
            source_type="COMMENT" if event.event_type == "comment.created" else "DM",
            source_content_ref=event.attribution.content_ref,
            status="NEW",
        )
        db.add(conversation)
        db.flush()
    return conversation


def _get_or_create_lead(db: Session, conversation: Conversation, event: NormalizedEvent) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.conversation_id == conversation.id))
    if lead is None:
        product_id = event.attribution.product_id
        if not product_id and event.attribution.content_ref:
            product_id = db.scalar(select(KnowledgeItem.product_id).where(
                KnowledgeItem.note_ref == event.attribution.content_ref,
                KnowledgeItem.status == "PUBLISHED",
            ).limit(1))
        lead = Lead(
            contact_id=conversation.contact_id,
            conversation_id=conversation.id,
            product_id=product_id,
            source_type=conversation.source_type or "DM",
            source_content_ref=conversation.source_content_ref,
            status="REVIEW_REQUIRED" if event.event_type == "comment.created" else "NEW",
            next_action="仅审核公开回复；不得据此自动私信" if event.event_type == "comment.created" else None,
        )
        db.add(lead)
        db.flush()
    return lead


def ingest_event(db: Session, event: NormalizedEvent, raw_event_id: str) -> dict:
    account = db.scalar(select(ChannelAccount).where(
        ChannelAccount.provider == event.provider,
        ChannelAccount.external_ref == event.account_ref,
    ))
    if account is None:
        raise ValueError(f"Unknown channel account: {event.account_ref}")
    if account.status != "ACTIVE":
        raise ValueError("Channel account is not active")

    contact = _get_or_create_contact(db, account, event)
    conversation = _get_or_create_conversation(db, account, contact, event)
    lead = _get_or_create_lead(db, conversation, event)
    permission_by_event = {
        "dm.message.created": "INBOUND_DM",
        "comment.created": "COMMENT_ONLY",
        "lead.form.submitted": "AD_LEAD",
    }
    permission = set_permission(
        db, contact, permission_by_event[event.event_type], raw_event_id,
        "authorized_lead_follow_up" if event.event_type == "lead.form.submitted" else None,
    )

    if event.event_type == "lead.form.submitted":
        lead.extracted_fields = {**lead.extracted_fields, **event.lead_fields}
        lead.status = "LEAD_CAPTURED"
        lead.next_action = "人工确认留资并按授权范围跟进"
        if conversation.status != "LEAD_CAPTURED":
            transition(conversation, "LEAD_CAPTURED")
        db.commit()
        return {"conversation_id": conversation.id, "lead_id": lead.id, "lead_captured": True}

    inbound = db.scalar(select(Message).where(Message.provider_message_id == event.message.external_ref))
    if inbound:
        db.commit()
        return {"conversation_id": conversation.id, "message_id": inbound.id, "duplicate_message": True}

    text = event.message.text or ""
    inbound = Message(
        conversation_id=conversation.id,
        direction="INBOUND",
        message_type=event.message.type,
        content_json={"text": text} if event.message.type == "text" else {"text": text, "raw_type": event.message.type},
        provider_message_id=event.message.external_ref,
        delivery_status="RECEIVED" if event.message.type == "text" else "UNSUPPORTED",
    )
    db.add(inbound)
    db.flush()
    conversation.last_user_message_at = event.occurred_at
    conversation.version += 1

    if is_opt_out_text(text):
        _, cancelled = opt_out(db, contact.id, "用户在入站消息中要求停止联系")
        db.commit()
        return {"conversation_id": conversation.id, "message_id": inbound.id, "opt_out": True, "cancelled": cancelled}

    valid_count = db.scalar(select(func.count(Message.id)).where(
        Message.conversation_id == conversation.id,
        Message.direction == "INBOUND",
        Message.delivery_status == "RECEIVED",
    )) or 0
    source_matches_product = bool(lead.product_id and conversation.source_content_ref)
    score = score_lead(text, source_matches_product, valid_count)
    comment_assessment = assess_comment(text, source_matches_product) if event.event_type == "comment.created" else None
    lead.score = max(lead.score, score.score)
    lead.score_reasons = score.reasons
    if comment_assessment:
        lead.score_reasons = [*score.reasons, {
            "rule": "comment_intent",
            "points": 0,
            "reason": comment_assessment.reason,
        }]
    lead.extracted_fields = {
        **lead.extracted_fields,
        **{key: value for key, value in score.extracted_fields.items() if value is not None},
    }
    db.add(LeadScoreEvent(lead_id=lead.id, score=score.score, reasons=lead.score_reasons))

    if permission.permission in {"OPT_OUT", "BLOCKED"}:
        db.commit()
        return {"conversation_id": conversation.id, "message_id": inbound.id, "blocked": True}
    if event.event_type == "comment.created":
        lead.status = comment_assessment.status
        lead.review_reason = comment_assessment.reason
        lead.next_action = {
            "REVIEW_REQUIRED": "仅审核公开回复；不得据此自动私信",
            "NEEDS_HUMAN": "投诉或舆情风险，仅由人工在授权公开场景处理",
            "REJECTED": "广告或推广内容，无需跟进",
            "IGNORED": "未发现明确课程需求，无需跟进",
        }[comment_assessment.status]
        if conversation.status in {"NEW", "REVIEW_REQUIRED"}:
            if comment_assessment.status == "NEEDS_HUMAN":
                transition(conversation, "HUMAN_ACTIVE")
                conversation.human_active = True
            elif comment_assessment.status in {"IGNORED", "REJECTED"}:
                transition(conversation, "CLOSED")
            else:
                transition(conversation, "REVIEW_REQUIRED")
        db.commit()
        return {
            "conversation_id": conversation.id,
            "message_id": inbound.id,
            "review_required": comment_assessment.status == "REVIEW_REQUIRED",
            "classification": comment_assessment.status,
        }

    if conversation.status in {"NEW", "REVIEW_REQUIRED", "CLOSED"}:
        transition(conversation, "AI_ACTIVE")
    ai_run = None
    if event.message.type == "text" and not conversation.human_active and conversation.status == "AI_ACTIVE":
        ai_run = run_ai_reception(db, conversation, inbound)
    db.commit()
    return {
        "conversation_id": conversation.id,
        "message_id": inbound.id,
        "lead_id": lead.id,
        "ai_run_id": ai_run.id if ai_run else None,
    }
