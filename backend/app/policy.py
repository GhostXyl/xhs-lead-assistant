from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .knowledge import is_effective
from .models import ChannelAccount, Conversation, KnowledgeItem, Message, SendDecisionLog, SuppressionEntry
from .permissions import ALLOWED_DM_PERMISSIONS, HUMAN_ONLY_PERMISSIONS, current_permission
from .time import ensure_utc, utcnow


class SendPolicyInput(BaseModel):
    conversation_id: str
    actor_type: str
    message_type: str = "text"
    content: dict
    candidate_knowledge_refs: list[str] = []


class SendDecision(BaseModel):
    allowed: bool
    requires_approval: bool = False
    reasons: list[str]
    policy_version: str


FORBIDDEN_CLAIMS = ("保证通过", "百分百通过", "无效退款", "稳赚", "加微信", "私下转账")


def _within_ai_hours(value: str) -> bool:
    try:
        start_text, end_text = value.split("-", 1)
        start = datetime.strptime(start_text, "%H:%M").time()
        end = datetime.strptime(end_text, "%H:%M").time()
        current = datetime.now(ZoneInfo("Asia/Shanghai")).time()
        return start <= current <= end if start <= end else current >= start or current <= end
    except (ValueError, TypeError):
        return False


def evaluate_send(db: Session, data: SendPolicyInput) -> SendDecision:
    settings = get_settings()
    reasons: list[str] = []
    conversation = db.get(Conversation, data.conversation_id)
    if conversation is None:
        reasons.append("CONVERSATION_NOT_FOUND")
    else:
        if conversation.status in {"CLOSED", "CLOSED_OPT_OUT"}:
            reasons.append("CONVERSATION_CLOSED")
        permission = current_permission(db, conversation.contact_id)
        current = permission.permission if permission else "REVIEW_REQUIRED"
        if current not in ALLOWED_DM_PERMISSIONS | HUMAN_ONLY_PERMISSIONS:
            reasons.append(f"PERMISSION_{current}")
        if current in HUMAN_ONLY_PERMISSIONS and data.actor_type != "human":
            reasons.append("AD_LEAD_HUMAN_ONLY")
        if db.scalar(select(SuppressionEntry).where(SuppressionEntry.contact_id == conversation.contact_id)):
            reasons.append("SUPPRESSED")
        if data.actor_type == "ai" and conversation.human_active:
            reasons.append("HUMAN_ACTIVE")
        if data.actor_type == "human" and not conversation.human_active:
            reasons.append("HUMAN_TAKEOVER_REQUIRED")
        if data.actor_type == "ai" and not conversation.channel_account_id:
            reasons.append("ACCOUNT_REQUIRED")
        if data.actor_type == "ai":
            if not settings.ai_auto_send_enabled:
                reasons.append("GLOBAL_AI_DISABLED")
            if conversation.channel_account_id not in settings.allowed_account_ids and "*" not in settings.allowed_account_ids:
                reasons.append("AI_ACCOUNT_NOT_ALLOWED")
            if not _within_ai_hours(settings.ai_allowed_hours):
                reasons.append("OUTSIDE_AI_ALLOWED_HOURS")
            account = db.get(ChannelAccount, conversation.channel_account_id)
            if not account or account.status != "ACTIVE" or not account.ai_enabled:
                reasons.append("ACCOUNT_AI_DISABLED")
        if conversation.last_user_message_at:
            window_end = ensure_utc(conversation.last_user_message_at) + timedelta(hours=settings.send_window_hours)
            if utcnow() > window_end:
                reasons.append("SEND_WINDOW_EXPIRED")
        else:
            reasons.append("NO_INBOUND_MESSAGE")

        since = utcnow() - timedelta(hours=24)
        contact_count = db.scalar(
            select(func.count(Message.id))
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(
                Conversation.contact_id == conversation.contact_id,
                Message.direction == "OUTBOUND",
                Message.delivery_status == "SENT",
                Message.created_at >= since,
            )
        )
        if contact_count >= settings.max_outbound_per_contact:
            reasons.append("CONTACT_FREQUENCY_LIMIT")
        account_count = db.scalar(
            select(func.count(Message.id))
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(
                Conversation.channel_account_id == conversation.channel_account_id,
                Message.direction == "OUTBOUND",
                Message.delivery_status == "SENT",
                Message.created_at >= since,
            )
        )
        if account_count >= settings.max_outbound_per_account:
            reasons.append("ACCOUNT_FREQUENCY_LIMIT")

    text = str(data.content.get("text", ""))
    if not text.strip():
        reasons.append("EMPTY_CONTENT")
    for claim in FORBIDDEN_CLAIMS:
        if claim in text:
            reasons.append(f"FORBIDDEN_CONTENT:{claim}")
    if data.actor_type == "ai":
        if not data.candidate_knowledge_refs:
            reasons.append("KNOWLEDGE_REFERENCE_REQUIRED")
        for ref in data.candidate_knowledge_refs:
            item_id = ref.split(":", 1)[0]
            item = db.get(KnowledgeItem, item_id)
            if item is None or not is_effective(item):
                reasons.append(f"INVALID_KNOWLEDGE:{ref}")

    decision = SendDecision(
        allowed=not reasons,
        reasons=reasons or ["ALLOWED"],
        policy_version=settings.policy_version,
    )
    db.add(SendDecisionLog(
        conversation_id=data.conversation_id,
        actor_type=data.actor_type,
        allowed=decision.allowed,
        requires_approval=False,
        reasons=decision.reasons,
        policy_version=decision.policy_version,
    ))
    db.flush()
    return decision
