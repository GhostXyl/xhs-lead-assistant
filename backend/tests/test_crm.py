from app.config import get_settings

from .conftest import make_event, post_event


def test_mock_crm_sync_is_idempotent_and_disabled_by_default(client):
    event = make_event(
        "crm-form-1",
        event_type="lead.form.submitted",
        message=None,
        lead_fields={"phone": "13800138000", "city": "深圳"},
    )
    created = post_event(client, event).json()
    assert client.post("/api/v1/crm/process").json()["synced"] == 0

    settings = get_settings()
    settings.crm_sync_enabled = True
    try:
        assert client.post("/api/v1/crm/process").json()["synced"] == 1
        assert client.post("/api/v1/crm/process").json()["synced"] == 0
        leads = client.get("/api/v1/leads").json()["items"]
        lead = next(item for item in leads if item["id"] == created["lead_id"])
        assert lead["crm_external_id"] == f"mock-crm-{lead['id']}"
        detail = client.get(f"/api/v1/conversations/{created['conversation_id']}").json()
        assert detail["status"] == "CRM_SYNCED"
    finally:
        settings.crm_sync_enabled = False
