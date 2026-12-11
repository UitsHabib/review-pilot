"""Reviewer comments drafted in the diff and submitted to GitHub

Revision ID: 007
Revises: 006
Create Date: 2026-12-11 19:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "review_comments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("review_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("posted_at", sa.DateTime(), nullable=True),
        sa.Column("github_url", sa.String(), nullable=True),
    )
    op.create_index("ix_review_comments_ticket_id", "review_comments", ["ticket_id"])


def downgrade() -> None:
    op.drop_index("ix_review_comments_ticket_id", table_name="review_comments")
    op.drop_table("review_comments")
