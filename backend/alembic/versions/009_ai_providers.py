"""Add user-defined AI providers

Revision ID: 009
Revises: 008
Create Date: 2026-12-12 02:10:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(48), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("env", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_providers_key", "ai_providers", ["key"], unique=True)
    # Usage rows are keyed by the provider's CLI kind, but allow room for longer names.
    op.alter_column("ai_usage", "provider", type_=sa.String(48), existing_type=sa.String(16))


def downgrade() -> None:
    op.alter_column("ai_usage", "provider", type_=sa.String(16), existing_type=sa.String(48))
    op.drop_index("ix_ai_providers_key", table_name="ai_providers")
    op.drop_table("ai_providers")
