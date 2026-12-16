from app.services.companies.service import candidate_prefilter_threshold


def test_cjk_prefilter_is_broad_without_changing_final_threshold():
    assert candidate_prefilter_threshold("云川智造示例", 0.80) == 0.20
    assert candidate_prefilter_threshold("Example Manufacturing", 0.80) == 0.80
