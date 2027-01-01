"""AI review findings: bugs, gaps and edge cases pinned to code lines

Revision ID: 006
Revises: 005
Create Date: 2026-12-11 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None

ANALYSIS_VALUES = ("not_started", "pending", "running", "completed", "partial", "failed")


def upgrade() -> None:
    status = sa.Enum(
        *ANALYSIS_VALUES, name="analysisstatus", native_enum=False, create_constraint=False
    )
    op.add_column(
        "review_tickets",
        sa.Column("findings_status", status, nullable=False, server_default="not_started"),
    )
    op.add_column("review_tickets", sa.Column("findings_error", sa.String(), nullable=True))
    op.add_column("review_tickets", sa.Column("findings_workflow_id", sa.String(), nullable=True))
    op.add_column("review_tickets", sa.Column("findings_mode", sa.String(), nullable=True))

    op.create_table(
        "review_findings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("suggestion", sa.Text(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dismissed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_review_findings_ticket_id", "review_findings", ["ticket_id"])


def downgrade() -> None:
    op.drop_index("ix_review_findings_ticket_id", table_name="review_findings")
    op.drop_table("review_findings")
    with op.batch_alter_table("review_tickets") as batch:
        for column in (
            "findings_mode",
            "findings_workflow_id",
            "findings_error",
            "findings_status",
        ):
            batch.drop_column(column)
