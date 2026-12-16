"""Inbound forms, contacts, processing evidence, and public rate limits."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_inbound_contacts"
down_revision = "0003_companies_leads"
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def id_column():
    return sa.Column("id", UUID, primary_key=True)


def org_column():
    return sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)


def created_column(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def org_index(table):
    op.create_index(f"ix_{table}_org_id", table, ["org_id"])


def upgrade() -> None:
    op.create_table(
        "contacts",
        id_column(),
        org_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("role_title", sa.String(200)),
        sa.Column("source_kind", sa.String(50), nullable=False),
        sa.Column("verification_status", sa.String(30), nullable=False),
        sa.Column("review_status", sa.String(30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        created_column(),
        created_column("updated_at"),
    )
    org_index("contacts")
    op.create_index("ix_contacts_company_id", "contacts", ["company_id"])
    op.create_table(
        "contact_points",
        id_column(),
        org_column(),
        sa.Column("contact_id", UUID, sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("value_ciphertext", sa.Text(), nullable=False),
        sa.Column("value_hash", sa.String(64), nullable=False),
        sa.Column("verification_status", sa.String(30), nullable=False),
        sa.Column("outreach_eligibility", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        created_column(),
        created_column("updated_at"),
        sa.UniqueConstraint("org_id", "kind", "value_hash", name="uq_contact_point"),
    )
    org_index("contact_points")
    op.create_index("ix_contact_points_contact_id", "contact_points", ["contact_id"])
    op.create_table(
        "processing_records",
        id_column(),
        org_column(),
        sa.Column("subject_type", sa.String(50), nullable=False),
        sa.Column("subject_id", UUID, nullable=False),
        sa.Column("purpose", sa.String(60), nullable=False),
        sa.Column("basis_type", sa.String(60), nullable=False),
        sa.Column("notice_version", sa.String(100), nullable=False),
        sa.Column("notice_text_hash", sa.String(64), nullable=False),
        created_column("occurred_at"),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("evidence_id", UUID, sa.ForeignKey("evidence_items.id", ondelete="SET NULL")),
    )
    org_index("processing_records")
    op.create_table(
        "forms",
        id_column(),
        org_column(),
        sa.Column("source_id", UUID, sa.ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("fields", JSONB, nullable=False),
        sa.Column("notice_version", sa.String(100), nullable=False),
        sa.Column("notice_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("settings", JSONB, nullable=False),
        sa.Column("parent_id", UUID, sa.ForeignKey("forms.id", ondelete="SET NULL")),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        created_column(),
        sa.UniqueConstraint("org_id", "slug", "version", name="uq_form_org_slug_version"),
    )
    org_index("forms")
    op.create_index("ix_forms_slug", "forms", ["slug"])
    op.create_table(
        "form_submissions",
        id_column(),
        org_column(),
        sa.Column("form_id", UUID, sa.ForeignKey("forms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column("processing_record_id", UUID, sa.ForeignKey("processing_records.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(30), nullable=False),
        created_column(),
        sa.UniqueConstraint("form_id", "dedupe_key", name="uq_form_submission_dedupe"),
    )
    org_index("form_submissions")
    op.create_index("ix_form_submissions_form_id", "form_submissions", ["form_id"])
    op.create_table(
        "interactions",
        id_column(),
        org_column(),
        sa.Column("lead_id", UUID, sa.ForeignKey("leads.id", ondelete="SET NULL")),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("contact_id", UUID, sa.ForeignKey("contacts.id", ondelete="SET NULL")),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("direction", sa.String(20), nullable=False),
        sa.Column("content_text", sa.Text()),
        sa.Column("metadata_safe", JSONB, nullable=False),
        created_column("occurred_at"),
    )
    org_index("interactions")
    op.create_table(
        "public_rate_limits",
        id_column(),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.create_foreign_key(
        "fk_leads_primary_contact_id_contacts",
        "leads",
        "contacts",
        ["primary_contact_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_leads_primary_contact_id_contacts", "leads", type_="foreignkey")
    op.drop_table("public_rate_limits")
    op.drop_table("interactions")
    op.drop_table("form_submissions")
    op.drop_table("forms")
    op.drop_table("processing_records")
    op.drop_table("contact_points")
    op.drop_table("contacts")
