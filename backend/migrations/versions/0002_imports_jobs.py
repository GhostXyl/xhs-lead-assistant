"""Import evidence and reliable background job tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_imports_jobs"
down_revision = "0001_auth_audit"
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def id_column():
    return sa.Column("id", UUID, primary_key=True)


def created_column(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "import_batches",
        id_column(),
        sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_id", UUID, sa.ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("media_type", sa.String(100), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("mapping", JSONB, nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("counts", JSONB, nullable=False),
        sa.Column("errors", JSONB, nullable=False),
        sa.Column("idempotency_key", sa.String(200), unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        created_column(),
        created_column("updated_at"),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_import_batches_org_id", "import_batches", ["org_id"])
    op.create_index("ix_import_batches_source_id", "import_batches", ["source_id"])
    op.create_index("ix_import_batches_file_sha256", "import_batches", ["file_sha256"])
    op.create_index("ix_import_batches_status", "import_batches", ["status"])
    op.create_table(
        "raw_records",
        id_column(),
        sa.Column("batch_id", UUID, sa.ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_record_key", sa.String(200), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        created_column("acquired_at"),
        sa.Column("location", JSONB, nullable=False),
        sa.UniqueConstraint("batch_id", "payload_sha256", name="uq_raw_batch_payload"),
    )
    op.create_index("ix_raw_records_batch_id", "raw_records", ["batch_id"])
    op.create_table(
        "evidence_items",
        id_column(),
        sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_id", UUID, sa.ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("raw_record_id", UUID, sa.ForeignKey("raw_records.id", ondelete="SET NULL")),
        sa.Column("uri", sa.String(1000)),
        sa.Column("storage_path", sa.String(500)),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("media_type", sa.String(100), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        created_column("fetched_at"),
        sa.Column("excerpt", sa.Text()),
        sa.Column("metadata_safe", JSONB, nullable=False),
    )
    op.create_index("ix_evidence_items_org_id", "evidence_items", ["org_id"])
    op.create_index("ix_evidence_items_source_id", "evidence_items", ["source_id"])
    op.create_table(
        "background_jobs",
        id_column(),
        sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("rq_job_id", sa.String(100), unique=True),
        sa.Column("job_type", sa.String(50), nullable=False),
        sa.Column("queue_name", sa.String(50), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False, unique=True),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("error_safe", sa.String(500)),
        sa.Column("result", JSONB, nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        created_column(),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_background_jobs_org_id", "background_jobs", ["org_id"])
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])
    op.create_table(
        "outbox_events",
        id_column(),
        sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", sa.String(64), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        created_column("available_at"),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        created_column(),
    )
    op.create_index("ix_outbox_events_org_id", "outbox_events", ["org_id"])
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])


def downgrade() -> None:
    op.drop_table("outbox_events")
    op.drop_table("background_jobs")
    op.drop_table("evidence_items")
    op.drop_table("raw_records")
    op.drop_table("import_batches")
