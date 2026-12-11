from datetime import datetime
from uuid import UUID

from temporalio import activity

from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import IngestionStatus, ReviewTicket, ReviewTicketStatus
from review_pilot.repositories import (
    PRCommitRepository,
    ReviewTicketRepository,
    WorkflowExecutionRepository,
)
from review_pilot.workflows.activities.github_service import GitHubPRMetadata

_EXECUTION_STATUS = {
    IngestionStatus.RUNNING: "RUNNING",
    IngestionStatus.COMPLETED: "COMPLETED",
    IngestionStatus.FAILED: "FAILED",
    IngestionStatus.PENDING: "PENDING",
}


@activity.defn
async def update_status(
    ticket_id: str,
    workflow_id: str,
    run_id: str,
    ingestion_status: str,
    error: str | None = None,
) -> None:
    """Record ingestion progress on the ticket and its workflow execution row."""
    status = IngestionStatus(ingestion_status)
    ticket_uuid = UUID(ticket_id)

    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")

        ticket.ingestion_status = status
        ticket.ingestion_error = error if status == IngestionStatus.FAILED else None
        if status == IngestionStatus.RUNNING:
            ticket.status = ReviewTicketStatus.UNDERSTANDING
            if ticket.started_at is None:
                ticket.started_at = datetime.utcnow()

        await WorkflowExecutionRepository(session).upsert_by_workflow_id(
            ticket_uuid, workflow_id, run_id, _EXECUTION_STATUS[status]
        )
        await session.commit()


@activity.defn
async def persist_metadata(ticket_id: str, metadata: GitHubPRMetadata) -> None:
    """Store PR metadata on the ticket and replace its commits."""
    ticket_uuid = UUID(ticket_id)

    async with AsyncSessionLocal() as session:
        ticket: ReviewTicket | None = await ReviewTicketRepository(session).get_by_id(
            ticket_uuid
        )
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")

        ticket.title = metadata.title
        ticket.author = metadata.author
        ticket.repository = metadata.repository
        ticket.github_pr_id = metadata.pr_number
        ticket.description = metadata.description
        ticket.additions = metadata.additions
        ticket.deletions = metadata.deletions
        ticket.head_sha = metadata.head_sha
        if metadata.merged_at:
            # A merged PR needs no further review.
            ticket.status = ReviewTicketStatus.COMPLETED
            if ticket.completed_at is None:
                ticket.completed_at = datetime.utcnow()

        await PRCommitRepository(session).replace_commits(
            ticket_uuid,
            [{"sha": c.sha, "message": c.message, "author": c.author} for c in metadata.commits],
        )
        await session.commit()
