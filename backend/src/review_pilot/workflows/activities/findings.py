import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, select
from temporalio import activity
from temporalio.exceptions import ApplicationError

from review_pilot.analysis.findings_parsing import parse_findings
from review_pilot.analysis.findings_prompts import build_findings_prompt
from review_pilot.analysis.hunks import parse_hunks
from review_pilot.analysis.understanding_prompts import FileDiffInput
from review_pilot.analysis.worktree import WorktreeError, create_worktree, remove_worktree
from review_pilot.core.config import settings
from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import AnalysisLog, AnalysisStatus, FileReview, ReviewFinding
from review_pilot.repositories import FileReviewRepository, ReviewTicketRepository
from review_pilot.workflows.activities.analysis import _log, _snippet, get_agent
from review_pilot.workflows.activities.understanding import (
    GroupResult,
    _analysable,
    _chunk,
    _run_stage,
)

logger = logging.getLogger(__name__)

PER_FILE = "per_file"
GROUPED = "grouped"


@dataclass
class FindingsPlan:
    groups: list[list[str]]
    worktree: str | None


def _worktree_key(ticket_id: str) -> str:
    # Separate from the understanding worktree so both can run side by side.
    return f"{ticket_id}-review"


async def _set_failed(ticket_id: UUID, error: str) -> None:
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_id)
        if ticket is None:
            return
        ticket.findings_status = AnalysisStatus.FAILED
        ticket.findings_error = error
        await session.commit()


@activity.defn
async def prepare_findings(
    ticket_id: str, workflow_id: str, local_path: str | None, remote: str | None, mode: str
) -> FindingsPlan:
    """Mark the run started, clear old findings, plan the AI calls and create the PR worktree."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        ticket.findings_status = AnalysisStatus.RUNNING
        ticket.findings_error = None
        ticket.findings_workflow_id = workflow_id
        ticket.findings_mode = mode
        pr_number = ticket.github_pr_id
        head_sha = ticket.head_sha

        files = _analysable(await FileReviewRepository(session).get_all_by_ticket(ticket_uuid))
        size = 1 if mode == PER_FILE else settings.understanding_group_size
        groups = _chunk([str(f.id) for f in files], size)

        await session.execute(delete(ReviewFinding).where(ReviewFinding.ticket_id == ticket_uuid))
        await session.execute(delete(AnalysisLog).where(AnalysisLog.ticket_id == ticket_uuid))
        session.add(
            AnalysisLog(
                ticket_id=ticket_uuid,
                message=f"$ review started: {len(files)} file(s), {len(groups)} AI call(s) ({mode.replace('_', ' ')})",
            )
        )
        await session.commit()

    worktree: str | None = None
    if local_path and remote:
        await _log(ticket_uuid, f"$ git: checking out PR #{pr_number} into a temporary worktree…")
        try:
            worktree = await create_worktree(
                local_path, remote, _worktree_key(ticket_id), pr_number, head_sha
            )
        except WorktreeError as exc:
            await _log(ticket_uuid, f"✗ worktree: {_snippet(str(exc), 250)}")
            await remove_worktree(local_path, _worktree_key(ticket_id))
            await _set_failed(ticket_uuid, AnalysisErrorCode.WORKTREE_FAILED.value)
            raise ApplicationError(str(exc), non_retryable=True) from exc
        await _log(ticket_uuid, "✓ worktree ready; the AI can read the codebase")
    else:
        await _log(ticket_uuid, "! no local codebase given; reviewing the diff only")
    return FindingsPlan(groups=groups, worktree=worktree)


@activity.defn
async def review_files(
    ticket_id: str, file_ids: list[str], provider: str, worktree: str | None
) -> GroupResult:
    """Look for bugs, gaps and edge cases in one group of files and store what the AI found."""
    ticket_uuid = UUID(ticket_id)
    ids = [UUID(i) for i in file_ids]
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        brief = ticket.understanding_brief or {}
        rows = (
            (
                await session.execute(
                    select(FileReview).where(
                        FileReview.ticket_id == ticket_uuid, FileReview.id.in_(ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        inputs = [
            FileDiffInput(r.file_path, r.change_type.value, r.diff or "", r.diff_truncated) for r in rows
        ]
        hunks = {r.file_path: parse_hunks(r.diff) for r in rows}
        prompt = build_findings_prompt(
            title=ticket.title,
            description=ticket.description,
            why=str(brief.get("why", "")),
            expectations=[e["text"] for e in brief.get("expectations", [])],
            files=inputs,
            max_diff_bytes=settings.analysis_max_diff_bytes,
            codebase=worktree is not None,
        )

    names = ", ".join(sorted(p.rsplit("/", 1)[-1] for p in hunks))
    found, _ = await _run_stage(
        await get_agent(provider),
        ticket_uuid,
        f"reviewing {len(hunks)} file(s): {_snippet(names, 120)}",
        prompt,
        lambda raw: parse_findings(raw, hunks),
        worktree,
        stage="review",
    )
    if found is None:
        return GroupResult(completed=0, failed=len(hunks))

    if found:
        async with AsyncSessionLocal() as session:
            position = (
                await session.scalar(
                    select(func.count())
                    .select_from(ReviewFinding)
                    .where(ReviewFinding.ticket_id == ticket_uuid)
                )
                or 0
            )
            session.add_all(
                ReviewFinding(
                    ticket_id=ticket_uuid,
                    position=position + i,
                    severity=f.severity,
                    category=f.category,
                    title=f.title,
                    description=f.description,
                    suggestion=f.suggestion,
                    file_path=f.file_path,
                    start_line=f.start_line,
                    end_line=f.end_line,
                )
                for i, f in enumerate(found, start=1)
            )
            await session.commit()
    await _log(ticket_uuid, f"✓ {len(found)} finding(s) in {_snippet(names, 120)}")
    return GroupResult(completed=len(hunks), failed=0)


@activity.defn
async def finalize_findings(ticket_id: str, local_path: str | None, errors: list[str]) -> str:
    """Record the final status and drop the worktree."""
    ticket_uuid = UUID(ticket_id)
    await remove_worktree(local_path, _worktree_key(ticket_id))
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        total = await session.scalar(
            select(func.count()).select_from(ReviewFinding).where(ReviewFinding.ticket_id == ticket_uuid)
        )
        status = AnalysisStatus.PARTIAL if errors else AnalysisStatus.COMPLETED
        ticket.findings_status = status
        ticket.findings_error = errors[0] if errors else None
        session.add(
            AnalysisLog(
                ticket_id=ticket_uuid,
                message=f"Review {status.value}: {total or 0} finding(s)"
                + (f" ({len(errors)} call(s) had problems)" if errors else ""),
            )
        )
        await session.commit()
        return status.value


@activity.defn
async def mark_findings_failed(ticket_id: str, local_path: str | None, error: str) -> None:
    """Drop the worktree and record the failure unless a specific error is already stored."""
    await remove_worktree(local_path, _worktree_key(ticket_id))
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(UUID(ticket_id))
        if ticket is None:
            return
        if not (ticket.findings_status == AnalysisStatus.FAILED and ticket.findings_error):
            ticket.findings_error = error
        ticket.findings_status = AnalysisStatus.FAILED
        session.add(AnalysisLog(ticket_id=UUID(ticket_id), message=f"✗ Review failed: {error}"))
        await session.commit()
