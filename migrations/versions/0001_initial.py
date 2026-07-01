"""Initial schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-07-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_keys",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("team", sa.String(length=120), nullable=False),
        sa.Column("requests_per_minute", sa.Integer(), nullable=False),
        sa.Column("requests_per_day", sa.Integer(), nullable=False),
        sa.Column("daily_cost_limit_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_api_keys_key_hash"), "api_keys", ["key_hash"], unique=True)

    op.create_table(
        "llm_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("api_key_id", sa.String(length=36), nullable=False),
        sa.Column("model_alias", sa.String(length=120), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("provider_model", sa.String(length=160), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 8), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["api_key_id"], ["api_keys.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_llm_requests_api_key_id"), "llm_requests", ["api_key_id"])
    op.create_index(op.f("ix_llm_requests_created_at"), "llm_requests", ["created_at"])
    op.create_index(op.f("ix_llm_requests_model_alias"), "llm_requests", ["model_alias"])
    op.create_index(op.f("ix_llm_requests_provider"), "llm_requests", ["provider"])
    op.create_index(op.f("ix_llm_requests_status"), "llm_requests", ["status"])

    op.create_table(
        "provider_attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("api_key_id", sa.String(length=36), nullable=False),
        sa.Column("model_alias", sa.String(length=120), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("provider_model", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["api_key_id"], ["api_keys.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_provider_attempts_api_key_id"), "provider_attempts", ["api_key_id"])
    op.create_index(op.f("ix_provider_attempts_created_at"), "provider_attempts", ["created_at"])
    op.create_index(op.f("ix_provider_attempts_model_alias"), "provider_attempts", ["model_alias"])
    op.create_index(op.f("ix_provider_attempts_provider"), "provider_attempts", ["provider"])
    op.create_index(op.f("ix_provider_attempts_status"), "provider_attempts", ["status"])

    op.create_table(
        "provider_rates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=False),
        sa.Column("input_rate_per_1m", sa.Numeric(12, 6), nullable=False),
        sa.Column("output_rate_per_1m", sa.Numeric(12, 6), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "model", name="uq_provider_rates_provider_model"),
    )
    op.create_index(op.f("ix_provider_rates_model"), "provider_rates", ["model"])
    op.create_index(op.f("ix_provider_rates_provider"), "provider_rates", ["provider"])


def downgrade() -> None:
    op.drop_table("provider_rates")
    op.drop_table("provider_attempts")
    op.drop_table("llm_requests")
    op.drop_table("api_keys")
