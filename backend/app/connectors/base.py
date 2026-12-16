import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ..errors import DomainError


@dataclass
class ParsedRow:
    values: dict
    location: dict
    source_record_key: str


@dataclass
class ParsedFile:
    headers: list[str]
    rows: list[ParsedRow]
    warnings: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)


def validate_archive(
    path: Path,
    max_uncompressed_bytes: int,
    max_compression_ratio: float = 1000,
    max_files: int = 2000,
) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > max_files:
                raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包文件数量超过限制")
            total_size = sum(member.file_size for member in members)
            if total_size > max_uncompressed_bytes:
                raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包解压后超过大小限制")
            for member in members:
                normalized = member.filename.replace("\\", "/")
                parts = PurePosixPath(normalized).parts
                if (
                    normalized.startswith("/")
                    or re.match(r"^[A-Za-z]:", normalized)
                    or ".." in parts
                    or normalized.lower().endswith(".zip")
                ):
                    raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包路径或嵌套结构不安全")
                if member.file_size > max_uncompressed_bytes:
                    raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包单文件超过大小限制")
                if member.file_size and (
                    member.compress_size == 0 or member.file_size / member.compress_size > max_compression_ratio
                ):
                    raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包压缩比异常")
    except zipfile.BadZipFile as error:
        raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "文件签名与扩展名不一致") from error


def validate_office_container(path: Path, extension: str) -> None:
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        required = "[Content_Types].xml"
        document_part = "xl/workbook.xml" if extension == ".xlsx" else "word/document.xml"
        if required not in names or document_part not in names:
            raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "Office 文件结构不完整")
        if any(name.lower().endswith("vbaproject.bin") for name in names):
            raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "不支持包含宏的 Office 文件")


def build_row(values: dict, location: dict, max_cell_length: int) -> tuple[ParsedRow | None, dict | None]:
    for value in values.values():
        if value is not None and len(str(value)) > max_cell_length:
            return None, {"code": "CELL_TOO_LARGE", "location": location}
    source_key = values.get("source_record_id") or values.get("序号") or f"row-{location['row']}"
    return ParsedRow(values, location, str(source_key)), None


def parse_file(path: Path, extension: str, max_rows: int = 50000, max_cell_length: int = 10000) -> ParsedFile:
    extension = extension.lower()
    if extension not in {".csv", ".xlsx", ".docx"}:
        raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "仅支持 CSV、XLSX 和 DOCX 文件")
    if extension in {".xlsx", ".docx"}:
        from ..config import get_settings

        validate_archive(
            path,
            max_uncompressed_bytes=get_settings().import_max_uncompressed_mb * 1024 * 1024,
        )
        validate_office_container(path, extension)
    if extension == ".csv":
        from .file_csv import parse_csv

        return parse_csv(path, max_rows, max_cell_length)
    if extension == ".xlsx":
        from .file_xlsx import parse_xlsx

        return parse_xlsx(path, max_rows, max_cell_length)
    from .file_docx import parse_docx

    return parse_docx(path, max_rows, max_cell_length)
