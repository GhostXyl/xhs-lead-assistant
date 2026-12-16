from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class ICPRule(UUIDPrimaryKey, Base):
    __tablename__ = "icp_rules"
    __table_args__ = (UniqueConstraint("org_id", "name", "version", name="uq_icp_org_name_version"),)

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int] = mapped_column(default=1)
    definition: Mapped[dict] = mapped_column(JSONVariant)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Lead(UUIDPrimaryKey, Base):
    __tablename__ = "leads"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"), index=True)
    primary_contact_id: Mapped[UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    origin: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="candidate", index=True)
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    qualified_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    qualified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disqualification_reason: Mapped[str | None] = mapped_column(String(1000))
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class LeadStateHistory(UUIDPrimaryKey, Base):
    __tablename__ = "lead_state_history"

    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reason: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ScoreResult(UUIDPrimaryKey, Base):
    __tablename__ = "score_results"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[UUID] = mapped_column(ForeignKey("icp_rules.id", ondelete="RESTRICT"))
    total_score: Mapped[int] = mapped_column()
    breakdown: Mapped[list] = mapped_column(JSONVariant)
    missing_fields: Mapped[list] = mapped_column(JSONVariant)
    evidence_ids: Mapped[list] = mapped_column(JSONVariant)
    ai_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("ai_runs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
