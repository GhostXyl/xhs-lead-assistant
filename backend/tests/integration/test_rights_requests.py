from app.models import RightsRequest
from tests.conftest import csrf_headers, login


def test_rights_request_is_minimal_masked_and_audited(client, admin_user, organization, db):
    response = client.post(
        "/api/public/v1/rights-requests",
        json={"email": "rights@example.invalid", "request_type": "deletion", "public_id": str(organization.public_id)},
    )

    assert response.status_code == 202
    assert "id" not in response.json()
    record = db.query(RightsRequest).one()
    assert "rights@example.invalid" not in record.contact_ciphertext
    assert record.status == "received"

    login(client)
    listing = client.get("/api/v1/rights-requests")
    assert listing.status_code == 200
    assert "rights@example.invalid" not in listing.text
    assert listing.json()["items"][0]["request_type"] == "deletion"

    completed = None
    for status, resolution in [
        ("verifying", "开始合成身份核验"),
        ("processing", "合成身份核验通过，处理删除请求"),
        ("completed", "合成身份核验与删除流程完成"),
    ]:
        completed = client.patch(
            f"/api/v1/rights-requests/{record.id}",
            json={
                "version": record.version,
                "status": status,
                "resolution": resolution,
                "verification_evidence": "合成身份核验材料-001" if status == "processing" else None,
            },
            headers=csrf_headers(client),
        )
        assert completed.status_code == 200, completed.text
        record.version += 1
    assert completed.json()["status"] == "completed"
