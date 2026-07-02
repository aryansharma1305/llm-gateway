"""Add SaaS auth invite support.

Revision ID: 0003_saas_auth_invites
Revises: 0002_saas_tenancy
Create Date: 2026-07-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_saas_auth_invites"
down_revision = "0002_saas_tenancy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organization_invites",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "email", name="uq_org_invites_org_email"),
    )
    op.create_index(op.f("ix_organization_invites_email"), "organization_invites", ["email"])
    op.create_index(op.f("ix_organization_invites_organization_id"), "organization_invites", ["organization_id"])
    op.create_index(op.f("ix_organization_invites_token_hash"), "organization_invites", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_table("organization_invites")
