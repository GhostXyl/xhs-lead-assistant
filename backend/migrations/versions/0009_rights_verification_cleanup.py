"""Verification evidence, raw-record rights links, and cleanup markers."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_rights_verification_cleanup"
down_revision = "0008_rights_execution"


def upgrade() -> None:
    op.add_column("rights_requests", sa.Column("verification_evidence", sa.Text()))
    op.execute(
        """
        UPDATE rights_requests
        SET status = 'verifying', verified_by = NULL, verified_at = NULL
        WHERE status = 'processing'
          AND (verification_evidence IS NULL OR btrim(verification_evidence) = '')
        """
    )
    op.add_column("processing_records", sa.Column("cleaned_at", sa.DateTime(timezone=True)))
    op.add_column(
        "contact_points",
        sa.Column("raw_record_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_records.id", ondelete="SET NULL")),
    )


def downgrade() -> None:
    op.drop_column("contact_points", "raw_record_id")
    op.drop_column("processing_records", "cleaned_at")
    op.drop_column("rights_requests", "verification_evidence")
