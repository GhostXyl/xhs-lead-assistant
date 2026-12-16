from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class VersionedAction(BaseModel):
    version: int = Field(ge=0)
    reason: str = Field(default="人工处理", max_length=500)


class HumanMessageCreate(BaseModel):
    version: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=5000)


class LeadPatch(BaseModel):
    version: int = Field(ge=0)
    status: str | None = None
    owner_agent_id: str | None = None
    next_action: str | None = Field(default=None, max_length=256)
    next_action_at: datetime | None = None
    extracted_fields: dict[str, Any] | None = None


class ReviewDecision(BaseModel):
    decision: Literal["APPROVE", "REJECT", "IGNORE"]
    reason: str = Field(min_length=1, max_length=500)


class KnowledgeCreate(BaseModel):
    note_ref: str = Field(min_length=1, max_length=256)
    title: str = Field(min_length=1, max_length=200)
    product_id: str = Field(min_length=1, max_length=64)
    target_audience: str = ""
    facts: list[str] = Field(default_factory=list)
    faq: list[dict[str, Any]] = Field(default_factory=list)
    forbidden_claims: list[str] = Field(default_factory=list)
    lead_goal: str = "human_follow_up"
    expires_at: datetime | None = None


class OptOutRequest(BaseModel):
    reason: str = Field(default="人工标记拒绝联系", max_length=500)
