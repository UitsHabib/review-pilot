"""Track the PR head each analysis ran against

Revision ID: 010
Revises: 009
Create Date: 2026-12-14 22:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None

_COLUMNS = ("analysis_head_sha", "understanding_head_sha", "findings_head_sha")


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column("review_tickets", sa.Column(column, sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("review_tickets") as batch:
        for column in reversed(_COLUMNS):
            batch.drop_column(column)
