from app.models import DataSource, Organization, User
from app.security import hash_password
from tests.conftest import DEMO_PASSWORD, csrf_headers, login
from tests.integration.test_inbound import FIELDS, NOTICE, create_form


def other_org_source(db):
    organization = Organization(name="Other synthetic org")
    db.add(organization)
    db.flush()
    source = DataSource(
        org_id=organization.id,
        name="Other org enabled source",
        publisher="Synthetic",
        mode="demo",
        source_type="synthetic",
        commercial_use="allowed",
        personal_data="none",
        enabled=True,
        automation_allowed=False,
    )
    db.add(source)
    db.commit()
    return source


def test_published_form_revision_rejects_other_org_source(client, db, admin_user, source):
    form = create_form(client, source)
    other_source = other_org_source(db)
    login(client)

    response = client.patch(
        f"/api/v1/forms/{form['id']}",
        json={"revision": form["revision"], "source_id": str(other_source.id)},
        headers=csrf_headers(client),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_audit_logs_are_filtered_by_current_organization(client, db, admin_user, source):
    login(client)
    client.post(f"/api/v1/sources/{source.id}/disable", headers=csrf_headers(client))
    other = other_org_source(db)
    other_admin = User(
        org_id=other.org_id,
        email="other-admin@example.invalid",
        password_hash=hash_password(DEMO_PASSWORD),
        role="admin",
    )
    db.add(other_admin)
    db.commit()
    client.cookies.clear()
    login(client, "other-admin@example.invalid")

    response = client.get("/api/v1/audit-logs")

    assert response.status_code == 200
    assert str(source.id) not in response.text


def test_published_form_slug_cannot_be_claimed_by_another_org(client, db, admin_user, source):
    form = create_form(client, source)
    other = other_org_source(db)
    other_admin = User(
        org_id=other.org_id,
        email="other-admin@example.invalid",
        password_hash=hash_password(DEMO_PASSWORD),
        role="admin",
    )
    db.add(other_admin)
    db.commit()
    login(client, "other-admin@example.invalid")
    created = client.post(
        "/api/v1/forms",
        json={
            "name": "冲突表单",
            "slug": form["slug"],
            "fields": FIELDS,
            "notice_version": "notice-v1",
            "notice_text": NOTICE,
            "source_id": str(other.id),
            "settings": {"success_message": "已收到您的咨询"},
        },
        headers=csrf_headers(client),
    )
    assert created.status_code == 201

    response = client.post(f"/api/v1/forms/{created.json()['id']}/publish", headers=csrf_headers(client))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SLUG_UNAVAILABLE"


def test_published_form_revision_supersedes_parent_instead_of_blocking(client, admin_user, source, db):
    from app.api.public import published_form

    form = create_form(client, source)
    login(client)
    revised = client.patch(
        f"/api/v1/forms/{form['id']}",
        json={"revision": form["revision"], "notice_text": NOTICE + " 新版本补充说明。"},
        headers=csrf_headers(client),
    )
    assert revised.status_code == 200
    published = client.post(f"/api/v1/forms/{revised.json()['id']}/publish", headers=csrf_headers(client))
    assert published.status_code == 200, published.text
    assert published.json()["version"] == 2
    current = published_form(db, form["slug"])
    assert str(current.id) == published.json()["id"]
