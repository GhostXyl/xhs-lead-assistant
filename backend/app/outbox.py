from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import record_audit
from .channels.registry import get_adapter
from .channels.schemas import ProviderError, SendMessageCommand
from .config import get_settings
from .errors import DomainError
from .models import ChannelAccount, Conversation, Message, OutboxMessage, new_id
from .policy import SendPolicyInput, evaluate_send
from .time import utcnow


def create_outbound(
    db: Session,
    conversation: Conversation,
    actor_type: str,
    actor_id: str,
    text: str,
    knowledge_refs: list[str] | None = None,
    ai_run_id: str | None = None,
) -> tuple[Message, OutboxMessage]:
    content = {"text": text}
    decision = evaluate_send(db, SendPolicyInput(
        conversation_id=conversation.id,
        actor_type=actor_type,
        content=content,
        candidate_knowledge_refs=knowledge_refs or [],
    ))
    if not decision.allowed:
        raise DomainError("发送被策略阻断：" + "、".join(decision.reasons), 422, "send_policy_denied")

    message = Message(
        conversation_id=conversation.id,
        direction="OUTBOUND",
        message_type="text",
        content_json=content,
        client_message_id=new_id(),
        delivery_status="QUEUED",
        ai_run_id=ai_run_id,
    )
    db.add(message)
    db.flush()
    account = db.get(ChannelAccount, conversation.channel_account_id)
    idempotency_key = f"{account.provider}:{account.external_ref}:{message.client_message_id}"
    task = OutboxMessage(
        message_id=message.id,
        idempotency_key=idempotency_key,
        actor_type=actor_type,
        conversation_version=conversation.version,
        status="PENDING",
        available_at=utcnow(),
    )
    db.add(task)
    record_audit(db, actor_id, "message.queued", "conversation", conversation.id, {
        "message_id": message.id,
        "actor_type": actor_type,
        "policy_version": decision.policy_version,
    })
    db.flush()
    return message, task


def cancel_task(task: OutboxMessage, message: Message, code: str, reason: str) -> None:
    task.status = "CANCELLED"
    task.last_error_code = code
    task.last_error_message = reason
    message.delivery_status = "CANCELLED"


def process_outbox(db: Session, limit: int = 20) -> dict[str, int]:
    settings = get_settings()
    tasks = db.scalars(
        select(OutboxMessage)
        .where(
            OutboxMessage.status.in_(["PENDING", "RETRY"]),
            OutboxMessage.available_at <= utcnow(),
        )
        .order_by(OutboxMessage.created_at)
        .limit(limit)
    ).all()
    summary = {"sent": 0, "retry": 0, "failed": 0, "cancelled": 0}
    for task in tasks:
        message = db.get(Message, task.message_id)
        conversation = db.get(Conversation, message.conversation_id)
        if task.conversation_version != conversation.version:
            cancel_task(task, message, "STALE_CONVERSATION", "会话状态已变化，旧任务失效")
            db.commit()
            summary["cancelled"] += 1
            continue
        decision = evaluate_send(db, SendPolicyInput(
            conversation_id=conversation.id,
            actor_type=task.actor_type,
            message_type=message.message_type,
            content=message.content_json,
            candidate_knowledge_refs=_message_knowledge_refs(db, message),
        ))
        if not decision.allowed:
            cancel_task(task, message, "SEND_POLICY_DENIED", "、".join(decision.reasons))
            db.commit()
            summary["cancelled"] += 1
            continue

        task.status = "SENDING"
        task.attempt_count += 1
        db.commit()
        account = db.get(ChannelAccount, conversation.channel_account_id)
        try:
            result = get_adapter(account.provider).send_message(
                account.external_ref,
                SendMessageCommand(
                    conversation_external_ref=conversation.external_ref,
                    message_type=message.message_type,
                    text=message.content_json.get("text", ""),
                ),
                task.idempotency_key,
            )
        except ProviderError as error:
            task.last_error_code = error.code
            task.last_error_message = error.message
            if error.temporary and task.attempt_count < settings.outbox_max_attempts:
                task.status = "RETRY"
                task.available_at = utcnow() + timedelta(seconds=min(2 ** task.attempt_count, 60))
                message.delivery_status = "RETRY"
                summary["retry"] += 1
            else:
                task.status = "DEAD_LETTER" if error.temporary else "FAILED"
                message.delivery_status = "FAILED"
                summary["failed"] += 1
            db.commit()
            continue

        task.status = "SENT"
        task.provider_message_id = result.provider_message_id
        task.last_error_code = None
        task.last_error_message = None
        message.delivery_status = "SENT"
        message.provider_message_id = result.provider_message_id
        conversation.last_outbound_at = utcnow()
        db.commit()
        summary["sent"] += 1
    return summary


def _message_knowledge_refs(db: Session, message: Message) -> list[str]:
    if not message.ai_run_id:
        return []
    from .models import AiRun

    run = db.get(AiRun, message.ai_run_id)
    return run.knowledge_refs if run else []
