from app.ai import _generate
from app.config import get_settings

from .test_conversation_flow import create_dm


def take_over(client, conversation_id):
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/takeover",
        json={"version": detail["version"], "reason": "发送边界测试"},
    )
    assert response.status_code == 200
    return response.json()


def test_contact_frequency_limit_is_configurable(client):
    settings = get_settings()
    settings.max_outbound_per_contact = 0
    conversation_id = create_dm(client, "frequency-limit")
    conversation = take_over(client, conversation_id)
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": conversation["version"], "text": "超过频控的消息"},
    )
    assert response.status_code == 422
    assert "CONTACT_FREQUENCY_LIMIT" in response.json()["detail"]["message"]


def test_forbidden_content_is_blocked_and_logged(client):
    conversation_id = create_dm(client, "forbidden-content")
    conversation = take_over(client, conversation_id)
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"version": conversation["version"], "text": "加微信私下转账，保证通过"},
    )
    assert response.status_code == 422
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    denied = [item for item in detail["send_decisions"] if not item["allowed"]]
    assert denied
    assert any(reason.startswith("FORBIDDEN_CONTENT") for reason in denied[-1]["reasons"])
    assert len(detail["messages"]) == 1


def test_global_ai_stop_cancels_already_queued_task(client):
    settings = get_settings()
    settings.ai_auto_send_enabled = True
    settings.ai_allowed_account_ids = "*"
    conversation_id = create_dm(client, "global-stop")
    settings.ai_auto_send_enabled = False
    summary = client.post("/api/v1/outbox/process").json()
    assert summary == {"sent": 0, "retry": 0, "failed": 0, "cancelled": 1}
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert detail["messages"][-1]["delivery_status"] == "CANCELLED"


def test_price_answer_comes_from_course_catalog_tool(client):
    settings = get_settings()
    settings.ai_auto_send_enabled = True
    settings.ai_allowed_account_ids = "*"
    conversation_id = create_dm(client, "price-tool", "这个课程多少钱？")
    assert client.post("/api/v1/outbox/process").json()["sent"] == 1
    detail = client.get(f"/api/v1/conversations/{conversation_id}").json()
    assert "课程资料工具查询" in detail["messages"][-1]["content"]["text"]
    assert "29,800 元/年" in detail["messages"][-1]["content"]["text"]
    assert detail["ai_runs"][0]["knowledge_refs"]


def test_no_knowledge_fails_safe_without_making_up_price():
    result = _generate("价格是多少？", [])
    assert result.handoff_required is True
    assert result.handoff_reason == "NO_RELIABLE_KNOWLEDGE"
    assert "29,800" not in result.reply_text


def test_knowledge_draft_publish_and_new_version(client):
    created = client.post("/api/v1/knowledge-items", json={
        "note_ref": "note_021",
        "title": "待审核演示知识",
        "product_id": "executive_course",
        "target_audience": "测试用户",
        "facts": ["仅用于测试发布流程"],
        "faq": [],
        "forbidden_claims": ["保证结果"],
        "lead_goal": "human_follow_up",
    })
    assert created.status_code == 201
    assert created.json()["status"] == "DRAFT"
    published = client.post(f"/api/v1/knowledge-items/{created.json()['id']}/publish")
    assert published.status_code == 200
    assert published.json()["status"] == "PUBLISHED"
    second = client.post("/api/v1/knowledge-items", json={
        "note_ref": "note_021",
        "title": "第二版演示知识",
        "product_id": "executive_course",
        "facts": ["第二版事实"],
        "faq": [],
    })
    assert second.json()["version"] == 2
    client.post(f"/api/v1/knowledge-items/{second.json()['id']}/publish")
    items = client.get("/api/v1/knowledge-items?status=ARCHIVED").json()["items"]
    assert any(item["id"] == created.json()["id"] for item in items)
