from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PublicRightsRequest(BaseModel):
    public_id: UUID
    email: str = Field(min_length=3, max_length=320)
    request_type: Literal["access", "correction", "deletion", "withdrawal", "restriction"]
    correction: dict | None = None


class RightsUpdate(BaseModel):
    version: int = Field(ge=1)
    status: Literal["verifying", "processing", "completed", "rejected"]
    resolution: str = Field(min_length=1, max_length=4000)
    verification_evidence: str | None = Field(default=None, max_length=2000)
