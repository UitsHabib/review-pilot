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
    ReviewStep,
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
    ExpectationsRequest,
    Range,
    ReviewStepResponse,
    ReviewStepUpdate,
    UnderstandRequest,
    FileDiffResponse,
    FileReviewResponse,
    PRCommitResponse,
    ReviewTicketCreate,
    ReviewTicketDetailResponse,
    ReviewTicketResponse,
)
from review_pilot.analysis.worktree import WorktreeError, validate_local_repo
from review_pilot.core.config import settings
from review_pilot.services.understanding import (
    get_saved_path,
    is_understanding_active,
    measure_pr,
    new_expectation_id,
    save_path,
    start_understanding,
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


@router.post("/{ticket_id}/understand", response_model=ReviewTicketResponse, status_code=202)
async def understand_review_ticket(
    ticket_id: UUID,
    request: UnderstandRequest,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Start (or re-check) the AI's understanding of the PR: brief, expectations and review path."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.ingestion_status != IngestionStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Ingestion has not completed")
    if request.recheck and not ticket.understanding_brief:
        raise HTTPException(status_code=409, detail="There is no brief to re-check yet")

    if await is_understanding_active(ticket):
        raise HTTPException(status_code=409, detail="Understanding is already running")

    if not request.recheck and not request.confirmed:
        size = await measure_pr(db, ticket)
        if size.over_limit:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "over_limit",
                    "files": size.files,
                    "changed_lines": size.changed_lines,
                    "max_files": settings.understanding_max_files,
                    "max_changed_lines": settings.understanding_max_changed_lines,
                },
            )

    local_path = (request.local_path or "").strip() or None
    remote: str | None = None
    if local_path:
        try:
            local_path, remote = await validate_local_repo(local_path, ticket.repository)
        except WorktreeError as exc:
            raise HTTPException(
                status_code=400, detail={"code": "invalid_path", "message": str(exc)}
            )
    elif request.recheck:
        saved = await get_saved_path(db, ticket.repository)
        if saved and ticket.understanding_brief and ticket.understanding_brief.get("codebase_used"):
            try:
                local_path, remote = await validate_local_repo(saved, ticket.repository)
            except WorktreeError:
                local_path = remote = None

    if ticket.understanding_status in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        ticket.understanding_status = AnalysisStatus.FAILED
        await db.commit()
    if not await ReviewTicketRepository(db).try_begin_understanding(ticket_id):
        raise HTTPException(status_code=409, detail="Understanding is already running")

    if local_path and not request.recheck:
        await save_path(db, ticket.repository, local_path)

    await db.refresh(ticket)
    await start_understanding(
        ticket, db, request.provider, local_path, remote, recheck=request.recheck
    )
    response = ReviewTicketResponse.model_validate(ticket)
    response.saved_local_path = await get_saved_path(db, ticket.repository)
    return response


@router.put("/{ticket_id}/expectations", response_model=ReviewTicketResponse)
async def update_expectations(
    ticket_id: UUID,
    request: ExpectationsRequest,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Replace the expected behaviours; changed or new ones go back to `unchecked`."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    brief = ticket.understanding_brief
    if not brief:
        raise HTTPException(status_code=409, detail="There is no brief to edit yet")
    if await is_understanding_active(ticket):
        raise HTTPException(status_code=409, detail="Understanding is running")

    current = {e["id"]: e for e in brief.get("expectations", [])}
    used: set[str] = set()
    updated = []
    for item in request.expectations:
        text = item.text.strip()
        if not text:
            raise HTTPException(status_code=422, detail="Expectations cannot be empty")
        old = current.get(item.id) if item.id else None
        if old is not None and old["id"] not in used and old["text"] == text:
            used.add(old["id"])
            updated.append(old)
            continue
        new_id = new_expectation_id(set(current) | used)
        used.add(new_id)
        updated.append(
            {
                "id": new_id,
                "text": text,
                "status": "unchecked",
                "evidence": [],
                "note": "",
                "edited": True,
            }
        )
    ticket.understanding_brief = {**brief, "expectations": updated}
    await db.commit()
    await db.refresh(ticket)
    response = ReviewTicketResponse.model_validate(ticket)
    response.saved_local_path = await get_saved_path(db, ticket.repository)
    return response


async def _step_response(db: AsyncSession, step: ReviewStep, file_id: UUID | None) -> ReviewStepResponse:
    return ReviewStepResponse(
        id=step.id,
        position=step.position,
        title=step.title,
        reason=step.reason,
        file_id=file_id,
        file_path=step.file_path,
        ranges=[Range(**r) for r in step.ranges or []],
        note=step.note or "",
        done=step.done,
    )


@router.get("/{ticket_id}/review-path", response_model=list[ReviewStepResponse])
async def get_review_path(
    ticket_id: UUID, db: AsyncSession = Depends(get_db)
) -> list[ReviewStepResponse]:
    """The AI's suggested reading order for this PR."""
    await _get_ticket_or_404(db, ticket_id)
    steps = (
        (
            await db.execute(
                select(ReviewStep)
                .where(ReviewStep.ticket_id == ticket_id)
                .order_by(ReviewStep.position)
            )
        )
        .scalars()
        .all()
    )
    ids = {
        f.file_path: f.id
        for f in await FileReviewRepository(db).get_all_by_ticket(ticket_id)
    }
    return [await _step_response(db, s, ids.get(s.file_path)) for s in steps]


@router.patch("/{ticket_id}/review-path/{step_id}", response_model=ReviewStepResponse)
async def update_review_step(
    ticket_id: UUID,
    step_id: UUID,
    request: ReviewStepUpdate,
    db: AsyncSession = Depends(get_db),
) -> ReviewStepResponse:
    """Tick a review step done or not."""
    await _get_ticket_or_404(db, ticket_id)
    step = await db.get(ReviewStep, step_id)
    if step is None or step.ticket_id != ticket_id:
        raise HTTPException(status_code=404, detail="Step not found")
    step.done = request.done
    await db.commit()
    file = await FileReviewRepository(db).get_by_ticket_and_path(ticket_id, step.file_path)
    return await _step_response(db, step, file.id if file else None)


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
    base.saved_local_path = await get_saved_path(db, ticket.repository)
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
