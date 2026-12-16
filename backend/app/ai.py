import time
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .errors import DomainError
from .knowledge import retrieve_knowledge
from .models import AiRun, ChannelAccount, Conversation, HandoffEvent, KnowledgeItem, Lead, Message
from .outbox import create_outbound
from .state_machine import transition
from .time import utcnow


class AiReply(BaseModel):
    reply_text: str
    intent: str = "course_inquiry"
    lead_fields: dict[str, Any] = Field(default_factory=dict)
    knowledge_refs: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    handoff_required: bool = False
    handoff_reason: str | None = None
    opt_out_detected: bool = False


HANDOFF_WORDS = {
    "人工": "用户明确要求人工",
    "投诉": "投诉或负面风险",
    "退款": "退款需人工处理",
    "合同": "合同需人工处理",
    "议价": "议价需人工处理",
    "我要报名": "准备报名，转人工确认",
    "预约": "预约需人工确认",
}


def _course_catalog_tool(product_id: str) -> dict[str, Any]:
    return {
        "product_id": product_id,
        "available": product_id == "yashanghui_entrepreneur_program",
        "display_text": "课程资料工具查询：亚商汇学费标准为 29,800 元/年，包含课程学习、资料及部分活动费用；当期费用请以官方报名确认为准。",
    }


def _generate(text: str, items: list[KnowledgeItem]) -> AiReply:
    for word, reason in HANDOFF_WORDS.items():
        if word in text:
            return AiReply(
                reply_text="已为您转接人工，请稍候。",
                confidence=0.98,
                handoff_required=True,
                handoff_reason=reason,
            )
    if not items:
        return AiReply(
            reply_text="这个问题暂时没有可靠知识依据，已转人工处理。",
            confidence=0.0,
            handoff_required=True,
            handoff_reason="NO_RELIABLE_KNOWLEDGE",
        )
    item = items[0]
    if any(word in text for word in ("价格", "多少钱", "费用", "学费", "收费")):
        price = _course_catalog_tool(item.product_id)
        if price["available"]:
            return AiReply(
                reply_text=price["display_text"],
                knowledge_refs=[f"{item.id}:v{item.version}"],
                confidence=0.95,
                lead_fields={"interest": item.product_id},
            )
    for item in items:
        ref = f"{item.id}:v{item.version}"
        for faq in item.faq:
            keywords = faq.get("keywords", [])
            if any(keyword in text for keyword in keywords):
                return AiReply(
                    reply_text=faq["answer"],
                    knowledge_refs=[ref],
                    confidence=0.9,
                    lead_fields={"interest": item.product_id},
                )
    return AiReply(
        reply_text="现有知识无法可靠回答这个问题，已转人工处理。",
        knowledge_refs=[f"{items[0].id}:v{items[0].version}"],
        confidence=0.2,
        handoff_required=True,
        handoff_reason="LOW_CONFIDENCE",
    )


def run_ai_reception(db: Session, conversation: Conversation, inbound: Message) -> AiRun:
    settings = get_settings()
    started = time.perf_counter()
    items = retrieve_knowledge(db, conversation.source_content_ref)
    recent_count = db.scalar(
        select(func.count(Message.id)).where(
            Message.conversation_id == conversation.id,
            Message.direction == "INBOUND",
        )
    ) or 0
    result = _generate(inbound.content_json.get("text", ""), items)
    result.lead_fields["valid_message_count"] = recent_count
    run = AiRun(
        conversation_id=conversation.id,
        message_id=inbound.id,
        model="mock-rules-v1",
        prompt_version=settings.prompt_version,
        knowledge_refs=result.knowledge_refs,
        output=result.model_dump(),
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    db.add(run)
    db.flush()

    lead = db.scalar(select(Lead).where(Lead.conversation_id == conversation.id))
    if lead:
        fields = {key: value for key, value in result.lead_fields.items() if key != "valid_message_count"}
        lead.extracted_fields = {**lead.extracted_fields, **fields}
        if result.handoff_required:
            lead.status = "NEEDS_HUMAN"
            lead.next_action = result.handoff_reason

    if result.handoff_required and not conversation.human_active:
        previous = conversation.status
        transition(conversation, "HUMAN_ACTIVE")
        conversation.human_active = True
        db.add(HandoffEvent(
            conversation_id=conversation.id,
            event_type="AI_HANDOFF",
            actor_id="mock-ai",
            reason=result.handoff_reason or "AI 转人工",
            from_status=previous,
            to_status="HUMAN_ACTIVE",
        ))
        db.flush()
        return run

    account = db.get(ChannelAccount, conversation.channel_account_id)
    allowed_accounts = settings.allowed_account_ids
    account_allowed = account.id in allowed_accounts or "*" in allowed_accounts
    if (
        settings.ai_auto_send_enabled
        and account.ai_enabled
        and account_allowed
        and not conversation.human_active
    ):
        try:
            create_outbound(
                db,
                conversation,
                actor_type="ai",
                actor_id="mock-ai",
                text=result.reply_text,
                knowledge_refs=result.knowledge_refs,
                ai_run_id=run.id,
            )
        except DomainError as error:
            if error.code != "send_policy_denied":
                raise
            run.status = "POLICY_DENIED"
            run.error = error.message
    return run
