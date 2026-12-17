"""Verified rights execution evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_rights_execution"
down_revision = "0007_org_boundaries"


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    op.add_column("rights_requests", sa.Column("verified_by", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("rights_requests", sa.Column("verified_at", sa.DateTime(timezone=True)))
    op.add_column("rights_requests", sa.Column("payload", postgresql.JSONB, server_default="{}", nullable=False))
    op.add_column("rights_requests", sa.Column("report_path", sa.String(500)))


def downgrade() -> None:
    op.drop_column("rights_requests", "report_path")
    op.drop_column("rights_requests", "payload")
    op.drop_column("rights_requests", "verified_at")
    op.drop_column("rights_requests", "verified_by")
