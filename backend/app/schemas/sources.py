from typing import Literal

from pydantic import BaseModel, Field


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    publisher: str = Field(min_length=1, max_length=200)
    mode: Literal["demo", "file", "online", "manual"]
    source_type: str = Field(min_length=1, max_length=50)
    homepage_url: str | None = Field(default=None, max_length=1000)
    terms_url: str | None = Field(default=None, max_length=1000)
    acquisition_method: str = Field(default="manual", max_length=50)
    allowed_use: str = Field(default="review_only", max_length=100)
    commercial_use: Literal["allowed", "restricted", "prohibited", "unknown"] = "unknown"
    automation_allowed: bool = False
    personal_data: Literal["none", "possible", "contains"] = "possible"
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    attribution_text: str | None = Field(default=None, max_length=1000)


class SourceUpdate(BaseModel):
    version: int = Field(ge=1)
    mark_reviewed: bool = False
    name: str | None = Field(default=None, min_length=1, max_length=200)
    publisher: str | None = Field(default=None, min_length=1, max_length=200)
    homepage_url: str | None = Field(default=None, max_length=1000)
    terms_url: str | None = Field(default=None, max_length=1000)
    acquisition_method: str | None = Field(default=None, max_length=50)
    allowed_use: str | None = Field(default=None, max_length=100)
    commercial_use: Literal["allowed", "restricted", "prohibited", "unknown"] | None = None
    automation_allowed: bool | None = None
    personal_data: Literal["none", "possible", "contains"] | None = None
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    attribution_text: str | None = Field(default=None, max_length=1000)
