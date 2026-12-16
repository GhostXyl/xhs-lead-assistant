from datetime import timedelta

from sqlalchemy import select

from app.channels.registry import mock_adapter
from app.channels.schemas import ProviderError, SendMessageCommand
from app.models import OutboxMessage
from app.time import utcnow

from .conftest import make_event, post_event
from .test_conversation_flow import create_dm


def queue_human_message(client, event_id):
    conversation_id = create_dm(client, event_id)
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    takeover = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": detail["version"], "reason": "测试重试"},
    )
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": takeover.json()["version"], "text": "可靠发送测试"},
    )
    return response.json()["outbox_id"]


def test_temporary_error_retries_then_succeeds(client, db, monkeypatch):
    task_id = queue_human_message(client, "retry-1")

    def temporary_failure(*args):
        raise ProviderError("TEMPORARY_TIMEOUT", "模拟超时", temporary=True)

    monkeypatch.setattr(mock_adapter, "send_message", temporary_failure)
    assert client.post("/api/v1/outbox/process").json()["retry"] == 1
    task = db.get(OutboxMessage, task_id)
    assert task.status == "RETRY"
    assert task.attempt_count == 1
    task.available_at = utcnow() - timedelta(seconds=1)
    db.commit()
    monkeypatch.undo()
    assert client.post("/api/v1/outbox/process").json()["sent"] == 1
    db.expire_all()
    assert db.get(OutboxMessage, task_id).status == "SENT"


def test_mock_provider_honors_idempotency_key():
    command = SendMessageCommand(conversation_external_ref="test-conversation", text="只发送一次")
    before = len(mock_adapter.sent_messages)
    first = mock_adapter.send_message("mock-account", command, "test-idempotency-key")
    second = mock_adapter.send_message("mock-account", command, "test-idempotency-key")
    assert second.provider_message_id == first.provider_message_id
    assert len(mock_adapter.sent_messages) == before + 1


def test_permanent_error_does_not_retry(client, db, monkeypatch):
    task_id = queue_human_message(client, "permanent-1")

    def permanent_failure(*args):
        raise ProviderError("PERMISSION_REVOKED", "模拟权限撤销", temporary=False)

    monkeypatch.setattr(mock_adapter, "send_message", permanent_failure)
    assert client.post("/api/v1/outbox/process").json()["failed"] == 1
    assert db.get(OutboxMessage, task_id).status == "FAILED"
    assert db.get(OutboxMessage, task_id).attempt_count == 1
