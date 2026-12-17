from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class Contact(UUIDPrimaryKey, Base):
    __tablename__ = "contacts"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role_title: Mapped[str | None] = mapped_column(String(200))
    source_kind: Mapped[str] = mapped_column(String(50))
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class ContactPoint(UUIDPrimaryKey, Base):
    __tablename__ = "contact_points"
    __table_args__ = (UniqueConstraint("org_id", "kind", "value_hash", name="uq_contact_point"),)

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    contact_id: Mapped[UUID] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    value_ciphertext: Mapped[str] = mapped_column(Text)
    value_hash: Mapped[str] = mapped_column(String(64))
    raw_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("raw_records.id", ondelete="SET NULL"))
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")
    outreach_eligibility: Mapped[str] = mapped_column(String(60), default="blocked_pending_review")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class ContactPointRawRecord(UUIDPrimaryKey, Base):
    __tablename__ = "contact_point_raw_records"
    __table_args__ = (UniqueConstraint("contact_point_id", "raw_record_id", name="uq_contact_point_raw_record"),)

    contact_point_id: Mapped[UUID] = mapped_column(ForeignKey("contact_points.id", ondelete="CASCADE"), index=True)
    raw_record_id: Mapped[UUID] = mapped_column(ForeignKey("raw_records.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ProcessingRecord(UUIDPrimaryKey, Base):
    __tablename__ = "processing_records"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    subject_type: Mapped[str] = mapped_column(String(50))
    subject_id: Mapped[UUID] = mapped_column()
    purpose: Mapped[str] = mapped_column(String(60))
    basis_type: Mapped[str] = mapped_column(String(60))
    notice_version: Mapped[str] = mapped_column(String(100))
    notice_text_hash: Mapped[str] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleaned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_id: Mapped[UUID | None] = mapped_column(ForeignKey("evidence_items.id", ondelete="SET NULL"))


class FormDefinition(UUIDPrimaryKey, Base):
    __tablename__ = "forms"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", "version", name="uq_form_org_slug_version"),
        Index(
            "uq_published_form_slug",
            "slug",
            unique=True,
            postgresql_where=text("status = 'published'"),
            sqlite_where=text("status = 'published'"),
        ),
    )

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"))
    slug: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int] = mapped_column(default=1)
    revision: Mapped[int] = mapped_column(default=1)
    fields: Mapped[list] = mapped_column(JSONVariant)
    notice_version: Mapped[str] = mapped_column(String(100))
    notice_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    settings: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("forms.id", ondelete="SET NULL"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class FormSubmission(UUIDPrimaryKey, Base):
    __tablename__ = "form_submissions"
    __table_args__ = (UniqueConstraint("form_id", "dedupe_key", name="uq_form_submission_dedupe"),)

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    form_id: Mapped[UUID] = mapped_column(ForeignKey("forms.id", ondelete="RESTRICT"), index=True)
    payload: Mapped[dict] = mapped_column(JSONVariant)
    payload_hash: Mapped[str] = mapped_column(String(64))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    processing_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("processing_records.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), default="received")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Interaction(UUIDPrimaryKey, Base):
    __tablename__ = "interactions"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    lead_id: Mapped[UUID | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    company_id: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    contact_id: Mapped[UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(50))
    direction: Mapped[str] = mapped_column(String(20))
    content_text: Mapped[str | None] = mapped_column(Text)
    metadata_safe: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PublicRateLimit(UUIDPrimaryKey, Base):
    __tablename__ = "public_rate_limits"

    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    count: Mapped[int] = mapped_column(default=0)
