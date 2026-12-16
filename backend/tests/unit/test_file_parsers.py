from pathlib import Path

import pytest

from app.connectors.base import parse_file

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


@pytest.mark.parametrize(
    ("filename", "extension", "minimum_rows"),
    [
        ("demo_companies.csv", ".csv", 4),
        ("demo_companies.xlsx", ".xlsx", 2),
        ("demo_announcement.docx", ".docx", 2),
    ],
)
def test_file_parsers_preserve_source_locations(filename, extension, minimum_rows):
    result = parse_file(FIXTURES / filename, extension)

    assert len(result.rows) >= minimum_rows
    assert result.headers
    assert result.rows[0].source_record_key
    assert result.rows[0].location["row"] >= 2
    if extension == ".xlsx":
        assert result.rows[0].location["sheet"] == "合成企业"
    if extension == ".docx":
        assert result.rows[0].location["table"] == 1
