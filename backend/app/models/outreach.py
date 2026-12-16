from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class AIRun(UUIDPrimaryKey, Base):
    __tablename__ = "ai_runs"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(String(60))
    schema_version: Mapped[str] = mapped_column(String(30))
    prompt_template_version: Mapped[str] = mapped_column(String(100))
    input_evidence_ids: Mapped[list] = mapped_column(JSONVariant)
    output: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    validation_status: Mapped[str] = mapped_column(String(30))
    latency_ms: Mapped[int] = mapped_column(default=0)
    error_safe: Mapped[str | None] = mapped_column(String(500))
    generator_label: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class OutreachTask(UUIDPrimaryKey, Base):
    __tablename__ = "outreach_tasks"
    __table_args__ = (
        CheckConstraint(
            "status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND content_sha256 IS NOT NULL)",
            name="approved_fields",
        ),
        CheckConstraint("status <> 'sent' OR sent_at IS NOT NULL", name="sent_timestamp"),
    )

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id", ondelete="RESTRICT"), index=True)
    contact_point_id: Mapped[UUID] = mapped_column(ForeignKey("contact_points.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    ai_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("ai_runs.id", ondelete="SET NULL"))
    ai_provider: Mapped[str] = mapped_column(String(30), default="mock")
    purpose: Mapped[str] = mapped_column(String(60))
    template_version: Mapped[str] = mapped_column(String(100))
    subject: Mapped[str] = mapped_column(String(120), default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="generating", index=True)
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    draft_idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    version: Mapped[int] = mapped_column(default=1)
    last_error: Mapped[str | None] = mapped_column(String(100))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class OutreachApproval(UUIDPrimaryKey, Base):
    __tablename__ = "outreach_approvals"

    task_id: Mapped[UUID] = mapped_column(ForeignKey("outreach_tasks.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(30))
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SendAttempt(UUIDPrimaryKey, Base):
    __tablename__ = "send_attempts"
    __table_args__ = (UniqueConstraint("task_id", "attempt_no", name="uq_send_attempt_number"),)

    task_id: Mapped[UUID] = mapped_column(ForeignKey("outreach_tasks.id", ondelete="CASCADE"), index=True)
    attempt_no: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(30))
    provider_message_id: Mapped[str | None] = mapped_column(String(300))
    error_safe: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SuppressionEntry(UUIDPrimaryKey, Base):
    __tablename__ = "suppression_entries"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    value_hash: Mapped[str] = mapped_column(String(64))
    value_ciphertext: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class UnsubscribeToken(UUIDPrimaryKey, Base):
    __tablename__ = "unsubscribe_tokens"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("outreach_tasks.id", ondelete="CASCADE"))
    contact_point_id: Mapped[UUID] = mapped_column(ForeignKey("contact_points.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(30), default="unsubscribe")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
