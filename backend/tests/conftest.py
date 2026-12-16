import json
import os
from datetime import UTC, datetime

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AI_AUTO_SEND_ENABLED"] = "false"
os.environ["MOCK_WEBHOOK_SECRET"] = "local-mock-secret"

import pytest
from fastapi.testclient import TestClient

from app.channels.mock import sign_mock_payload
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.main import app
from app.seed import seed_local_data


@pytest.fixture
def client():
    settings = get_settings()
    settings.ai_auto_send_enabled = False
    settings.ai_allowed_account_ids = ""
    settings.max_outbound_per_contact = 5
    settings.max_outbound_per_account = 100
    settings.crm_sync_enabled = False
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_local_data(db)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def make_event(event_id="evt-001", text="这个课程适合谁？", **overrides):
    event = {
        "event_id": event_id,
        "provider": "mock",
        "platform": "xiaohongshu",
        "account_ref": "mock-account",
        "event_type": "dm.message.created",
        "occurred_at": datetime.now(UTC).isoformat(),
        "contact": {"external_ref": "test-user-001", "display_name": "测试用户"},
        "conversation": {"external_ref": f"conversation-{event_id}"},
        "message": {"external_ref": f"provider-{event_id}", "type": "text", "text": text},
        "attribution": {"content_ref": "note_001"},
    }
    event.update(overrides)
    return event


def post_event(client, event, signed=True, timestamp=None):
    body = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode()
    headers = sign_mock_payload(body, timestamp=timestamp) if signed else {}
    return client.post("/webhooks/mock", content=body, headers={**headers, "Content-Type": "application/json"})
