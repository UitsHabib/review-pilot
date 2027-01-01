"""PR understanding: brief, file roles, review path, remembered repository paths

Revision ID: 004
Revises: 003
Create Date: 2026-12-10 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None

ANALYSIS_VALUES = ("not_started", "pending", "running", "completed", "partial", "failed")


def upgrade() -> None:
    status = sa.Enum(
        *ANALYSIS_VALUES, name="analysisstatus", native_enum=False, create_constraint=False
    )
    op.add_column(
        "review_tickets",
        sa.Column("understanding_status", status, nullable=False, server_default="not_started"),
    )
    op.add_column("review_tickets", sa.Column("understanding_error", sa.String(), nullable=True))
    op.add_column(
        "review_tickets", sa.Column("understanding_workflow_id", sa.String(), nullable=True)
    )
    op.add_column("review_tickets", sa.Column("understanding_brief", sa.JSON(), nullable=True))
    op.add_column("file_reviews", sa.Column("role", sa.Text(), nullable=True))
    op.add_column("file_reviews", sa.Column("contribution", sa.Text(), nullable=True))

    op.create_table(
        "review_steps",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("ranges", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_review_steps_ticket_id", "review_steps", ["ticket_id"])

    op.create_table(
        "repository_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("repository", sa.String(), nullable=False, unique=True),
        sa.Column("local_path", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("repository_settings")
    op.drop_index("ix_review_steps_ticket_id", table_name="review_steps")
    op.drop_table("review_steps")
    with op.batch_alter_table("file_reviews") as batch:
        batch.drop_column("contribution")
        batch.drop_column("role")
    with op.batch_alter_table("review_tickets") as batch:
        for column in (
            "understanding_brief",
            "understanding_workflow_id",
            "understanding_error",
            "understanding_status",
        ):
            batch.drop_column(column)
