from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .errors import DomainError
from .models import Conversation, Lead
from .state_machine import transition


class MockCRMConnector:
    def upsert_lead(self, lead: Lead) -> str:
        return f"mock-crm-{lead.id}"


def get_crm_connector() -> MockCRMConnector:
    if get_settings().crm_provider == "mock":
        return MockCRMConnector()
    raise DomainError("真实 CRM Connector 需按已授权接口文档实现", 400, "unsupported_crm")


def sync_captured_leads(db: Session, actor_id: str = "crm-worker") -> dict[str, int]:
    if not get_settings().crm_sync_enabled:
        return {"synced": 0, "skipped": 0}
    leads = db.scalars(select(Lead).where(
        Lead.status == "LEAD_CAPTURED",
        Lead.crm_external_id.is_(None),
    )).all()
    connector = get_crm_connector()
    synced = 0
    for lead in leads:
        external_id = connector.upsert_lead(lead)
        lead.crm_external_id = external_id
        lead.status = "CRM_SYNCED"
        lead.version += 1
        if lead.conversation_id:
            conversation = db.get(Conversation, lead.conversation_id)
            if conversation and conversation.status == "LEAD_CAPTURED":
                transition(conversation, "CRM_SYNCED")
        record_audit(db, actor_id, "crm.sync", "lead", lead.id, {"crm_external_id": external_id})
        synced += 1
    db.commit()
    return {"synced": synced, "skipped": 0}
