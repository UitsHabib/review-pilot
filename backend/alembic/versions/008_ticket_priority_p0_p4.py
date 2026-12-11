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


def _convert(mapping: dict[str, str], default: str) -> None:
    op.execute("ALTER TABLE review_tickets ALTER COLUMN priority DROP DEFAULT")
    op.execute("ALTER TABLE review_tickets ALTER COLUMN priority TYPE VARCHAR(16) USING priority::text")
    for old, new in mapping.items():
        op.execute(sa.text("UPDATE review_tickets SET priority = :new WHERE priority = :old").bindparams(old=old, new=new))
    op.execute(f"ALTER TABLE review_tickets ALTER COLUMN priority SET DEFAULT '{default}'")


def upgrade() -> None:
    _convert(TO_P, "P2")
    op.execute("DROP TYPE IF EXISTS reviewticketpriority")


def downgrade() -> None:
    op.execute("CREATE TYPE reviewticketpriority AS ENUM ('urgent', 'high', 'standard', 'low')")
    op.execute("ALTER TABLE review_tickets ALTER COLUMN priority DROP DEFAULT")
    op.execute(
        "UPDATE review_tickets SET priority = CASE priority "
        "WHEN 'P0' THEN 'urgent' WHEN 'P1' THEN 'high' WHEN 'P3' THEN 'low' WHEN 'P4' THEN 'low' "
        "ELSE 'standard' END"
    )
    op.execute(
        "ALTER TABLE review_tickets ALTER COLUMN priority TYPE reviewticketpriority "
        "USING priority::reviewticketpriority"
    )
    op.execute("ALTER TABLE review_tickets ALTER COLUMN priority SET DEFAULT 'standard'")
