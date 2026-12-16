from app.services.imports.service import map_payload


def test_alternative_source_columns_prefer_nonempty_value():
    payload = {"legal_name": "云川智造示例有限公司", "region": "北京市"}
    mapping = {
        "legal_name": "legal_name",
        "企业名称": "legal_name",
        "region": "region",
        "所在区": "region",
    }

    assert map_payload(payload, mapping) == {"legal_name": "云川智造示例有限公司", "region": "北京市"}
