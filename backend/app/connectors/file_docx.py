from pathlib import Path

from docx import Document

from ..errors import DomainError
from .base import ParsedFile, build_row


def parse_docx(path: Path, max_rows: int, max_cell_length: int) -> ParsedFile:
    document = Document(path)
    result = ParsedFile(headers=[], rows=[])
    row_count = 0
    for table_number, table in enumerate(document.tables, start=1):
        if not table.rows:
            continue
        headers = [cell.text.strip() for cell in table.rows[0].cells]
        if not result.headers:
            result.headers = headers
        for row_number, raw_row in enumerate(table.rows[1:], start=2):
            values = {header: raw_row.cells[index].text for index, header in enumerate(headers)}
            if not any(value.strip() for value in values.values()):
                result.warnings.append({"code": "EMPTY_ROW", "location": {"table": table_number, "row": row_number}})
                continue
            row_count += 1
            if row_count > max_rows:
                raise DomainError(422, "IMPORT_ROW_LIMIT", "导入行数超过限制")
            location = {"table": table_number, "row": row_number}
            row, error = build_row(values, location, max_cell_length)
            if error:
                result.errors.append(error)
            elif row:
                result.rows.append(row)
    if not result.headers:
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "DOCX 未包含可解析表格")
    return result
