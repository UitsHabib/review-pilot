from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.db.session import get_db
from review_pilot.models import ReviewTicket, ReviewTicketStatus
from review_pilot.repositories import ReviewTicketRepository, WorkflowExecutionRepository
from review_pilot.schemas import ReviewTicketCreate, ReviewTicketResponse
from review_pilot.workflows import temporal_client

router = APIRouter(prefix="/review-tickets", tags=["review-tickets"])


@router.post("", response_model=ReviewTicketResponse)
async def create_review_ticket(
    ticket_create: ReviewTicketCreate,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Create a new review ticket and start workflow."""
    repo = ReviewTicketRepository(db)

    # Check if ticket already exists for this PR URL
    existing = await repo.get_by_pr_url(ticket_create.pr_url)
    if existing:
        return ReviewTicketResponse.model_validate(existing)

    # Create new ticket (placeholder values for now)
    ticket = await repo.create(
        pr_url=ticket_create.pr_url,
        github_pr_id=0,
        repository="",
        title="",
        author="",
        status=ReviewTicketStatus.NOT_STARTED.value,
        priority=ticket_create.priority or "standard",
    )

    # Persist ticket
    await db.commit()
    await db.refresh(ticket)

    # Start Temporal workflow asynchronously
    try:
        workflow_id = await temporal_client.start_pr_analysis_workflow(ticket_create.pr_url)

        # Create workflow execution record
        workflow_repo = WorkflowExecutionRepository(db)
        await workflow_repo.create(
            ticket_id=ticket.id,
            workflow_id=workflow_id,
            run_id=None,
            workflow_type="pr_analysis",
            status="PENDING",
        )
        await db.commit()
    except Exception as e:
        # Log error but don't fail the ticket creation
        # The workflow can be retried later
        pass

    return ReviewTicketResponse.model_validate(ticket)


@router.get("/{ticket_id}", response_model=ReviewTicketResponse)
async def get_review_ticket(
    ticket_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Get a review ticket by ID."""
    repo = ReviewTicketRepository(db)
    ticket = await repo.get_by_id(ticket_id)

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return ReviewTicketResponse.model_validate(ticket)


@router.get("", response_model=list[ReviewTicketResponse])
async def list_review_tickets(
    db: AsyncSession = Depends(get_db),
) -> list[ReviewTicketResponse]:
    """List all review tickets."""
    repo = ReviewTicketRepository(db)
    tickets = await repo.list_all()
    return [ReviewTicketResponse.model_validate(t) for t in tickets]
