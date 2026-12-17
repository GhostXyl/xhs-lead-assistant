from app.models import Organization, User
from app.security import hash_password
from tests.conftest import DEMO_PASSWORD, login


def test_cross_organization_uuid_access_returns_404(client, db, admin_user, organization):
    from app.models import Company

    company = Company(
        org_id=organization.id, legal_name="组织边界企业", normalized_name="组织边界企业", country_code="CN"
    )
    other_org = Organization(name="Other synthetic org")
    db.add_all([company, other_org])
    db.flush()
    other = User(
        org_id=other_org.id,
        email="other-admin@example.invalid",
        password_hash=hash_password(DEMO_PASSWORD),
        role="admin",
    )
    db.add(other)
    db.commit()
    login(client, "other-admin@example.invalid")

    response = client.get(f"/api/v1/companies/{company.id}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert "组织边界企业" not in response.text
