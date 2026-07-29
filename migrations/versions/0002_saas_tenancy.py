"""Add SaaS tenant foundation.

Revision ID: 0002_saas_tenancy
Revises: 0001_initial
Create Date: 2026-07-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_saas_tenancy"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("plan", sa.String(length=40), nullable=False),
        sa.Column("billing_status", sa.String(length=40), nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=160), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_organizations_slug"), "organizations", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "organization_members",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_members_org_user"),
    )
    op.create_index(op.f("ix_organization_members_organization_id"), "organization_members", ["organization_id"])
    op.create_index(op.f("ix_organization_members_user_id"), "organization_members", ["user_id"])

    op.add_column("api_keys", sa.Column("organization_id", sa.String(length=36), nullable=True))
    op.add_column("api_keys", sa.Column("prefix", sa.String(length=24), server_default="dev", nullable=False))
    op.add_column("api_keys", sa.Column("tokens_per_day", sa.Integer(), nullable=True))
    op.add_column("api_keys", sa.Column("monthly_cost_limit_usd", sa.Numeric(12, 6), nullable=True))
    op.add_column("api_keys", sa.Column("created_by_user_id", sa.String(length=36), nullable=True))
    op.add_column("api_keys", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_api_keys_organization_id"), "api_keys", ["organization_id"])

    op.add_column("llm_requests", sa.Column("organization_id", sa.String(length=36), nullable=True))
    op.add_column("llm_requests", sa.Column("request_id", sa.String(length=64), nullable=True))
    op.add_column("llm_requests", sa.Column("billable_cost_usd", sa.Numeric(12, 8), server_default="0", nullable=False))
    op.add_column("llm_requests", sa.Column("redacted_request", sa.Text(), nullable=True))
    op.add_column("llm_requests", sa.Column("redacted_response", sa.Text(), nullable=True))
    op.create_index(op.f("ix_llm_requests_organization_id"), "llm_requests", ["organization_id"])
    op.create_index(op.f("ix_llm_requests_request_id"), "llm_requests", ["request_id"])

    op.add_column("provider_attempts", sa.Column("organization_id", sa.String(length=36), nullable=True))
    op.add_column("provider_attempts", sa.Column("request_log_id", sa.String(length=36), nullable=True))
    op.create_index(op.f("ix_provider_attempts_organization_id"), "provider_attempts", ["organization_id"])

    op.create_table(
        "provider_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("base_url", sa.String(length=255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "provider", name="uq_provider_credentials_org_provider"),
    )
    op.create_index(op.f("ix_provider_credentials_organization_id"), "provider_credentials", ["organization_id"])

    op.create_table(
        "model_aliases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("alias", sa.String(length=120), nullable=False),
        sa.Column("primary_provider", sa.String(length=80), nullable=False),
        sa.Column("primary_model", sa.String(length=160), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "alias", name="uq_model_aliases_org_alias"),
    )
    op.create_index(op.f("ix_model_aliases_organization_id"), "model_aliases", ["organization_id"])

    op.create_table(
        "model_fallbacks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("model_alias_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["model_alias_id"], ["model_aliases.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_model_fallbacks_model_alias_id"), "model_fallbacks", ["model_alias_id"])

    op.create_table(
        "usage_rollups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("period", sa.String(length=40), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("provider_cost_usd", sa.Numeric(12, 8), nullable=False),
        sa.Column("billable_cost_usd", sa.Numeric(12, 8), nullable=False),
        sa.Column("cache_hits", sa.Integer(), nullable=False),
        sa.Column("errors", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "period", "period_start", name="uq_usage_rollups_org_period_start"),
    )
    op.create_index(op.f("ix_usage_rollups_organization_id"), "usage_rollups", ["organization_id"])

    op.create_table(
        "guardrail_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("block_pii", sa.Boolean(), nullable=False),
        sa.Column("block_secrets", sa.Boolean(), nullable=False),
        sa.Column("blocked_keywords", sa.Text(), nullable=True),
        sa.Column("max_prompt_chars", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_guardrail_policies_organization_id"), "guardrail_policies", ["organization_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=120), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_logs_organization_id"), "audit_logs", ["organization_id"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("guardrail_policies")
    op.drop_table("usage_rollups")
    op.drop_table("model_fallbacks")
    op.drop_table("model_aliases")
    op.drop_table("provider_credentials")
    op.drop_index(op.f("ix_provider_attempts_organization_id"), table_name="provider_attempts")
    op.drop_column("provider_attempts", "request_log_id")
    op.drop_column("provider_attempts", "organization_id")
    op.drop_index(op.f("ix_llm_requests_request_id"), table_name="llm_requests")
    op.drop_index(op.f("ix_llm_requests_organization_id"), table_name="llm_requests")
    op.drop_column("llm_requests", "redacted_response")
    op.drop_column("llm_requests", "redacted_request")
    op.drop_column("llm_requests", "billable_cost_usd")
    op.drop_column("llm_requests", "request_id")
    op.drop_column("llm_requests", "organization_id")
    op.drop_index(op.f("ix_api_keys_organization_id"), table_name="api_keys")
    op.drop_column("api_keys", "revoked_at")
    op.drop_column("api_keys", "created_by_user_id")
    op.drop_column("api_keys", "monthly_cost_limit_usd")
    op.drop_column("api_keys", "tokens_per_day")
    op.drop_column("api_keys", "prefix")
    op.drop_column("api_keys", "organization_id")
    op.drop_table("organization_members")
    op.drop_table("users")
    op.drop_table("organizations")
