from typing import Any, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, case, cast, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.exceptions import IngestionErrorCode
from review_pilot.services.freshness import ensure_fresh
from review_pilot.db.session import get_db
from review_pilot.providers.ai.registry import provider_exists
from review_pilot.models import (
    AIUsage,
    AnalysisLog,
    AnalysisStatus,
    FileAnalysisStatus,
    FileReview,
    IngestionStatus,
    ReviewFinding,
    ReviewStep,
    ReviewTicket,
    ReviewTicketPriority,
    ReviewTicketStatus,
)
from review_pilot.repositories import (
    FileReviewRepository,
    PRCommitRepository,
    ReviewTicketRepository,
)
from review_pilot.schemas import (
    AIUsageCall,
    AIUsageResponse,
    AIUsageSummary,
    AIUsageTotals,
    AnalysisLogLine,
    AnalyzeRequest,
    ExpectationsRequest,
    FindingResponse,
    FindingsRequest,
    FindingUpdate,
    Range,
    ReviewStepResponse,
    ReviewStepUpdate,
    UnderstandRequest,
    FileDiffResponse,
    FileReviewResponse,
    PRCommitResponse,
    ReviewTicketCreate,
    ReviewTicketUpdate,
    ReviewTicketDetailResponse,
    ReviewTicketListItem,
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
from review_pilot.services.findings import is_findings_active, start_findings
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


async def _require_provider(db: AsyncSession, provider: str) -> None:
    if not await provider_exists(db, provider):
        raise HTTPException(status_code=422, detail=f"Unknown AI provider: {provider}")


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
        priority=ticket_create.priority,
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
    await _require_provider(db, request.provider if request else "claude")
    if ticket.ingestion_status != IngestionStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Ingestion has not completed")

    if await is_analysis_active(ticket):
        raise HTTPException(status_code=409, detail="Analysis is already running")
    await ensure_fresh(ticket, db)
    if ticket.analysis_status in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        ticket.analysis_status = AnalysisStatus.FAILED
        await db.commit()

    if not await ReviewTicketRepository(db).try_begin_analysis(ticket_id):
        raise HTTPException(status_code=409, detail="Analysis is already running")

    await db.refresh(ticket)
    ticket.analysis_head_sha = ticket.head_sha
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


def _sum(values: list[float | int | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def _usage_totals(rows: list[AIUsage]) -> AIUsageTotals:
    """Sums skip unreported values; a total is null when nothing was reported."""
    in_tokens = _sum([r.input_tokens for r in rows])
    out_tokens = _sum([r.output_tokens for r in rows])
    return AIUsageTotals(
        calls=len(rows),
        cost_usd=_sum([None if r.cost_usd is None else float(r.cost_usd) for r in rows]),
        aic=_sum([None if r.aic is None else float(r.aic) for r in rows]),
        premium_requests=_sum(
            [None if r.premium_requests is None else float(r.premium_requests) for r in rows]
        ),
        input_tokens=None if in_tokens is None else int(in_tokens),
        output_tokens=None if out_tokens is None else int(out_tokens),
    )


@router.get("/{ticket_id}/usage", response_model=AIUsageResponse)
async def get_ai_usage(
    ticket_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AIUsageResponse:
    """AI usage of every CLI call for this ticket: Claude in USD, Copilot in AIC. Never combined."""
    await _get_ticket_or_404(db, ticket_id)
    result = await db.execute(
        select(AIUsage).where(AIUsage.ticket_id == ticket_id).order_by(AIUsage.id)
    )
    rows = list(result.scalars().all())
    return AIUsageResponse(
        claude=_usage_totals([r for r in rows if r.provider == "claude"]),
        copilot=_usage_totals([r for r in rows if r.provider == "copilot"]),
        incomplete=any(r.source != "native" for r in rows),
        calls=[AIUsageCall.model_validate(r) for r in rows],
    )


@router.post("/{ticket_id}/understand", response_model=ReviewTicketResponse, status_code=202)
async def understand_review_ticket(
    ticket_id: UUID,
    request: UnderstandRequest,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Start (or re-check) the AI's understanding of the PR: brief, expectations and review path."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    await _require_provider(db, request.provider)
    if ticket.ingestion_status != IngestionStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Ingestion has not completed")
    if request.recheck and not ticket.understanding_brief:
        raise HTTPException(status_code=409, detail="There is no brief to re-check yet")

    if await is_understanding_active(ticket):
        raise HTTPException(status_code=409, detail="Understanding is already running")

    await ensure_fresh(ticket, db)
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
    ticket.understanding_head_sha = ticket.head_sha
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


@router.post("/{ticket_id}/findings/run", response_model=ReviewTicketResponse, status_code=202)
async def run_findings(
    ticket_id: UUID,
    request: FindingsRequest,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Start the AI review that looks for bugs, gaps and edge cases in the PR."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    await _require_provider(db, request.provider)
    if ticket.ingestion_status != IngestionStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Ingestion has not completed")
    if await is_findings_active(ticket):
        raise HTTPException(status_code=409, detail="The review is already running")

    await ensure_fresh(ticket, db)
    if not request.confirmed:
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

    if ticket.findings_status in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        ticket.findings_status = AnalysisStatus.FAILED
        await db.commit()
    if not await ReviewTicketRepository(db).try_begin_findings(ticket_id):
        raise HTTPException(status_code=409, detail="The review is already running")

    if local_path:
        await save_path(db, ticket.repository, local_path)

    await db.refresh(ticket)
    ticket.findings_head_sha = ticket.head_sha
    await start_findings(ticket, db, request.provider, local_path, remote, request.mode)
    response = ReviewTicketResponse.model_validate(ticket)
    response.saved_local_path = await get_saved_path(db, ticket.repository)
    return response


def _finding_response(finding: ReviewFinding, file_id: UUID | None) -> FindingResponse:
    return FindingResponse(
        id=finding.id,
        position=finding.position,
        severity=finding.severity,
        category=finding.category,
        title=finding.title,
        description=finding.description,
        suggestion=finding.suggestion,
        file_id=file_id,
        file_path=finding.file_path,
        start_line=finding.start_line,
        end_line=finding.end_line,
        done=finding.done,
        dismissed=finding.dismissed,
    )


@router.get("/{ticket_id}/findings", response_model=list[FindingResponse])
async def list_findings(
    ticket_id: UUID, db: AsyncSession = Depends(get_db)
) -> list[FindingResponse]:
    """Bugs, gaps and edge cases the AI found, most severe first."""
    await _get_ticket_or_404(db, ticket_id)
    severity_rank = case(
        (ReviewFinding.severity == "high", 0), (ReviewFinding.severity == "medium", 1), else_=2
    )
    rows = (
        (
            await db.execute(
                select(ReviewFinding)
                .where(ReviewFinding.ticket_id == ticket_id)
                .order_by(severity_rank, ReviewFinding.position)
            )
        )
        .scalars()
        .all()
    )
    ids = {f.file_path: f.id for f in await FileReviewRepository(db).get_all_by_ticket(ticket_id)}
    return [_finding_response(r, ids.get(r.file_path)) for r in rows]


@router.patch("/{ticket_id}/findings/{finding_id}", response_model=FindingResponse)
async def update_finding(
    ticket_id: UUID,
    finding_id: UUID,
    request: FindingUpdate,
    db: AsyncSession = Depends(get_db),
) -> FindingResponse:
    """Tick a finding as checked, or dismiss it as not a real problem."""
    await _get_ticket_or_404(db, ticket_id)
    finding = await db.get(ReviewFinding, finding_id)
    if finding is None or finding.ticket_id != ticket_id:
        raise HTTPException(status_code=404, detail="Finding not found")
    if request.done is not None:
        finding.done = request.done
    if request.dismissed is not None:
        finding.dismissed = request.dismissed
    await db.commit()
    file = await FileReviewRepository(db).get_by_ticket_and_path(ticket_id, finding.file_path)
    return _finding_response(finding, file.id if file else None)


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


@router.patch("/{ticket_id}", response_model=ReviewTicketResponse)
async def update_review_ticket(
    ticket_id: UUID,
    update: ReviewTicketUpdate,
    db: AsyncSession = Depends(get_db),
) -> ReviewTicketResponse:
    """Set the ticket's priority (P0 is the most urgent, P4 the least)."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    ticket.priority = ReviewTicketPriority(update.priority)
    await db.commit()
    await db.refresh(ticket)
    return ReviewTicketResponse.model_validate(ticket)


@router.delete("/{ticket_id}", status_code=204)
async def delete_review_ticket(
    ticket_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a ticket; its files, findings, comments and logs go with it (DB cascade)."""
    await _get_ticket_or_404(db, ticket_id)
    await db.execute(delete(ReviewTicket).where(ReviewTicket.id == ticket_id))
    await db.commit()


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


@router.get("", response_model=list[ReviewTicketListItem])
async def list_review_tickets(
    q: str = "",
    priority: Literal["P0", "P1", "P2", "P3", "P4"] | None = None,
    limit: int = Query(1000, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[ReviewTicketListItem]:
    """List review tickets with search, priority filter, pagination and total AI usage."""
    stmt = select(ReviewTicket).order_by(ReviewTicket.created_at.desc(), ReviewTicket.id)
    needle = q.strip()
    if needle:
        like = f"%{needle.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(ReviewTicket.title).like(like),
                func.lower(ReviewTicket.repository).like(like),
                func.lower(ReviewTicket.author).like(like),
                func.lower(ReviewTicket.pr_url).like(like),
                cast(ReviewTicket.github_pr_id, String).like(f"%{needle}%"),
            )
        )
    if priority:
        stmt = stmt.where(ReviewTicket.priority == ReviewTicketPriority(priority))
    tickets = (await db.execute(stmt.limit(limit).offset(offset))).scalars().all()
    if not tickets:
        return []
    ticket_ids = [t.id for t in tickets]
    grouped = await db.execute(
        select(
            AIUsage.ticket_id,
            AIUsage.provider,
            func.count(AIUsage.id),
            func.sum(AIUsage.cost_usd),
            func.sum(AIUsage.aic),
            func.sum(AIUsage.premium_requests),
            func.sum(AIUsage.input_tokens),
            func.sum(AIUsage.output_tokens),
            func.sum(case((AIUsage.source != "native", 1), else_=0)),
        )
        .where(AIUsage.ticket_id.in_(ticket_ids))
        .group_by(AIUsage.ticket_id, AIUsage.provider)
    )
    empty = AIUsageTotals(
        calls=0, cost_usd=None, aic=None, premium_requests=None, input_tokens=None, output_tokens=None
    )
    usage: dict[UUID, dict[str, Any]] = {}

    def _f(value: Any) -> float | None:
        return None if value is None else float(value)

    def _i(value: Any) -> int | None:
        return None if value is None else int(value)

    for tid, provider, calls, usd, aic, premium, tokens_in, tokens_out, partial in grouped.all():
        entry = usage.setdefault(tid, {"claude": empty, "copilot": empty, "incomplete": False})
        if provider in ("claude", "copilot"):
            entry[provider] = AIUsageTotals(
                calls=calls,
                cost_usd=_f(usd),
                aic=_f(aic),
                premium_requests=_f(premium),
                input_tokens=_i(tokens_in),
                output_tokens=_i(tokens_out),
            )
        entry["incomplete"] = entry["incomplete"] or bool(partial)
    items = []
    for t in tickets:
        summary = AIUsageSummary(**usage.get(t.id, {"claude": empty, "copilot": empty, "incomplete": False}))
        items.append(
            ReviewTicketListItem(**ReviewTicketResponse.model_validate(t).model_dump(), usage=summary)
        )
    return items
