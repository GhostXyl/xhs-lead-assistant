from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EventContact(BaseModel):
    external_ref: str = Field(min_length=1, max_length=256)
    display_name: str | None = None


class EventConversation(BaseModel):
    external_ref: str = Field(min_length=1, max_length=256)


class EventMessage(BaseModel):
    external_ref: str = Field(min_length=1, max_length=256)
    type: str = "text"
    text: str | None = Field(default=None, max_length=10000)
    client_message_id: str | None = None


class EventAttribution(BaseModel):
    content_ref: str | None = None
    product_id: str | None = None


class NormalizedEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=256)
    provider: str = "mock"
    platform: Literal["xiaohongshu"] = "xiaohongshu"
    account_ref: str = "mock-account"
    event_type: Literal["dm.message.created", "comment.created", "lead.form.submitted"]
    occurred_at: datetime
    contact: EventContact
    conversation: EventConversation
    message: EventMessage | None = None
    attribution: EventAttribution = Field(default_factory=EventAttribution)
    lead_fields: dict[str, str] = Field(default_factory=dict)


class SendMessageCommand(BaseModel):
    conversation_external_ref: str
    message_type: str = "text"
    text: str


class SendResult(BaseModel):
    provider_message_id: str
    status: str = "SENT"


class ProviderError(Exception):
    def __init__(self, code: str, message: str, temporary: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.temporary = temporary
