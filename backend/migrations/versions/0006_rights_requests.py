"""Minimal privacy rights request workbench."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_rights_requests"
down_revision = "0005_ai_outreach"


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table(
        "rights_requests",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("org_id", uuid, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subject_key", sa.String(64), nullable=False),
        sa.Column("contact_ciphertext", sa.Text(), nullable=False),
        sa.Column("request_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_rights_requests_org_id", "rights_requests", ["org_id"])
    op.create_index("ix_rights_requests_subject_key", "rights_requests", ["subject_key"])


def downgrade() -> None:
    op.drop_table("rights_requests")
