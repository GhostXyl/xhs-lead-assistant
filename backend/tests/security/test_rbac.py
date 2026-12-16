from sqlalchemy import select

from app.models import AuditLog
from tests.conftest import DEMO_PASSWORD, csrf_headers, login


def test_sales_cannot_disable_source(client, sales_user, source, db):
    login(client, "sales@example.invalid")

    response = client.post(f"/api/v1/sources/{source.id}/disable", headers=csrf_headers(client))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    db.refresh(source)
    assert source.enabled is True


def test_admin_disable_source_is_audited(client, admin_user, source, db):
    login(client)

    response = client.post(f"/api/v1/sources/{source.id}/disable", headers=csrf_headers(client))

    assert response.status_code == 200
    db.refresh(source)
    assert source.enabled is False
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "source.disable"))
    assert audit.actor_id == admin_user.id
    assert audit.object_id == str(source.id)
    assert audit.before_hash != audit.after_hash


def test_only_admin_can_create_local_user(client, auditor_user, db):
    login(client, "auditor@example.invalid")
    payload = {"email": "new@example.invalid", "password": DEMO_PASSWORD, "role": "sales"}

    denied = client.post("/api/v1/auth/users", json=payload, headers=csrf_headers(client))
    assert denied.status_code == 403


def test_unauthenticated_request_cannot_disable_source(client, source):
    response = client.post(f"/api/v1/sources/{source.id}/disable")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_malformed_source_uuid_returns_404(client, admin_user):
    login(client)

    response = client.post("/api/v1/sources/not-a-uuid/disable", headers=csrf_headers(client))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
