from sqlalchemy import select

from app.models import AuditLog
from tests.conftest import csrf_headers, login


def test_audit_is_readable_by_auditor_and_has_no_mutation_api(client, admin_user, sales_user, auditor_user, source, db):
    login(client)
    client.post(f"/api/v1/sources/{source.id}/disable", headers=csrf_headers(client))
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "source.disable"))

    client.cookies.clear()
    login(client, "sales@example.invalid")
    denied = client.get("/api/v1/audit-logs")
    assert denied.status_code == 403

    fresh_client = client
    fresh_client.cookies.clear()
    login(fresh_client, "auditor@example.invalid")
    response = fresh_client.get("/api/v1/audit-logs")
    assert response.status_code == 200
    assert any(item["id"] == str(audit.id) for item in response.json()["items"])
    assert fresh_client.delete(f"/api/v1/audit-logs/{audit.id}", headers=csrf_headers(fresh_client)).status_code in {
        404,
        405,
    }


def test_login_audit_does_not_store_full_email(client, admin_user, db):
    login(client)

    audit = db.scalar(select(AuditLog).where(AuditLog.action == "auth.login"))

    assert admin_user.email not in str(audit.metadata_safe)
    assert audit.request_id
