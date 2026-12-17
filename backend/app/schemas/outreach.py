from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DraftCreate(BaseModel):
    lead_id: UUID
    contact_point_id: UUID
    purpose: Literal["requested_followup", "marketing_updates", "service_message"]
    template_version: str = Field(default="followup_v1", max_length=100)
    provider: Literal["mock", "ollama"] | None = None


class VersionRequest(BaseModel):
    version: int = Field(ge=1)


class ApprovalRequest(VersionRequest):
    content_sha256: str = Field(min_length=64, max_length=64)
    note: str | None = Field(default=None, max_length=1000)


class TaskEdit(VersionRequest):
    subject: str | None = Field(default=None, min_length=1, max_length=120)
    body_text: str | None = Field(default=None, min_length=1, max_length=4000)
    contact_point_id: UUID | None = None
    purpose: Literal["requested_followup", "marketing_updates", "service_message"] | None = None


class RejectRequest(VersionRequest):
    reason: str = Field(min_length=1, max_length=1000)


class SuppressionCreate(BaseModel):
    channel: Literal["email", "phone"] = "email"
    value: str = Field(min_length=3, max_length=320)
    reason: str = Field(min_length=1, max_length=100)


class UnsubscribeRequest(BaseModel):
    token: str = Field(min_length=20, max_length=500)


class RecoverRequest(VersionRequest):
    provider_outcome: Literal["not_delivered"]
    reason: str = Field(min_length=1, max_length=1000)
