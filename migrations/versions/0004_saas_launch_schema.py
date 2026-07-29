"""Complete the SaaS launch schema.

Revision ID: 0004_saas_launch_schema
Revises: 0003_saas_auth_invites
Create Date: 2026-07-29
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision = "0004_saas_launch_schema"
down_revision = "0003_saas_auth_invites"
branch_labels = None
depends_on = None

LEGACY_ORGANIZATION_ID = "00000000-0000-0000-0000-000000000001"


def upgrade() -> None:
    op.add_column("api_keys", sa.Column("model_allowlist", sa.Text(), nullable=True))
    op.add_column("api_keys", sa.Column("provider_allowlist", sa.Text(), nullable=True))
    op.add_column(
        "model_aliases",
        sa.Column("routing_strategy", sa.String(length=40), server_default="fallback", nullable=False),
    )
    op.add_column(
        "model_fallbacks",
        sa.Column("weight", sa.Integer(), server_default="100", nullable=False),
    )
    op.add_column("organizations", sa.Column("ip_allowlist", sa.Text(), nullable=True))
    op.add_column(
        "organizations",
        sa.Column("no_log_mode", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "organizations",
        sa.Column("data_retention_days", sa.Integer(), server_default="90", nullable=False),
    )
    op.add_column(
        "organizations",
        sa.Column("sso_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )

    op.create_table(
        "alert_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("metric", sa.String(length=80), nullable=False),
        sa.Column("threshold", sa.Numeric(12, 6), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("target", sa.String(length=512), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_alert_policies_organization_id"), "alert_policies", ["organization_id"])

    op.create_table(
        "alert_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("policy_id", sa.String(length=36), nullable=False),
        sa.Column("metric", sa.String(length=80), nullable=False),
        sa.Column("value", sa.Numeric(12, 6), nullable=False),
        sa.Column("threshold", sa.Numeric(12, 6), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["policy_id"], ["alert_policies.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_alert_events_organization_id"), "alert_events", ["organization_id"])
    op.create_index(op.f("ix_alert_events_policy_id"), "alert_events", ["policy_id"])

    _backfill_legacy_organization()
    _enforce_tenant_constraints()


def downgrade() -> None:
    _drop_tenant_constraints()
    op.drop_table("alert_events")
    op.drop_table("alert_policies")
    op.drop_column("organizations", "sso_enabled")
    op.drop_column("organizations", "data_retention_days")
    op.drop_column("organizations", "no_log_mode")
    op.drop_column("organizations", "ip_allowlist")
    op.drop_column("model_fallbacks", "weight")
    op.drop_column("model_aliases", "routing_strategy")
    op.drop_column("api_keys", "provider_allowlist")
    op.drop_column("api_keys", "model_allowlist")


def _backfill_legacy_organization() -> None:
    connection = op.get_bind()
    tenant_columns: Sequence[tuple[str, str]] = (
        ("api_keys", "organization_id"),
        ("llm_requests", "organization_id"),
        ("provider_attempts", "organization_id"),
    )
    has_legacy_rows = any(
        connection.execute(sa.text(f"SELECT 1 FROM {table} WHERE {column} IS NULL LIMIT 1")).first()
        for table, column in tenant_columns
    )
    if not has_legacy_rows:
        return

    organization_exists = connection.execute(
        sa.text("SELECT 1 FROM organizations WHERE id = :id"),
        {"id": LEGACY_ORGANIZATION_ID},
    ).first()
    if not organization_exists:
        connection.execute(
            sa.text(
                """
                INSERT INTO organizations (
                    id, name, slug, plan, billing_status, created_at,
                    no_log_mode, data_retention_days, sso_enabled
                )
                VALUES (
                    :id, 'Legacy Organization', 'legacy', 'development', 'active',
                    CURRENT_TIMESTAMP, false, 90, false
                )
                """
            ),
            {"id": LEGACY_ORGANIZATION_ID},
        )

    connection.execute(
        sa.text("UPDATE api_keys SET organization_id = :id WHERE organization_id IS NULL"),
        {"id": LEGACY_ORGANIZATION_ID},
    )
    connection.execute(
        sa.text(
            """
            UPDATE llm_requests
            SET organization_id = (
                SELECT api_keys.organization_id
                FROM api_keys
                WHERE api_keys.id = llm_requests.api_key_id
            )
            WHERE organization_id IS NULL
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE provider_attempts
            SET organization_id = (
                SELECT api_keys.organization_id
                FROM api_keys
                WHERE api_keys.id = provider_attempts.api_key_id
            )
            WHERE organization_id IS NULL
            """
        )
    )


def _enforce_tenant_constraints() -> None:
    with op.batch_alter_table("api_keys") as batch:
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key(
            "fk_api_keys_organization_id",
            "organizations",
            ["organization_id"],
            ["id"],
        )
        batch.create_foreign_key(
            "fk_api_keys_created_by_user_id",
            "users",
            ["created_by_user_id"],
            ["id"],
        )
    with op.batch_alter_table("llm_requests") as batch:
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key(
            "fk_llm_requests_organization_id",
            "organizations",
            ["organization_id"],
            ["id"],
        )
    with op.batch_alter_table("provider_attempts") as batch:
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key(
            "fk_provider_attempts_organization_id",
            "organizations",
            ["organization_id"],
            ["id"],
        )
        batch.create_foreign_key(
            "fk_provider_attempts_request_log_id",
            "llm_requests",
            ["request_log_id"],
            ["id"],
        )


def _drop_tenant_constraints() -> None:
    with op.batch_alter_table("provider_attempts") as batch:
        batch.drop_constraint("fk_provider_attempts_request_log_id", type_="foreignkey")
        batch.drop_constraint("fk_provider_attempts_organization_id", type_="foreignkey")
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=True)
    with op.batch_alter_table("llm_requests") as batch:
        batch.drop_constraint("fk_llm_requests_organization_id", type_="foreignkey")
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=True)
    with op.batch_alter_table("api_keys") as batch:
        batch.drop_constraint("fk_api_keys_created_by_user_id", type_="foreignkey")
        batch.drop_constraint("fk_api_keys_organization_id", type_="foreignkey")
        batch.alter_column("organization_id", existing_type=sa.String(length=36), nullable=True)
