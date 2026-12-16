from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class Company(UUIDPrimaryKey, Base):
    __tablename__ = "companies"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    legal_name: Mapped[str] = mapped_column(String(500))
    normalized_name: Mapped[str] = mapped_column(String(500), index=True)
    country_code: Mapped[str] = mapped_column(String(2), default="CN")
    region: Mapped[str | None] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), default="active")
    merged_into: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CompanyIdentifier(UUIDPrimaryKey, Base):
    __tablename__ = "company_identifiers"
    __table_args__ = (
        Index(
            "uq_company_identifier",
            "scheme",
            "value_normalized",
            unique=True,
            postgresql_where=text("verification_status <> 'invalid'"),
        ),
    )

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    scheme: Mapped[str] = mapped_column(String(30))
    value_normalized: Mapped[str] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(String(30), default="source_observed")
    raw_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("raw_records.id", ondelete="SET NULL"))


class CompanyAlias(UUIDPrimaryKey, Base):
    __tablename__ = "company_aliases"

    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(500))
    normalized_alias: Mapped[str] = mapped_column(String(500))
    raw_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("raw_records.id", ondelete="SET NULL"))


class CompanyFact(UUIDPrimaryKey, Base):
    __tablename__ = "company_facts"

    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    field_name: Mapped[str] = mapped_column(String(100))
    value_json: Mapped[object] = mapped_column(JSONVariant)
    fact_kind: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_id: Mapped[UUID | None] = mapped_column(ForeignKey("evidence_items.id", ondelete="SET NULL"))
    supersedes_id: Mapped[UUID | None] = mapped_column(ForeignKey("company_facts.id", ondelete="SET NULL"))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class DuplicateCandidate(UUIDPrimaryKey, Base):
    __tablename__ = "duplicate_candidates"
    __table_args__ = (UniqueConstraint("company_id", "candidate_company_id", name="uq_duplicate_pair"),)

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    candidate_company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    reason: Mapped[str] = mapped_column(String(100), default="name_similarity")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    resolved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
