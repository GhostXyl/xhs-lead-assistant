from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class FormCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{2,99}$")
    fields: list[dict]
    notice_version: str = Field(min_length=1, max_length=100)
    notice_text: str = Field(min_length=80, max_length=10000)
    source_id: UUID
    settings: dict


class FormUpdate(BaseModel):
    revision: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    fields: list[dict] | None = None
    notice_version: str | None = Field(default=None, min_length=1, max_length=100)
    notice_text: str | None = Field(default=None, min_length=80, max_length=10000)
    source_id: UUID | None = None
    settings: dict | None = None


class PublicSubmissionRequest(BaseModel):
    values: dict
    notice_version: str = Field(max_length=100)
    consent: dict[str, bool]
    dedupe_key: str = Field(min_length=8, max_length=200)
    website: str = Field(default="", max_length=200)


class BindContactRequest(BaseModel):
    contact_id: UUID
    version: int = Field(ge=1)


class ContactReviewRequest(BaseModel):
    contact_point_id: UUID
    version: int = Field(ge=1)
    eligibility: str
    purpose: str = Field(min_length=1, max_length=60)
    basis_type: str = Field(min_length=1, max_length=60)
    evidence_id: UUID
    expires_at: datetime
