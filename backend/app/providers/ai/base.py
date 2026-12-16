from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

from ...errors import DomainError

T = TypeVar("T", bound=BaseModel)


class AIRequest(BaseModel, Generic[T]):
    purpose: str
    template_version: str
    payload: BaseModel
    response_model: type[T]
    evidence_ids: list[str]


class AIResult(BaseModel, Generic[T]):
    output: T
    provider: str
    model: str
    generator_label: str
    warnings: list[str]


class AIProvider(Protocol):
    def generate(self, request: AIRequest[T]) -> AIResult[T]: ...


def validate_evidence_ids(allowed: list[str], returned: list[str]) -> None:
    if not set(returned).issubset(set(allowed)):
        raise DomainError(422, "AI_EVIDENCE_INVALID", "AI 输出包含未知证据 ID")
