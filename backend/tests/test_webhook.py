from app.models import Message, RawEvent
from sqlalchemy import func, select

from .conftest import make_event, post_event


def test_health_and_seed(client):
    assert client.get("/health").status_code == 200
    knowledge = client.get("/api/v1/knowledge-items").json()
    assert knowledge["total"] == 20


def test_duplicate_webhook_creates_one_message(client, db):
    event = make_event()
    first_response = post_event(client, event)
    assert first_response.status_code == 200
    for _ in range(2):
        response = post_event(client, event)
        assert response.status_code == 200
        assert response.json()["duplicate"] is True
    assert db.scalar(select(func.count(RawEvent.id))) == 1
    assert db.scalar(select(func.count(Message.id)).where(Message.direction == "INBOUND")) == 1
    detail = client.get(f"/api/v1/conversations/{first_response.json()['conversation_id']}").json()
    assert len(detail["messages"]) == 1
    assert len(detail["ai_runs"]) == 1
    assert detail["ai_runs"][0]["output"]["reply_text"]
    assert detail["status"] == "AI_ACTIVE"


def test_invalid_signature_and_replay_rejected(client):
    event = make_event("bad-signature")
    assert post_event(client, event, signed=False).status_code == 401
    assert post_event(client, event, timestamp=1).status_code == 401


def test_unsupported_message_is_auditable_without_ai(client, db):
    event = make_event("image-1")
    event["message"] = {"external_ref": "image-msg", "type": "image", "text": None}
    response = post_event(client, event)
    assert response.status_code == 200
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    assert detail["messages"][0]["delivery_status"] == "UNSUPPORTED"
    assert detail["ai_runs"] == []


def test_comment_only_never_grants_dm_permission(client):
    event = make_event("comment-1", "想了解课程", event_type="comment.created")
    response = post_event(client, event)
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    assert detail["contact_permission"] == "COMMENT_ONLY"
    assert detail["status"] == "REVIEW_REQUIRED"
    assert detail["lead"]["status"] == "REVIEW_REQUIRED"
    queue = client.get("/api/v1/review-queue").json()
    decision = client.post(
        f"/api/v1/review-queue/{queue['items'][0]['id']}/decision",
        json={"decision": "APPROVE", "reason": "只允许人工公开回复"},
    )
    assert decision.status_code == 200
    assert client.get(f"/api/v1/conversations/{detail['id']}").json()["contact_permission"] == "COMMENT_ONLY"


def test_lead_form_capture_and_phone_masking(client):
    event = make_event(
        "form-1",
        event_type="lead.form.submitted",
        message=None,
        lead_fields={"phone": "13800138000", "city": "上海"},
    )
    response = post_event(client, event)
    assert response.json()["lead_captured"] is True
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    assert detail["status"] == "LEAD_CAPTURED"
    assert detail["lead"]["status"] == "LEAD_CAPTURED"
    assert detail["lead"]["extracted_fields"]["phone"] == "138****8000"
