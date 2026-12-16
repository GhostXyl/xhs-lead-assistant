from pydantic import BaseModel


class MailResult(BaseModel):
    provider_message_id: str
