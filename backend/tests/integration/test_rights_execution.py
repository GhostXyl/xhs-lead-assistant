import pytest

from app.models import ProcessingRecord, SuppressionEntry
from tests.conftest import csrf_headers, login
from tests.integration import test_eligibility
from tests.integration.test_eligibility import processing_record


@pytest.fixture
def eligibility_context(db, admin_user, source, organization):
    return test_eligibility.eligibility_context.__wrapped__(db, admin_user, source, organization)


def test_withdrawal_completion_withdraws_records_and_suppresses(client, db, admin_user, eligibility_context):
    context = eligibility_context
    db.add(processing_record(context))
    db.commit()
    from app.models import Organization

    organization = db.get(Organization, admin_user.org_id)
    created = client.post(
        "/api/public/v1/rights-requests",
        json={
            "email": "public@example.invalid",
            "request_type": "withdrawal",
            "public_id": str(organization.public_id),
        },
    )
    assert created.status_code == 202, created.text
    login(client)
    listing = client.get("/api/v1/rights-requests")
    item = listing.json()["items"][0]
    for status in ("verifying", "processing", "completed"):
        response = client.patch(
            f"/api/v1/rights-requests/{item['id']}",
            json={"version": item["version"], "status": status, "resolution": f"合成{status}核验与执行"},
            headers=csrf_headers(client),
        )
        assert response.status_code == 200, response.text
        item = response.json()

    db.expire_all()
    assert context["point"].outreach_eligibility == "blocked_permanently"
    assert db.query(ProcessingRecord).one().withdrawn_at is not None
    assert db.query(SuppressionEntry).filter_by(active=True).count() == 1
    assert item["verified_by"] == str(admin_user.id)
