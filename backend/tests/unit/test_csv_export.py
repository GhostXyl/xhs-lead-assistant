from app.services.exports import csv_cell


def test_csv_formula_prefixes_are_escaped():
    for value in ("=1+1", "+cmd", "-2+3", "@SUM(A1)", "\t=1", "\r=1"):
        assert csv_cell(value).startswith("'")
    assert csv_cell("正常文本") == "正常文本"
    assert csv_cell(None) == ""
