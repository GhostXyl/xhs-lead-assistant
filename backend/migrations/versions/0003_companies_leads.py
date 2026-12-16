"""Company evidence, prospecting, and lead state tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_companies_leads"
down_revision = "0002_imports_jobs"
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def id_column():
    return sa.Column("id", UUID, primary_key=True)


def created_column(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def org_column():
    return sa.Column("org_id", UUID, sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "companies",
        id_column(),
        org_column(),
        sa.Column("legal_name", sa.String(500), nullable=False),
        sa.Column("normalized_name", sa.String(500), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False),
        sa.Column("region", sa.String(200)),
        sa.Column("website", sa.String(1000)),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("merged_into", UUID, sa.ForeignKey("companies.id", ondelete="RESTRICT")),
        sa.Column("version", sa.Integer(), nullable=False),
        created_column(),
        created_column("updated_at"),
    )
    op.create_index("ix_companies_org_id", "companies", ["org_id"])
    op.create_index("ix_companies_normalized_name", "companies", ["normalized_name"])
    op.execute("CREATE INDEX companies_normalized_name_trgm ON companies USING gin (normalized_name gin_trgm_ops)")
    op.create_table(
        "company_identifiers",
        id_column(),
        org_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheme", sa.String(30), nullable=False),
        sa.Column("value_normalized", sa.String(200), nullable=False),
        sa.Column("verification_status", sa.String(30), nullable=False),
        sa.Column("raw_record_id", UUID, sa.ForeignKey("raw_records.id", ondelete="SET NULL")),
    )
    op.create_index("ix_company_identifiers_org_id", "company_identifiers", ["org_id"])
    op.create_index("ix_company_identifiers_company_id", "company_identifiers", ["company_id"])
    op.execute(
        "CREATE UNIQUE INDEX uq_company_identifier ON company_identifiers (scheme, value_normalized) "
        "WHERE verification_status <> 'invalid'"
    )
    op.create_table(
        "company_aliases",
        id_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alias", sa.String(500), nullable=False),
        sa.Column("normalized_alias", sa.String(500), nullable=False),
        sa.Column("raw_record_id", UUID, sa.ForeignKey("raw_records.id", ondelete="SET NULL")),
    )
    op.create_index("ix_company_aliases_company_id", "company_aliases", ["company_id"])
    op.create_table(
        "company_facts",
        id_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_name", sa.String(100), nullable=False),
        sa.Column("value_json", JSONB, nullable=False),
        sa.Column("fact_kind", sa.String(30), nullable=False),
        sa.Column("confidence", sa.Float()),
        sa.Column("evidence_id", UUID, sa.ForeignKey("evidence_items.id", ondelete="SET NULL")),
        sa.Column("supersedes_id", UUID, sa.ForeignKey("company_facts.id", ondelete="SET NULL")),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        created_column(),
    )
    op.create_index("ix_company_facts_company_id", "company_facts", ["company_id"])
    op.create_table(
        "duplicate_candidates",
        id_column(),
        org_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("reason", sa.String(100), nullable=False),
        created_column(),
        sa.Column("resolved_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("company_id", "candidate_company_id", name="uq_duplicate_pair"),
    )
    op.create_index("ix_duplicate_candidates_org_id", "duplicate_candidates", ["org_id"])
    op.create_index("ix_duplicate_candidates_company_id", "duplicate_candidates", ["company_id"])
    op.create_table(
        "icp_rules",
        id_column(),
        org_column(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", JSONB, nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        created_column(),
        sa.UniqueConstraint("org_id", "name", "version", name="uq_icp_org_name_version"),
    )
    op.create_index("ix_icp_rules_org_id", "icp_rules", ["org_id"])
    op.create_table(
        "leads",
        id_column(),
        org_column(),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("primary_contact_id", UUID),
        sa.Column("origin", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("owner_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("qualified_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("qualified_at", sa.DateTime(timezone=True)),
        sa.Column("disqualification_reason", sa.String(1000)),
        sa.Column("idempotency_key", sa.String(200), unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        created_column(),
        created_column("updated_at"),
    )
    op.create_index("ix_leads_org_id", "leads", ["org_id"])
    op.create_index("ix_leads_company_id", "leads", ["company_id"])
    op.create_index("ix_leads_status", "leads", ["status"])
    op.create_table(
        "lead_state_history",
        id_column(),
        sa.Column("lead_id", UUID, sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=False),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column("actor_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        created_column(),
    )
    op.create_index("ix_lead_state_history_lead_id", "lead_state_history", ["lead_id"])
    op.create_table(
        "score_results",
        id_column(),
        org_column(),
        sa.Column("lead_id", UUID, sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_id", UUID, sa.ForeignKey("icp_rules.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("total_score", sa.Integer(), nullable=False),
        sa.Column("breakdown", JSONB, nullable=False),
        sa.Column("missing_fields", JSONB, nullable=False),
        sa.Column("evidence_ids", JSONB, nullable=False),
        sa.Column("ai_run_id", UUID),
        created_column(),
    )
    op.create_index("ix_score_results_org_id", "score_results", ["org_id"])
    op.create_index("ix_score_results_lead_id", "score_results", ["lead_id"])


def downgrade() -> None:
    op.drop_table("score_results")
    op.drop_table("lead_state_history")
    op.drop_table("leads")
    op.drop_table("icp_rules")
    op.drop_table("duplicate_candidates")
    op.drop_table("company_facts")
    op.drop_table("company_aliases")
    op.drop_table("company_identifiers")
    op.drop_table("companies")
