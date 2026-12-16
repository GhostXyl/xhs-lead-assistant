from datetime import timedelta

import pytest

from app.config import get_settings
from app.errors import DomainError
from app.models import DataSource, utc_now
from app.services.sources.service import enable_source
from tests.conftest import csrf_headers, login


def source_payload(mode="file"):
    return {
        "name": "Downloaded synthetic list",
        "publisher": "Synthetic publisher",
        "mode": mode,
        "source_type": "official_list",
        "homepage_url": "https://source.example.invalid",
        "terms_url": "https://source.example.invalid/terms" if mode == "online" else None,
        "acquisition_method": "manual_download",
        "allowed_use": "review_only",
        "commercial_use": "unknown",
        "automation_allowed": False,
        "personal_data": "possible",
        "retention_days": 30,
    }


def test_admin_registers_disabled_source(client, admin_user):
    login(client)

    response = client.post("/api/v1/sources", json=source_payload(), headers=csrf_headers(client))

    assert response.status_code == 201, response.text
    assert response.json()["enabled"] is False
    assert response.json()["commercial_use"] == "unknown"


def test_online_source_without_terms_cannot_be_enabled(client, admin_user, db):
    login(client)
    payload = source_payload("online")
    payload["terms_url"] = None
    source = client.post("/api/v1/sources", json=payload, headers=csrf_headers(client)).json()

    response = client.post(f"/api/v1/sources/{source['id']}/enable", headers=csrf_headers(client))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SOURCE_REVIEW_REQUIRED"


def test_online_automation_requires_source_permission(db, admin_user, organization, monkeypatch):
    monkeypatch.setattr(get_settings(), "online_connectors_enabled", True)
    source = DataSource(
        **source_payload("online"),
        org_id=organization.id,
        reviewed_at=utc_now(),
        reviewed_by=admin_user.id,
        review_due_at=utc_now() + timedelta(days=30),
        enabled=False,
    )
    db.add(source)
    db.commit()

    with pytest.raises(DomainError) as error:
        enable_source(db, source, admin_user)

    assert error.value.code == "SOURCE_REVIEW_REQUIRED"
