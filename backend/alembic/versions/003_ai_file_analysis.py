"""AI file analysis: PR summary, per-file rationale and analysis status

Revision ID: 003
Revises: 002
Create Date: 2026-12-10 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None

ANALYSIS_VALUES = ("not_started", "pending", "running", "completed", "partial", "failed")
FILE_ANALYSIS_VALUES = ("pending", "completed", "failed", "skipped")


def _analysis_enum() -> sa.Enum:
    return sa.Enum(
        *ANALYSIS_VALUES, name="analysisstatus", native_enum=False, create_constraint=False
    )


def _file_analysis_enum() -> sa.Enum:
    return sa.Enum(
        *FILE_ANALYSIS_VALUES,
        name="fileanalysisstatus",
        native_enum=False,
        create_constraint=False,
    )


def upgrade() -> None:
    op.add_column(
        "review_tickets",
        sa.Column(
            "analysis_status", _analysis_enum(), nullable=False, server_default="not_started"
        ),
    )
    op.add_column("review_tickets", sa.Column("analysis_error", sa.String(), nullable=True))
    op.add_column("review_tickets", sa.Column("analysis_workflow_id", sa.String(), nullable=True))
    op.add_column("review_tickets", sa.Column("analysis_summary", sa.Text(), nullable=True))
    op.add_column("review_tickets", sa.Column("analysis_areas", sa.JSON(), nullable=True))

    op.add_column("file_reviews", sa.Column("rationale", sa.Text(), nullable=True))
    op.add_column(
        "file_reviews",
        sa.Column(
            "analysis_status", _file_analysis_enum(), nullable=False, server_default="pending"
        ),
    )
    op.add_column("file_reviews", sa.Column("analysis_error", sa.String(), nullable=True))

    op.create_table(
        "analysis_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_analysis_logs_ticket_id", "analysis_logs", ["ticket_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_logs_ticket_id", table_name="analysis_logs")
    op.drop_table("analysis_logs")
    with op.batch_alter_table("file_reviews") as batch:
        for column in ("analysis_error", "analysis_status", "rationale"):
            batch.drop_column(column)
    with op.batch_alter_table("review_tickets") as batch:
        for column in (
            "analysis_areas",
            "analysis_summary",
            "analysis_workflow_id",
            "analysis_error",
            "analysis_status",
        ):
            batch.drop_column(column)
