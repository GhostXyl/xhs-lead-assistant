import pytest

from app.errors import DomainError
from app.providers.ai.base import AIRequest, validate_evidence_ids
from app.providers.ai.mock import MockAIProvider
from app.schemas.ai import EmailDraft, EmailDraftInput


def request():
    return AIRequest(
        purpose="email_draft",
        template_version="followup_v1",
        payload=EmailDraftInput(
            company_name="云川智造示例有限公司", purpose="requested_followup", evidence_snippets=[]
        ),
        response_model=EmailDraft,
        evidence_ids=["evidence-1"],
    )


def test_mock_is_deterministic_and_transparently_labelled():
    provider = MockAIProvider()

    first = provider.generate(request())
    second = provider.generate(request())

    assert first.output == second.output
    assert first.generator_label == "测试生成器"
    assert first.provider == "mock"
    assert first.output.evidence_ids == ["evidence-1"]


def test_unknown_ai_evidence_is_rejected():
    with pytest.raises(DomainError) as error:
        validate_evidence_ids(["allowed"], ["allowed", "invented"])

    assert error.value.code == "AI_EVIDENCE_INVALID"
