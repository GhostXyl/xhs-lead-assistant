"""Link every imported raw record to its resolved contact point."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010_contact_point_raw_links"
down_revision = "0009_rights_verification_cleanup"


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table(
        "contact_point_raw_records",
        sa.Column("id", uuid, primary_key=True),
        sa.Column(
            "contact_point_id",
            uuid,
            sa.ForeignKey("contact_points.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "raw_record_id",
            uuid,
            sa.ForeignKey("raw_records.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("contact_point_id", "raw_record_id", name="uq_contact_point_raw_record"),
    )
    op.create_index(
        "ix_contact_point_raw_records_contact_point_id",
        "contact_point_raw_records",
        ["contact_point_id"],
    )
    op.create_index(
        "ix_contact_point_raw_records_raw_record_id",
        "contact_point_raw_records",
        ["raw_record_id"],
    )
    op.execute(
        """
        INSERT INTO contact_point_raw_records (id, contact_point_id, raw_record_id, created_at)
        SELECT gen_random_uuid(), id, raw_record_id, now()
        FROM contact_points
        WHERE raw_record_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_table("contact_point_raw_records")
