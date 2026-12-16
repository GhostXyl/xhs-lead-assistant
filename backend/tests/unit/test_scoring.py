import json
from pathlib import Path

from app.models import Company, ICPRule
from app.services.prospecting.service import calculate_score

DEFINITION = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "icp_demo.json").read_text(encoding="utf-8")
)


def test_missing_fields_are_explained_without_negative_scores():
    company = Company(legal_name="青岳工业示例有限公司", normalized_name="青岳工业示例", country_code="CN", region=None)
    rule = ICPRule(name="Demo", version=1, definition=DEFINITION)

    result = calculate_score(company, [], "prospecting", rule, [])

    assert result["total_score"] == 0
    assert "target_region" in result["missing_fields"]
    assert "verified_qualification" in result["missing_fields"]
    assert all(item["score"] >= 0 for item in result["breakdown"])
    assert result["rule_version"] == 1
