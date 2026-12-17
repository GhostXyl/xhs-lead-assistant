"""Organization-scoped audit and safe public routing."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_org_boundaries"
down_revision = "0006_rights_requests"


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    op.add_column("organizations", sa.Column("public_id", uuid, nullable=True))
    op.execute("UPDATE organizations SET public_id = gen_random_uuid() WHERE public_id IS NULL")
    op.alter_column("organizations", "public_id", nullable=False)
    op.create_unique_constraint("uq_organizations_public_id", "organizations", ["public_id"])
    op.add_column("audit_logs", sa.Column("org_id", uuid, sa.ForeignKey("organizations.id", ondelete="CASCADE")))
    op.create_index("ix_audit_logs_org_id", "audit_logs", ["org_id"])
    op.create_index(
        "uq_published_form_slug",
        "forms",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )


def downgrade() -> None:
    op.drop_index("uq_published_form_slug", table_name="forms")
    op.drop_index("ix_audit_logs_org_id", table_name="audit_logs")
    op.drop_column("audit_logs", "org_id")
    op.drop_constraint("uq_organizations_public_id", "organizations", type_="unique")
    op.drop_column("organizations", "public_id")
