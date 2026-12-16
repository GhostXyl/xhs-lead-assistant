from pathlib import Path

from openpyxl import load_workbook

from ..errors import DomainError
from .base import ParsedFile, build_row


def parse_xlsx(path: Path, max_rows: int, max_cell_length: int) -> ParsedFile:
    workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    result = ParsedFile(headers=[], rows=[])
    row_count = 0
    try:
        for sheet in workbook.worksheets:
            headers = None
            for row_number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
                if not any(value not in (None, "") for value in cells):
                    if headers is not None:
                        result.warnings.append(
                            {"code": "EMPTY_ROW", "location": {"sheet": sheet.title, "row": row_number}}
                        )
                    continue
                if headers is None:
                    headers = [
                        str(value).strip() if value is not None else f"column_{index}"
                        for index, value in enumerate(cells, 1)
                    ]
                    if not result.headers:
                        result.headers = headers
                    continue
                row_count += 1
                if row_count > max_rows:
                    raise DomainError(422, "IMPORT_ROW_LIMIT", "导入行数超过限制")
                location = {"sheet": sheet.title, "row": row_number}
                values = {header: cells[index] if index < len(cells) else None for index, header in enumerate(headers)}
                row, error = build_row(values, location, max_cell_length)
                if error:
                    result.errors.append(error)
                elif row:
                    result.rows.append(row)
    finally:
        workbook.close()
    if not result.headers:
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "XLSX 缺少表头")
    return result
