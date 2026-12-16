"""AI runs, reviewed outreach, local delivery, and suppression."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_ai_outreach"
down_revision = "0004_inbound_contacts"
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def id_column():
    return sa.Column("id", UUID, primary_key=True)


def org_column():
    return sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)


def created_column(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "ai_runs",
        id_column(),
        org_column(),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("purpose", sa.String(60), nullable=False),
        sa.Column("schema_version", sa.String(30), nullable=False),
        sa.Column("prompt_template_version", sa.String(100), nullable=False),
        sa.Column("input_evidence_ids", JSONB, nullable=False),
        sa.Column("output", JSONB, nullable=False),
        sa.Column("validation_status", sa.String(30), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_safe", sa.String(500)),
        sa.Column("generator_label", sa.String(100), nullable=False),
        created_column(),
    )
    op.create_index("ix_ai_runs_org_id", "ai_runs", ["org_id"])
    op.create_table(
        "outreach_tasks",
        id_column(),
        org_column(),
        sa.Column("lead_id", UUID, sa.ForeignKey("leads.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("contact_point_id", UUID, sa.ForeignKey("contact_points.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ai_run_id", UUID, sa.ForeignKey("ai_runs.id", ondelete="SET NULL")),
        sa.Column("ai_provider", sa.String(30), nullable=False),
        sa.Column("purpose", sa.String(60), nullable=False),
        sa.Column("template_version", sa.String(100), nullable=False),
        sa.Column("subject", sa.String(120), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("content_sha256", sa.String(64)),
        sa.Column("approved_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("idempotency_key", sa.String(200), unique=True),
        sa.Column("draft_idempotency_key", sa.String(200), unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(100)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        created_column(),
        created_column("updated_at"),
        sa.CheckConstraint(
            "status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND content_sha256 IS NOT NULL)",
            name="ck_outreach_tasks_approved_fields",
        ),
        sa.CheckConstraint("status <> 'sent' OR sent_at IS NOT NULL", name="ck_outreach_tasks_sent_timestamp"),
    )
    op.create_index("ix_outreach_tasks_org_id", "outreach_tasks", ["org_id"])
    op.create_index("ix_outreach_tasks_lead_id", "outreach_tasks", ["lead_id"])
    op.create_index("ix_outreach_tasks_status", "outreach_tasks", ["status"])
    op.execute(
        "CREATE INDEX outreach_worker_scan ON outreach_tasks (status, scheduled_at) "
        "WHERE status IN ('approved', 'queued')"
    )
    op.create_table(
        "outreach_approvals",
        id_column(),
        sa.Column("task_id", UUID, sa.ForeignKey("outreach_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("content_sha256", sa.String(64)),
        sa.Column("note", sa.Text()),
        created_column(),
    )
    op.create_index("ix_outreach_approvals_task_id", "outreach_approvals", ["task_id"])
    op.create_table(
        "send_attempts",
        id_column(),
        sa.Column("task_id", UUID, sa.ForeignKey("outreach_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("provider_message_id", sa.String(300)),
        sa.Column("error_safe", sa.String(500)),
        created_column(),
        sa.UniqueConstraint("task_id", "attempt_no", name="uq_send_attempt_number"),
    )
    op.create_index("ix_send_attempts_task_id", "send_attempts", ["task_id"])
    op.create_table(
        "suppression_entries",
        id_column(),
        org_column(),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("value_hash", sa.String(64), nullable=False),
        sa.Column("value_ciphertext", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        created_column(),
    )
    op.create_index("ix_suppression_entries_org_id", "suppression_entries", ["org_id"])
    op.execute("CREATE INDEX suppression_lookup ON suppression_entries (channel, value_hash) WHERE active = true")
    op.create_table(
        "unsubscribe_tokens",
        id_column(),
        org_column(),
        sa.Column("task_id", UUID, sa.ForeignKey("outreach_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_point_id", UUID, sa.ForeignKey("contact_points.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("purpose", sa.String(30), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        created_column(),
    )
    op.create_index("ix_unsubscribe_tokens_org_id", "unsubscribe_tokens", ["org_id"])
    op.create_foreign_key(
        "fk_score_results_ai_run_id_ai_runs",
        "score_results",
        "ai_runs",
        ["ai_run_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_score_results_ai_run_id_ai_runs", "score_results", type_="foreignkey")
    op.drop_table("unsubscribe_tokens")
    op.drop_table("suppression_entries")
    op.drop_table("send_attempts")
    op.drop_table("outreach_approvals")
    op.drop_table("outreach_tasks")
    op.drop_table("ai_runs")
