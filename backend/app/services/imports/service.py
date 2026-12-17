import hashlib
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ...config import get_settings
from ...connectors.base import parse_file, validate_archive, validate_office_container
from ...db import SessionLocal
from ...errors import DomainError
from ...models import DataSource, EvidenceItem, ImportBatch, RawRecord, User, utc_now
from ..audit.service import append_audit
from ..companies.service import resolve_company

ALLOWED_TARGETS = {
    "source_record_id",
    "legal_name",
    "country_code",
    "region",
    "qualification",
    "website",
    "contact_name",
    "contact_email",
    "identifier_scheme",
    "identifier_value",
    "ignore",
}
MEDIA_TYPES = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def batch_file_path(batch: ImportBatch) -> Path:
    root = get_settings().import_storage_path.resolve()
    path = (root / batch.storage_path).resolve()
    if not path.is_relative_to(root):
        raise DomainError(422, "EVIDENCE_UNAVAILABLE", "导入文件路径无效")
    return path


def create_import_batch(db: Session, source_id: UUID, filename: str, content: bytes, actor_id: UUID) -> ImportBatch:
    source = db.get(DataSource, source_id)
    actor = db.get(User, actor_id)
    if not source or not actor or source.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "数据源不存在")
    if not source.enabled:
        raise DomainError(409, "SOURCE_DISABLED", "数据源已禁用")
    extension = Path(filename).suffix.lower()
    if extension not in MEDIA_TYPES:
        raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "仅支持 CSV、XLSX 和 DOCX 文件")
    if not content or len(content) > get_settings().import_max_file_mb * 1024 * 1024:
        raise DomainError(413, "PAYLOAD_TOO_LARGE", "文件为空或超过大小限制")

    root = get_settings().import_storage_path.resolve()
    root.mkdir(parents=True, exist_ok=True)
    storage_name = f"{uuid4().hex}{extension}"
    path = root / storage_name
    path.write_bytes(content)
    try:
        if extension in {".xlsx", ".docx"}:
            validate_archive(
                path,
                max_uncompressed_bytes=get_settings().import_max_uncompressed_mb * 1024 * 1024,
            )
            validate_office_container(path, extension)
        else:
            try:
                content.decode("utf-8-sig")
            except UnicodeDecodeError as error:
                raise DomainError(422, "UNSUPPORTED_FILE_TYPE", "CSV 必须使用 UTF-8 编码") from error
    except Exception:
        path.unlink(missing_ok=True)
        raise

    batch = ImportBatch(
        org_id=source.org_id,
        source_id=source.id,
        created_by=actor.id,
        original_filename=Path(filename).name[:255],
        storage_path=storage_name,
        media_type=MEDIA_TYPES[extension],
        file_sha256=hashlib.sha256(content).hexdigest(),
        mapping={},
        counts={},
        errors=[],
    )
    db.add(batch)
    db.flush()
    append_audit(db, actor.id, "import.upload", "import_batch", batch.id, after={"status": "uploaded"})
    return batch


def preview_import(batch: ImportBatch) -> dict:
    path = batch_file_path(batch)
    parsed = parse_file(path, path.suffix, max_rows=get_settings().import_max_rows)
    rows = []
    for row in parsed.rows[:5]:
        values = {}
        for key, value in row.values.items():
            mapped_target = batch.mapping.get(key, "")
            lowered = key.lower()
            is_email = (
                mapped_target == "contact_email"
                or any(label in lowered for label in ("email", "mail"))
                or "邮箱" in key
            )
            is_phone = (
                mapped_target == "contact_phone"
                or any(label in lowered for label in ("phone", "mobile"))
                or any(label in key for label in ("电话", "手机号"))
            )
            if is_email and value:
                local, separator, domain = str(value).partition("@")
                values[key] = f"{local[:1]}***@{domain}" if separator else "***"
            elif is_phone and value:
                values[key] = "***"
            else:
                values[key] = value
        rows.append({"values": values, "location": row.location})
    return {"headers": parsed.headers, "rows": rows, "warnings": parsed.warnings[:20], "errors": parsed.errors[:20]}


def update_mapping(db: Session, batch: ImportBatch, mapping: dict, version: int) -> ImportBatch:
    if batch.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "导入批次版本已变化")
    if batch.status not in {"uploaded", "mapped"}:
        raise DomainError(409, "INVALID_STATE_TRANSITION", "当前批次不能修改映射")
    if not mapping or any(target not in ALLOWED_TARGETS for target in mapping.values()):
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "字段映射包含不支持的目标")
    if "legal_name" not in mapping.values():
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "字段映射必须包含企业名称")
    headers = set(preview_import(batch)["headers"])
    if any(source not in headers for source in mapping):
        raise DomainError(422, "IMPORT_MAPPING_INVALID", "字段映射包含不存在的源列")
    batch.mapping = mapping
    batch.status = "mapped"
    batch.version += 1
    append_audit(db, batch.created_by, "import.map", "import_batch", batch.id, after={"version": batch.version})
    return batch


def map_payload(payload: dict, mapping: dict) -> dict:
    mapped = {}
    for source_column, target in mapping.items():
        value = payload.get(source_column)
        if target not in mapped or mapped[target] in (None, ""):
            mapped[target] = value
    return mapped


def execute_import(batch_id: UUID | str, session_factory: sessionmaker = SessionLocal) -> dict:
    session = session_factory()
    try:
        batch = session.get(ImportBatch, UUID(str(batch_id)))
        if not batch:
            raise DomainError(404, "NOT_FOUND", "导入批次不存在")
        if batch.status == "completed":
            return batch.counts
        source = session.get(DataSource, batch.source_id)
        if not source or not source.enabled:
            raise DomainError(409, "SOURCE_DISABLED", "数据源已禁用")
        path = batch_file_path(batch)
        if hashlib.sha256(path.read_bytes()).hexdigest() != batch.file_sha256:
            raise DomainError(422, "EVIDENCE_UNAVAILABLE", "导入文件哈希不匹配")
        batch.status = "running"
        session.flush()
        parsed = parse_file(path, path.suffix, max_rows=get_settings().import_max_rows)
        seen = set(session.scalars(select(RawRecord.payload_sha256).where(RawRecord.batch_id == batch.id)).all())
        counts = {
            "total": len(parsed.rows) + len(parsed.errors),
            "created": 0,
            "duplicate": 0,
            "invalid": 0,
            "pending_merge": 0,
            "missing_identifier": 0,
            "companies_created": 0,
            "companies_linked": 0,
            "candidate_duplicates": 0,
        }
        errors = list(parsed.errors)
        for item in parsed.rows:
            payload = json.loads(json.dumps(item.values, default=str))
            canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
            payload_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if payload_hash in seen:
                counts["duplicate"] += 1
                continue
            seen.add(payload_hash)
            raw = RawRecord(
                batch_id=batch.id,
                source_record_key=item.source_record_key,
                payload=payload,
                payload_sha256=payload_hash,
                location=item.location,
            )
            session.add(raw)
            session.flush()
            evidence = EvidenceItem(
                org_id=batch.org_id,
                source_id=batch.source_id,
                raw_record_id=raw.id,
                uri=None,
                storage_path=batch.storage_path,
                sha256=batch.file_sha256,
                media_type=batch.media_type,
                excerpt=canonical[:1000],
                metadata_safe={"location": item.location, "original_filename": batch.original_filename},
            )
            session.add(evidence)
            session.flush()
            counts["created"] += 1
            mapped = map_payload(payload, batch.mapping)
            if not mapped.get("legal_name"):
                counts["invalid"] += 1
                errors.append({"code": "LEGAL_NAME_MISSING", "location": item.location})
            else:
                resolution = resolve_company(session, mapped, source, raw, evidence, batch.created_by)
                counts["companies_created"] += int(resolution.created)
                counts["companies_linked"] += int(not resolution.created)
                counts["candidate_duplicates"] += resolution.candidates
                if mapped.get("contact_email"):
                    from ..inbound.service import create_imported_contact

                    create_imported_contact(
                        session,
                        resolution.company,
                        mapped.get("contact_name"),
                        mapped["contact_email"],
                        source,
                        batch.created_by,
                        raw_record=raw,
                    )
            if not mapped.get("identifier_value"):
                counts["missing_identifier"] += 1
        batch.counts = counts
        batch.errors = errors[:500]
        batch.status = "completed"
        batch.finished_at = utc_now()
        batch.version += 1
        append_audit(
            session,
            batch.created_by,
            "import.complete",
            "import_batch",
            batch.id,
            after={"status": "completed", "counts": counts},
        )
        session.commit()
        return counts
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
