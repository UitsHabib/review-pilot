"""Replace ticket priority names with P0-P4

Revision ID: 008
Revises: 007
Create Date: 2026-12-11 19:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None

TO_P = {"urgent": "P0", "high": "P1", "standard": "P2", "low": "P3"}
TO_LEGACY = {"P0": "urgent", "P1": "high", "P3": "low", "P4": "low"}


def upgrade() -> None:
    for old, new in TO_P.items():
        op.execute(
            sa.text("UPDATE review_tickets SET priority = :new WHERE priority = :old").bindparams(
                old=old, new=new
            )
        )
    op.execute("UPDATE review_tickets SET priority = 'P2' WHERE priority = 'P4'")


def downgrade() -> None:
    op.execute("UPDATE review_tickets SET priority = 'standard' WHERE priority = 'P2'")
    for old, new in TO_LEGACY.items():
        op.execute(
            sa.text("UPDATE review_tickets SET priority = :new WHERE priority = :old").bindparams(
                old=old, new=new
            )
        )
