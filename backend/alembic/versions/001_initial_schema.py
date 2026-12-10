"""Initial schema creation

Revision ID: 001
Revises:
Create Date: 2026-12-10 08:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create review_tickets table
    op.create_table(
        "review_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pr_url", sa.String(), nullable=False),
        sa.Column("github_pr_id", sa.Integer(), nullable=False),
        sa.Column("repository", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("author", sa.String(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "not-started", "understanding", "reviewing", "waiting", "completed",
                name="reviewticketstatus"
            ),
            nullable=False,
            server_default="not-started",
        ),
        sa.Column(
            "priority",
            postgresql.ENUM("urgent", "high", "standard", "low", name="reviewticketpriority"),
            nullable=False,
            server_default="standard",
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("ix_review_tickets_pr_url", "pr_url"),
        sa.Index("ix_review_tickets_status", "status"),
    )

    # Create file_reviews table
    op.create_table(
        "file_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "not-reviewed", "reviewed", "needs-attention", "skipped",
                name="filereviewstatus"
            ),
            nullable=False,
            server_default="not-reviewed",
        ),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "importance",
            postgresql.ENUM("critical", "high", "medium", "low", name="fileimportance"),
            nullable=False,
            server_default="medium",
        ),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("ix_file_reviews_ticket_id", "ticket_id"),
        sa.Index("ix_file_reviews_status", "status"),
    )

    # Create ai_conversations table
    op.create_table(
        "ai_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["file_id"], ["file_reviews.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("ix_ai_conversations_ticket_id", "ticket_id"),
        sa.Index("ix_ai_conversations_file_id", "file_id"),
    )

    # Create workflow_executions table
    op.create_table(
        "workflow_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=True),
        sa.Column("workflow_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["ticket_id"], ["review_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.Index("ix_workflow_executions_workflow_id", "workflow_id"),
    )


def downgrade() -> None:
    op.drop_table("workflow_executions")
    op.drop_table("ai_conversations")
    op.drop_table("file_reviews")
    op.drop_table("review_tickets")

    # Drop enums
    sa.Enum(name="fileimportance").drop(op.get_bind(), checkfirst=False)
    sa.Enum(name="filereviewstatus").drop(op.get_bind(), checkfirst=False)
    sa.Enum(name="reviewticketpriority").drop(op.get_bind(), checkfirst=False)
    sa.Enum(name="reviewticketstatus").drop(op.get_bind(), checkfirst=False)
