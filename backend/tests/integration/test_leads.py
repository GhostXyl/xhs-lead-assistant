import json
from pathlib import Path
from uuid import UUID

from app.models import Company, ScoreResult
from app.workers.jobs import execute_job
from tests.conftest import TestingSessionLocal, csrf_headers, login

DEFINITION = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "icp_demo.json").read_text(encoding="utf-8")
)


def test_lead_confirmation_scoring_and_disqualification(client, admin_user, sales_user, organization, db):
    company = Company(org_id=organization.id, legal_name="评分企业", normalized_name="评分企业", country_code="CN")
    db.add(company)
    db.commit()
    login(client)

    lead_response = client.post(
        f"/api/v1/companies/{company.id}/leads",
        json={"origin": "prospecting"},
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-lead-001"},
    )
    assert lead_response.status_code == 201, lead_response.text
    lead = lead_response.json()
    assert lead["status"] == "candidate"

    rule_response = client.post(
        "/api/v1/icp-rules",
        json={"name": "Demo ICP", "definition": DEFINITION},
        headers=csrf_headers(client),
    )
    rule = rule_response.json()
    published = client.post(f"/api/v1/icp-rules/{rule['id']}/publish", headers=csrf_headers(client))
    assert published.status_code == 200

    scored = client.post(
        f"/api/v1/leads/{lead['id']}/score",
        json={"rule_id": rule["id"], "version": lead["version"]},
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-score-001"},
    )
    assert scored.status_code == 202, scored.text
    execute_job(scored.json()["job_id"], session_factory=TestingSessionLocal)
    result = db.query(ScoreResult).filter_by(lead_id=UUID(lead["id"])).first()
    assert result is not None
    assert result.missing_fields

    client.cookies.clear()
    login(client, "sales@example.invalid")
    confirmed = client.post(
        f"/api/v1/leads/{lead['id']}/confirm",
        json={"version": lead["version"], "reason": "人工核验符合目标市场"},
        headers=csrf_headers(client),
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "qualified"

    disqualified = client.post(
        f"/api/v1/leads/{lead['id']}/disqualify",
        json={"version": confirmed.json()["version"], "reason": "演示驳回"},
        headers=csrf_headers(client),
    )
    assert disqualified.status_code == 200
    assert disqualified.json()["status"] == "disqualified"

    invalid = client.post(
        f"/api/v1/leads/{lead['id']}/confirm",
        json={"version": disqualified.json()["version"], "reason": "非法重复确认"},
        headers=csrf_headers(client),
    )
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
