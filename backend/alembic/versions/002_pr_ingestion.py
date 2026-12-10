"""PR ingestion data: ticket metadata, file diffs and commits

Revision ID: 002
Revises: 001
Create Date: 2026-12-10 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None

INGESTION_VALUES = ("pending", "running", "completed", "failed")
CHANGE_TYPE_VALUES = ("added", "modified", "removed", "renamed")

# Rows that predate ingestion hold placeholder data; mark them failed so the UI
# does not poll forever. Users can recover them with refresh.
BACKFILL_LEGACY_SQL = (
    "UPDATE review_tickets SET ingestion_status = 'failed', ingestion_error = 'legacy'"
)

# Keep the newest row per (ticket_id, file_path) before enforcing uniqueness.
DEDUPE_FILE_REVIEWS_SQL = """
    DELETE FROM file_reviews WHERE id IN (
        SELECT id FROM (
            SELECT id, ROW_NUMBER() OVER (
                PARTITION BY ticket_id, file_path ORDER BY id DESC
            ) AS rn
            FROM file_reviews
        ) ranked WHERE rn > 1
    )
"""


def _ingestion_enum() -> postgresql.ENUM:
    return postgresql.ENUM(*INGESTION_VALUES, name="ingestionstatus", create_type=False)


def _change_type_enum() -> postgresql.ENUM:
    return postgresql.ENUM(*CHANGE_TYPE_VALUES, name="changetype", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(*INGESTION_VALUES, name="ingestionstatus").create(bind, checkfirst=True)
    postgresql.ENUM(*CHANGE_TYPE_VALUES, name="changetype").create(bind, checkfirst=True)

    op.add_column("review_tickets", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("review_tickets", sa.Column("additions", sa.Integer(), nullable=True))
    op.add_column("review_tickets", sa.Column("deletions", sa.Integer(), nullable=True))
    op.add_column("review_tickets", sa.Column("head_sha", sa.String(), nullable=True))
    op.add_column(
        "review_tickets",
        sa.Column(
            "ingestion_status",
            _ingestion_enum(),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column("review_tickets", sa.Column("ingestion_error", sa.String(), nullable=True))

    op.execute(BACKFILL_LEGACY_SQL)

    op.add_column(
        "file_reviews",
        sa.Column(
            "change_type", _change_type_enum(), nullable=False, server_default="modified"
        ),
    )
    op.add_column(
        "file_reviews",
        sa.Column("additions", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "file_reviews",
        sa.Column("deletions", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("file_reviews", sa.Column("previous_path", sa.String(), nullable=True))
    op.add_column("file_reviews", sa.Column("diff", sa.Text(), nullable=True))
    op.add_column(
        "file_reviews",
        sa.Column("diff_truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.execute(DEDUPE_FILE_REVIEWS_SQL)
    op.create_unique_constraint(
        "uq_file_reviews_ticket_path", "file_reviews", ["ticket_id", "file_path"]
    )

    op.create_table(
        "pr_commits",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sha", sa.String(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("author", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_id", "sha", name="uq_pr_commits_ticket_sha"),
    )
    op.create_index("ix_pr_commits_ticket_id", "pr_commits", ["ticket_id"])


def downgrade() -> None:
    op.drop_index("ix_pr_commits_ticket_id", table_name="pr_commits")
    op.drop_table("pr_commits")

    op.drop_constraint("uq_file_reviews_ticket_path", "file_reviews", type_="unique")
    for column in (
        "diff_truncated",
        "diff",
        "previous_path",
        "deletions",
        "additions",
        "change_type",
    ):
        op.drop_column("file_reviews", column)

    for column in (
        "ingestion_error",
        "ingestion_status",
        "head_sha",
        "deletions",
        "additions",
        "description",
    ):
        op.drop_column("review_tickets", column)

    bind = op.get_bind()
    postgresql.ENUM(name="changetype").drop(bind, checkfirst=True)
    postgresql.ENUM(name="ingestionstatus").drop(bind, checkfirst=True)
