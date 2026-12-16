from pydantic import BaseModel, Field


class MappingRequest(BaseModel):
    version: int = Field(ge=1)
    mapping: dict[str, str]
