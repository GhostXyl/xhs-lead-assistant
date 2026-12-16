from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now

JSONVariant = JSON().with_variant(JSONB, "postgresql")


class BackgroundJob(UUIDPrimaryKey, Base):
    __tablename__ = "background_jobs"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    rq_job_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    job_type: Mapped[str] = mapped_column(String(50))
    queue_name: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    progress: Mapped[int] = mapped_column(default=0)
    error_safe: Mapped[str | None] = mapped_column(String(500))
    result: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    payload: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OutboxEvent(UUIDPrimaryKey, Base):
    __tablename__ = "outbox_events"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    aggregate_id: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONVariant)
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
