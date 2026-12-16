from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CompanyCreate(BaseModel):
    source_id: UUID
    legal_name: str = Field(min_length=1, max_length=500)
    country_code: str = Field(default="CN", min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=1000)
    qualification: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=200)


class LeadCreate(BaseModel):
    origin: str = "prospecting"


class LeadAction(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=1000)


class ScoreRequest(BaseModel):
    rule_id: UUID
    version: int = Field(ge=1)


class RuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    definition: dict


class FactConfirm(BaseModel):
    version: int = Field(ge=1)
    value_json: Any = None


class MergeRequest(BaseModel):
    target_company_id: UUID
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=1000)
    field_selection: dict[str, str] = Field(default_factory=dict)
