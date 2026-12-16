from sqlalchemy import select

from app.config import get_settings
from app.models import ChannelAccount, Message, OutboxMessage

from .conftest import make_event, post_event


def create_dm(client, event_id="flow-1", text="这个课程适合谁？"):
    response = post_event(client, make_event(event_id, text))
    assert response.status_code == 200
    return response.json()["conversation_id"]


def test_human_receive_takeover_reply_close(client):
    conversation_id = create_dm(client)
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    takeover = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": detail["version"], "reason": "人工接待"},
    )
    assert takeover.status_code == 200
    reply = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": takeover.json()["version"], "text": "您好，我来为您介绍课程。"},
    )
    assert reply.status_code == 200
    assert client.post("/api/v1/outbox/process").json()["sent"] == 1
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    outbound = next(message for message in detail["messages"] if message["direction"] == "OUTBOUND")
    assert outbound["delivery_status"] == "SENT"
    assert outbound["provider_message_id"].startswith("mock-msg-")
    closed = client.post(
        f"/api/v1/conversations/{conversation_id}/close",
        json={"version": detail["version"], "reason": "本次咨询已完成"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"
    assert client.get("/api/v1/audit-logs").json()["total"] >= 3


def test_human_reply_requires_takeover(client):
    conversation_id = create_dm(client)
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": detail["version"], "text": "不能绕过接管"},
    )
    assert response.status_code == 422
    assert "HUMAN_TAKEOVER_REQUIRED" in response.json()["detail"]["message"]


def test_takeover_invalidates_pending_ai_task(client):
    settings = get_settings()
    settings.ai_auto_send_enabled = True
    settings.ai_allowed_account_ids = "*"
    conversation_id = create_dm(client, "stale-ai")
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert len(detail["messages"]) == 2
    takeover = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": detail["version"], "reason": "立即接管"},
    )
    assert takeover.status_code == 200
    summary = client.post("/api/v1/outbox/process").json()
    assert summary["cancelled"] == 1
    assert summary["sent"] == 0
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert detail["messages"][1]["delivery_status"] == "CANCELLED"


def test_opt_out_cancels_pending_and_blocks_future_send(client):
    conversation_id = create_dm(client, "opt-out-first")
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    takeover = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": detail["version"], "reason": "测试退订"},
    )
    queued = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": takeover.json()["version"], "text": "待发送消息"},
    )
    assert queued.status_code == 200
    event = make_event("opt-out-second", "不要再发，别联系我")
    event["conversation"] = {"external_ref": "conversation-opt-out-first"}
    response = post_event(client, event)
    assert response.json()["cancelled"] == 1
    assert client.post("/api/v1/outbox/process").json()["sent"] == 0
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert detail["status"] == "CLOSED_OPT_OUT"
    assert detail["contact_permission"] == "OPT_OUT"
    assert all(message["delivery_status"] != "SENT" for message in detail["messages"] if message["direction"] == "OUTBOUND")


def test_optimistic_lock_and_rbac(client):
    conversation_id = create_dm(client, "version-rbac")
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": 999, "reason": "旧版本"},
    )
    assert response.status_code == 409
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/release",
        headers={"X-Demo-Role": "agent"},
        json={"version": detail["version"], "reason": "越权释放"},
    )
    assert response.status_code == 403


def test_ai_auto_reply_and_decision_trace(client):
    settings = get_settings()
    settings.ai_auto_send_enabled = True
    settings.ai_allowed_account_ids = "*"
    conversation_id = create_dm(client, "auto-ai", "上海用户，这个课程适合谁？")
    assert client.post("/api/v1/outbox/process").json()["sent"] == 1
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert detail["ai_runs"][0]["knowledge_refs"]
    assert any(decision["allowed"] for decision in detail["send_decisions"])
    assert detail["lead"]["score"] >= 35
    assert detail["lead"]["extracted_fields"]["city"] == "上海"


def test_no_knowledge_and_complaint_handoff(client):
    event = make_event("unknown-answer", "一个完全没有答案的问题")
    event["attribution"] = {"content_ref": None}
    # Seeded generic FAQ still exists; use a complaint to force deterministic handoff.
    event["message"]["text"] = "我要投诉并申请退款"
    response = post_event(client, event)
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    assert detail["status"] == "HUMAN_ACTIVE"
    assert detail["human_active"] is True
    assert detail["lead"]["status"] == "NEEDS_HUMAN"
    assert len(detail["messages"]) == 1
