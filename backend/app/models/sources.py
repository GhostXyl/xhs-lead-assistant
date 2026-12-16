from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKey, utc_now


class DataSource(UUIDPrimaryKey, Base):
    __tablename__ = "data_sources"

    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    publisher: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str] = mapped_column(String(20))
    source_type: Mapped[str] = mapped_column(String(50))
    homepage_url: Mapped[str | None] = mapped_column(String(1000))
    terms_url: Mapped[str | None] = mapped_column(String(1000))
    acquisition_method: Mapped[str] = mapped_column(String(50), default="manual")
    allowed_use: Mapped[str] = mapped_column(String(100), default="review_only")
    commercial_use: Mapped[str] = mapped_column(String(20), default="unknown")
    automation_allowed: Mapped[bool] = mapped_column(default=False)
    personal_data: Mapped[str] = mapped_column(String(20), default="possible")
    retention_days: Mapped[int | None] = mapped_column()
    attribution_text: Mapped[str | None] = mapped_column(String(1000))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    review_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enabled: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
