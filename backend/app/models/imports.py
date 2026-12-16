from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class ImportBatch(UUIDPrimaryKey, Base):
    __tablename__ = "import_batches"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500))
    media_type: Mapped[str] = mapped_column(String(100))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    mapping: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    counts: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    errors: Mapped[list] = mapped_column(JSONVariant, default=list)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RawRecord(UUIDPrimaryKey, Base):
    __tablename__ = "raw_records"
    __table_args__ = (UniqueConstraint("batch_id", "payload_sha256", name="uq_raw_batch_payload"),)

    batch_id: Mapped[UUID] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), index=True)
    source_record_key: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSONVariant)
    payload_sha256: Mapped[str] = mapped_column(String(64))
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    location: Mapped[dict] = mapped_column(JSONVariant, default=dict)


class EvidenceItem(UUIDPrimaryKey, Base):
    __tablename__ = "evidence_items"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"), index=True)
    raw_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("raw_records.id", ondelete="SET NULL"))
    uri: Mapped[str | None] = mapped_column(String(1000))
    storage_path: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(100))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    excerpt: Mapped[str | None] = mapped_column(Text)
    metadata_safe: Mapped[dict] = mapped_column(JSONVariant, default=dict)
