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
    op.execute(
        "UPDATE audit_logs SET org_id = users.org_id FROM users "
        "WHERE audit_logs.actor_id = users.id AND audit_logs.org_id IS NULL"
    )
    object_tables = {
        "form_submission": "form_submissions",
        "suppression_entry": "suppression_entries",
        "outreach_task": "outreach_tasks",
        "lead": "leads",
        "company": "companies",
        "import_batch": "import_batches",
        "data_source": "data_sources",
        "form": "forms",
        "rights_request": "rights_requests",
        "background_job": "background_jobs",
        "contact": "contacts",
        "contact_point": "contact_points",
        "evidence_item": "evidence_items",
    }
    for object_type, table_name in object_tables.items():
        op.execute(
            f"UPDATE audit_logs SET org_id = {table_name}.org_id FROM {table_name} "
            f"WHERE audit_logs.object_type = '{object_type}' AND audit_logs.object_id = {table_name}.id::text "
            "AND audit_logs.org_id IS NULL"
        )
    op.execute("CREATE TABLE quarantined_audit_logs AS SELECT * FROM audit_logs WHERE org_id IS NULL")
    op.execute("DELETE FROM audit_logs WHERE org_id IS NULL")
    op.create_index("ix_audit_logs_org_id", "audit_logs", ["org_id"])
    op.execute(
        "WITH ranked AS (SELECT id, row_number() OVER "
        "(PARTITION BY slug ORDER BY created_at DESC, id DESC) AS position "
        "FROM forms WHERE status = 'published') "
        "UPDATE forms SET status = 'superseded' FROM ranked WHERE forms.id = ranked.id AND ranked.position > 1"
    )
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
    op.execute("INSERT INTO audit_logs SELECT * FROM quarantined_audit_logs")
    op.execute("DROP TABLE quarantined_audit_logs")
    op.drop_column("audit_logs", "org_id")
    op.drop_constraint("uq_organizations_public_id", "organizations", type_="unique")
    op.drop_column("organizations", "public_id")
