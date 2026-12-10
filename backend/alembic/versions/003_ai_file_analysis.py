"""AI file analysis: PR summary, per-file rationale and analysis status

Revision ID: 003
Revises: 002
Create Date: 2026-12-10 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None

ANALYSIS_VALUES = ("not_started", "pending", "running", "completed", "partial", "failed")
FILE_ANALYSIS_VALUES = ("pending", "completed", "failed", "skipped")


def _analysis_enum() -> postgresql.ENUM:
    return postgresql.ENUM(*ANALYSIS_VALUES, name="analysisstatus", create_type=False)


def _file_analysis_enum() -> postgresql.ENUM:
    return postgresql.ENUM(*FILE_ANALYSIS_VALUES, name="fileanalysisstatus", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(*ANALYSIS_VALUES, name="analysisstatus").create(bind, checkfirst=True)
    postgresql.ENUM(*FILE_ANALYSIS_VALUES, name="fileanalysisstatus").create(
        bind, checkfirst=True
    )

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
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_analysis_logs_ticket_id", "analysis_logs", ["ticket_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_logs_ticket_id", table_name="analysis_logs")
    op.drop_table("analysis_logs")
    for column in ("analysis_error", "analysis_status", "rationale"):
        op.drop_column("file_reviews", column)
    for column in (
        "analysis_areas",
        "analysis_summary",
        "analysis_workflow_id",
        "analysis_error",
        "analysis_status",
    ):
        op.drop_column("review_tickets", column)

    bind = op.get_bind()
    postgresql.ENUM(name="fileanalysisstatus").drop(bind, checkfirst=True)
    postgresql.ENUM(name="analysisstatus").drop(bind, checkfirst=True)
