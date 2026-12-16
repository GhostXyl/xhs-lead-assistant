import csv
from pathlib import Path

from ..errors import DomainError
from .base import ParsedFile, build_row


def parse_csv(path: Path, max_rows: int, max_cell_length: int) -> ParsedFile:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "CSV 必须使用 UTF-8 或 UTF-8-BOM 编码") from error
    reader = csv.DictReader(text.splitlines())
    headers = [str(header).strip() for header in (reader.fieldnames or []) if header]
    if not headers:
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "CSV 缺少表头")
    result = ParsedFile(headers=headers, rows=[])
    for row_number, raw in enumerate(reader, start=2):
        if row_number - 1 > max_rows:
            raise DomainError(422, "IMPORT_ROW_LIMIT", "导入行数超过限制")
        values = {header: raw.get(header) for header in headers}
        if not any(value not in (None, "") for value in values.values()):
            result.warnings.append({"code": "EMPTY_ROW", "location": {"row": row_number}})
            continue
        row, error = build_row(values, {"row": row_number}, max_cell_length)
        if error:
            result.errors.append(error)
        elif row:
            result.rows.append(row)
    return result
