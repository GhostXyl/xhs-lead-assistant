from app.services.companies.service import normalize_company_name, normalize_identifier


def test_company_normalization_preserves_meaningful_words():
    assert normalize_company_name(" 云川智造　示例有限公司 ") == "云川智造示例"
    assert normalize_company_name("北京云川工业有限公司") != normalize_company_name("上海云川工业有限公司")


def test_identifier_normalization_retains_scheme():
    assert normalize_identifier(" cn_uscc ", " ab 123 ") == ("CN_USCC", "AB123")
    assert normalize_identifier("LEI", "AB 123") == ("LEI", "AB123")
