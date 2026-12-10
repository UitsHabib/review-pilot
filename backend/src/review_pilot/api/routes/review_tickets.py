from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.exceptions import IngestionErrorCode
from review_pilot.db.session import get_db
from review_pilot.models import (
    AnalysisLog,
    AnalysisStatus,
    FileAnalysisStatus,
    FileReview,
    IngestionStatus,
    ReviewTicket,
    ReviewTicketStatus,
)
from review_pilot.repositories import (
    FileReviewRepository,
    PRCommitRepository,
    ReviewTicketRepository,
)
from review_pilot.schemas import (
    AnalysisLogLine,
    AnalyzeRequest,
    FileDiffResponse,
    FileReviewResponse,
    PRCommitResponse,
    ReviewTicketCreate,
    ReviewTicketDetailResponse,
    ReviewTicketResponse,
)
from review_pilot.services.analysis import is_analysis_active, start_analysis
from review_pilot.services.ingestion import (
    is_ingestion_stale,
    mark_ingestion_failed,
    start_ingestion,
)
from review_pilot.workflows.activities.github_service import parse_github_pr_url

router = APIRouter(prefix="/review-tickets", tags=["review-tickets"])


def _normalize_pr_url(pr_url: str) -> tuple[str, str, int]:
    """Return (canonical_url, owner/repo, number); raises ValueError if invalid."""
    repository, number = parse_github_pr_url(pr_url.strip())
    return f"https://github.com/{repository}/pull/{number}", repository, number


async def _get_ticket_or_404(db: AsyncSession, ticket_id: UUID) -> ReviewTicket:
    ticket = await ReviewTicketRepository(db).get_by_id(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.post("", response_model=ReviewTicketResponse)
async def create_review_ticket(
    ticket_create: ReviewTicketCreate,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Create a review ticket (or return the existing one) and start ingestion."""
    try:
        pr_url, repository, pr_number = _normalize_pr_url(ticket_create.pr_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    repo = ReviewTicketRepository(db)
    existing = await repo.get_by_pr_url(pr_url)
    if existing:
        if existing.ingestion_status == IngestionStatus.FAILED:
            await start_ingestion(existing, db)
        return ReviewTicketResponse.model_validate(existing)

    ticket = await repo.create(
        pr_url=pr_url,
        github_pr_id=pr_number,
        repository=repository,
        title="",
        author="",
        status=ReviewTicketStatus.NOT_STARTED.value,
        priority=ticket_create.priority or "standard",
        ingestion_status=IngestionStatus.PENDING,
    )
    await db.commit()
    await db.refresh(ticket)

    await start_ingestion(ticket, db)
    return ReviewTicketResponse.model_validate(ticket)


@router.post("/{ticket_id}/refresh", response_model=ReviewTicketResponse, status_code=202)
async def refresh_review_ticket(
    ticket_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Re-run PR ingestion unless a non-stale run is already in progress."""
    ticket = await _get_ticket_or_404(db, ticket_id)

    if ticket.ingestion_status == IngestionStatus.RUNNING:
        if not await is_ingestion_stale(ticket, db):
            raise HTTPException(status_code=409, detail="Ingestion is already running")
        await mark_ingestion_failed(ticket, db, IngestionErrorCode.TIMEOUT)

    if not await ReviewTicketRepository(db).try_begin_ingestion(ticket_id):
        raise HTTPException(status_code=409, detail="Ingestion is already running")

    await db.refresh(ticket)
    await start_ingestion(ticket, db)
    return ReviewTicketResponse.model_validate(ticket)


@router.post("/{ticket_id}/analyze", response_model=ReviewTicketResponse, status_code=202)
async def analyze_review_ticket(
    ticket_id: UUID,
    request: AnalyzeRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Re-run AI analysis for the whole ticket, or only for files that failed."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.ingestion_status != IngestionStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Ingestion has not completed")

    if await is_analysis_active(ticket):
        raise HTTPException(status_code=409, detail="Analysis is already running")
    if ticket.analysis_status in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        ticket.analysis_status = AnalysisStatus.FAILED
        await db.commit()

    if not await ReviewTicketRepository(db).try_begin_analysis(ticket_id):
        raise HTTPException(status_code=409, detail="Analysis is already running")

    await db.refresh(ticket)
    await start_analysis(
        ticket,
        db,
        failed_only=bool(request and request.failed_only),
        provider=request.provider if request else "claude",
    )
    return ReviewTicketResponse.model_validate(ticket)


@router.get("/{ticket_id}/analysis-log", response_model=list[AnalysisLogLine])
async def get_analysis_log(
    ticket_id: UUID,
    after: int = 0,
    db: AsyncSession = Depends(get_db),
) -> list[AnalysisLogLine]:
    """Live output of the latest analysis run; pass the last seen id as `after` to poll."""
    await _get_ticket_or_404(db, ticket_id)
    result = await db.execute(
        select(AnalysisLog)
        .where(AnalysisLog.ticket_id == ticket_id, AnalysisLog.id > after)
        .order_by(AnalysisLog.id)
        .limit(500)
    )
    return [AnalysisLogLine.model_validate(row) for row in result.scalars().all()]


@router.get("/{ticket_id}", response_model=ReviewTicketDetailResponse)
async def get_review_ticket(
    ticket_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketDetailResponse:
    """Get a review ticket by ID, including its commits."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    commits = await PRCommitRepository(db).get_all_by_ticket(ticket_id)
    files_count = await db.scalar(
        select(func.count()).select_from(FileReview).where(FileReview.ticket_id == ticket_id)
    )
    analysis_done = await db.scalar(
        select(func.count())
        .select_from(FileReview)
        .where(
            FileReview.ticket_id == ticket_id,
            FileReview.analysis_status != FileAnalysisStatus.PENDING,
        )
    )
    base = ReviewTicketResponse.model_validate(ticket)
    return ReviewTicketDetailResponse(
        **base.model_dump(),
        commits=[PRCommitResponse.model_validate(c) for c in commits],
        files_count=files_count or 0,
        analysis_total=files_count or 0,
        analysis_done=analysis_done or 0,
    )


@router.get("/{ticket_id}/files", response_model=list[FileReviewResponse])
async def list_ticket_files(
    ticket_id: UUID,
    sort: Literal["path", "risk", "importance"] = "path",
    db: AsyncSession = Depends(get_db),
) -> list[FileReviewResponse]:
    """List the files changed in a PR, sorted by path (default), risk or importance."""
    await _get_ticket_or_404(db, ticket_id)
    files = await FileReviewRepository(db).get_all_by_ticket(ticket_id, sort=sort)
    return [FileReviewResponse.model_validate(f) for f in files]


@router.get("/{ticket_id}/files/{file_id}/diff", response_model=FileDiffResponse)
async def get_file_diff(
    ticket_id: UUID,
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> FileDiffResponse:
    """Get the stored diff for one file of a ticket."""
    file = await FileReviewRepository(db).get_by_id(file_id)
    if not file or file.ticket_id != ticket_id:
        raise HTTPException(status_code=404, detail="File not found")
    return FileDiffResponse(
        file_id=file.id,
        file_path=file.file_path,
        diff=file.diff,
        diff_truncated=file.diff_truncated,
    )


@router.get("", response_model=list[ReviewTicketResponse])
async def list_review_tickets(
    db: AsyncSession = Depends(get_db),
) -> list[ReviewTicketResponse]:
    """List all review tickets."""
    repo = ReviewTicketRepository(db)
    tickets = await repo.list_all()
    return [ReviewTicketResponse.model_validate(t) for t in tickets]
