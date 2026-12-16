from datetime import timedelta

import pytest

from app.errors import DomainError
from app.knowledge import is_effective
from app.models import Conversation, KnowledgeItem
from app.scoring import score_lead
from app.security import mask_sensitive
from app.state_machine import transition
from app.time import utcnow


def test_valid_and_invalid_state_transitions():
    conversation = Conversation(status="NEW", version=0)
    transition(conversation, "AI_ACTIVE")
    assert conversation.version == 1
    transition(conversation, "HUMAN_ACTIVE")
    transition(conversation, "AI_ACTIVE")
    with pytest.raises(DomainError):
        transition(conversation, "CRM_SYNCED")
    transition(conversation, "CLOSED_OPT_OUT")
    with pytest.raises(DomainError):
        transition(conversation, "AI_ACTIVE")


def test_scoring_is_explainable_and_weak_interaction_stays_low():
    result = score_lead("我在上海，想预约下周的课程", True, 2)
    assert result.score == 85
    assert result.extracted_fields["city"] == "上海"
    assert {item["rule"] for item in result.reasons} == {
        "action_intent", "provided_city", "source_match", "continued_conversation"
    }
    weak = score_lead("赞", False, 1)
    assert weak.score == 0


def test_knowledge_expiry_and_unpublished_state():
    now = utcnow()
    item = KnowledgeItem(status="PUBLISHED", effective_at=now - timedelta(days=1), expires_at=now + timedelta(days=1))
    assert is_effective(item)
    item.expires_at = now - timedelta(seconds=1)
    assert not is_effective(item)
    item.expires_at = None
    item.status = "DRAFT"
    assert not is_effective(item)


def test_sensitive_fields_are_masked_recursively():
    data = {"phone": "13800138000", "nested": [{"mobile": "13912345678"}], "city": "上海"}
    masked = mask_sensitive(data)
    assert masked["phone"] == "138****8000"
    assert masked["nested"][0]["mobile"] == "139****5678"
    assert masked["city"] == "上海"
