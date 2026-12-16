from pydantic import BaseModel, Field


class EmailDraftInput(BaseModel):
    company_name: str = Field(max_length=500)
    purpose: str = Field(max_length=60)
    evidence_snippets: list[dict] = Field(default_factory=list)


class EmailDraft(BaseModel):
    subject: str = Field(min_length=1, max_length=120)
    body_text: str = Field(min_length=1, max_length=4000)
    evidence_ids: list[str]
    warnings: list[str] = Field(default_factory=list)
