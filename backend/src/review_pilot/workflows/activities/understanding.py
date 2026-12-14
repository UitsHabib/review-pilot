import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar
from uuid import UUID

from sqlalchemy import delete, select
from temporalio import activity
from temporalio.exceptions import ApplicationError

from review_pilot.analysis.hunks import Hunk, parse_hunks
from review_pilot.analysis.parsing import MalformedOutputError
from review_pilot.analysis.prompts import FileStat
from review_pilot.analysis.skip_rules import skip_reason
from review_pilot.analysis.understanding_parsing import (
    HunksByPath,
    parse_coverage,
    parse_file_roles,
    parse_intent,
    parse_review_path,
)
from review_pilot.analysis.understanding_prompts import (
    FileDiffInput,
    FileOverview,
    build_coverage_prompt,
    build_file_roles_prompt,
    build_intent_prompt,
    build_review_path_prompt,
)
from review_pilot.analysis.worktree import WorktreeError, create_worktree, remove_worktree
from review_pilot.core.config import settings
from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import (
    AnalysisLog,
    AnalysisStatus,
    FileReview,
    ReviewStep,
    ReviewTicketStatus,
)
from review_pilot.providers.ai.interfaces import BaseAgent
from review_pilot.repositories import (
    FileReviewRepository,
    PRCommitRepository,
    ReviewTicketRepository,
)
from review_pilot.workflows.activities.analysis import (
    _label,
    _log,
    _record_usage,
    _snippet,
    get_agent,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")
MAX_OVERVIEW_FILES = 60


@dataclass
class UnderstandingPlan:
    groups: list[list[str]]
    worktree: str | None
    note: str | None


@dataclass
class GroupResult:
    completed: int
    failed: int


def _chunk(ids: list[str], size: int) -> list[list[str]]:
    size = max(1, size)
    return [ids[i : i + size] for i in range(0, len(ids), size)]


def _call_timeout() -> int:
    return settings.understanding_timeout_seconds


async def _run_stage(
    agent: BaseAgent,
    ticket_id: UUID,
    label: str,
    prompt: str,
    parse: Callable[[str], T],
    cwd: str | None,
    stage: str = "understanding",
) -> tuple[T | None, str | None]:
    """Call the model and parse its answer; one retry on malformed output. Returns (result, error)."""
    await _log(ticket_id, f"$ {_label(agent)}: {label}")
    for attempt in (1, 2):
        try:
            response = await agent.analyze(prompt, timeout=_call_timeout(), cwd=cwd)
        except TimeoutError:
            await _log(ticket_id, f"✗ {label}: timed out")
            return None, AnalysisErrorCode.TIMEOUT.value
        except Exception:
            logger.exception("%s failed", label)
            await _log(ticket_id, f"✗ {label}: {_label(agent)} CLI error")
            return None, AnalysisErrorCode.CLI_ERROR.value
        try:
            await _record_usage(ticket_id, stage, label, response)
            result = parse(response.content)
        except MalformedOutputError as exc:
            logger.warning("Malformed output for %s (attempt %s): %s", label, attempt, exc)
            retry = ", retrying" if attempt == 1 else ""
            await _log(ticket_id, f"! {label}: malformed output{retry}: {_snippet(response.content, 200)}")
            continue
        return result, None
    await _log(ticket_id, f"✗ {label}: giving up after malformed output")
    return None, AnalysisErrorCode.MALFORMED_OUTPUT.value


def _analysable(files: list[FileReview]) -> list[FileReview]:
    return [f for f in files if skip_reason(f.file_path, f.diff) is None]


def _overviews(files: list[FileReview]) -> tuple[list[FileOverview], list[FileReview]]:
    """Most important files first, capped; returns (included overviews, files left out)."""
    ranked = sorted(files, key=lambda f: -f.risk_score)
    shown, left_out = ranked[:MAX_OVERVIEW_FILES], ranked[MAX_OVERVIEW_FILES:]
    overviews = [
        FileOverview(
            path=f.file_path,
            importance=f.importance.value,
            risk_percent=round(f.risk_score * 100),
            role=f.role or "",
            contribution=f.contribution or "",
            hunks=parse_hunks(f.diff),
        )
        for f in shown
    ]
    return overviews, left_out


def _hunks_by_path(files: list[FileReview]) -> HunksByPath:
    return {f.file_path: parse_hunks(f.diff) for f in files}


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


async def _set_failed(ticket_id: UUID, error: str) -> None:
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_id)
        if ticket is None:
            return
        ticket.understanding_status = AnalysisStatus.FAILED
        ticket.understanding_error = error
        await session.commit()


@activity.defn
async def prepare_understanding(
    ticket_id: str,
    workflow_id: str,
    local_path: str | None,
    remote: str | None,
    recheck: bool,
) -> UnderstandingPlan:
    """Mark the run started, plan file groups and create the PR worktree when a clone is given."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        ticket.understanding_status = AnalysisStatus.RUNNING
        ticket.understanding_error = None
        ticket.understanding_workflow_id = workflow_id
        pr_number = ticket.github_pr_id
        head_sha = ticket.head_sha

        files = await FileReviewRepository(session).get_all_by_ticket(ticket_uuid)
        analysable = _analysable(files)
        groups: list[list[str]] = []
        if not recheck:
            for f in analysable:
                f.role = None
                f.contribution = None
            groups = _chunk([str(f.id) for f in analysable], settings.understanding_group_size)

        changed = sum(f.additions + f.deletions for f in analysable)
        note = None
        if len(analysable) > settings.understanding_max_files or changed > settings.understanding_max_changed_lines:
            note = (
                f"This PR is over the size limit ({len(analysable)} files, {changed} changed lines); "
                "it was analysed in groups and may be less thorough."
            )

        await session.execute(delete(AnalysisLog).where(AnalysisLog.ticket_id == ticket_uuid))
        session.add(
            AnalysisLog(
                ticket_id=ticket_uuid,
                message=(
                    "$ understanding started: re-checking expectations"
                    if recheck
                    else f"$ understanding started: {len(analysable)} file(s) in {len(groups)} group(s)"
                ),
            )
        )
        await session.commit()

    worktree: str | None = None
    if local_path and remote:
        await _log(ticket_uuid, f"$ git: checking out PR #{pr_number} into a temporary worktree…")
        try:
            worktree = await create_worktree(local_path, remote, ticket_id, pr_number, head_sha)
        except WorktreeError as exc:
            await _log(ticket_uuid, f"✗ worktree: {_snippet(str(exc), 250)}")
            await remove_worktree(local_path, ticket_id)
            await _set_failed(ticket_uuid, AnalysisErrorCode.WORKTREE_FAILED.value)
            raise ApplicationError(str(exc), non_retryable=True) from exc
        await _log(ticket_uuid, "✓ worktree ready; the AI can read the codebase")
    else:
        await _log(ticket_uuid, "! no local codebase given; analysing the diff only")
    return UnderstandingPlan(groups=groups, worktree=worktree, note=note)


@activity.defn
async def understand_intent(ticket_id: str, provider: str, worktree: str | None) -> str | None:
    """Why the PR exists and what it should deliver. Returns an error code, or None on success."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        commits = await PRCommitRepository(session).get_all_by_ticket(ticket_uuid)
        files = await FileReviewRepository(session).get_all_by_ticket(ticket_uuid)
        prompt = build_intent_prompt(
            title=ticket.title,
            description=ticket.description,
            commit_messages=[c.message for c in commits],
            files=[FileStat(f.file_path, f.change_type.value, f.additions, f.deletions) for f in files],
            codebase=worktree is not None,
        )

    intent, error = await _run_stage(
        await get_agent(provider), ticket_uuid, "working out why this PR exists", prompt, parse_intent, worktree
    )
    if intent is None:
        return error or AnalysisErrorCode.UNKNOWN.value

    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        ticket.understanding_brief = {
            "why": intent.why,
            "expectations": [
                {
                    "id": f"e{i}",
                    "text": text,
                    "status": "unchecked",
                    "evidence": [],
                    "note": "",
                    "edited": False,
                }
                for i, text in enumerate(intent.expectations, start=1)
            ],
            "gaps": [],
            "assumptions": intent.assumptions,
            "coverage_note": None,
            "codebase_used": worktree is not None,
        }
        await session.commit()
    await _log(ticket_uuid, f"✓ why: {_snippet(intent.why, 250)}")
    await _log(ticket_uuid, f"✓ {len(intent.expectations)} expected behaviour(s) identified")
    return None


@activity.defn
async def understand_files(
    ticket_id: str, file_ids: list[str], provider: str, worktree: str | None
) -> GroupResult:
    """Role and contribution for one group of files, from their diffs."""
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
        prompt = build_file_roles_prompt(
            title=ticket.title,
            description=ticket.description,
            why=str(brief.get("why", "")),
            files=inputs,
            max_diff_bytes=settings.analysis_max_diff_bytes,
            codebase=worktree is not None,
        )
        allowed = {r.file_path for r in rows}

    names = ", ".join(sorted(p.rsplit("/", 1)[-1] for p in allowed))
    roles, _ = await _run_stage(
        await get_agent(provider),
        ticket_uuid,
        f"explaining {len(allowed)} file(s): {_snippet(names, 120)}",
        prompt,
        lambda raw: parse_file_roles(raw, allowed),
        worktree,
    )
    if roles is None:
        return GroupResult(completed=0, failed=len(allowed))

    by_path = {r.path: r for r in roles}
    async with AsyncSessionLocal() as session:
        for row in (
            (
                await session.execute(
                    select(FileReview).where(
                        FileReview.ticket_id == ticket_uuid, FileReview.id.in_(ids)
                    )
                )
            )
            .scalars()
            .all()
        ):
            found = by_path.get(row.file_path)
            if found:
                row.role, row.contribution = found.role, found.contribution
        await session.commit()
    await _log(ticket_uuid, f"✓ explained {len(by_path)} of {len(allowed)} file(s)")
    return GroupResult(completed=len(by_path), failed=len(allowed) - len(by_path))


@activity.defn
async def understand_coverage(ticket_id: str, provider: str, worktree: str | None) -> str | None:
    """Check each expected behaviour against the change. Returns an error code, or None."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        brief = dict(ticket.understanding_brief or {})
        expectations = list(brief.get("expectations", []))
        files = _analysable(await FileReviewRepository(session).get_all_by_ticket(ticket_uuid))
        overviews, left_out = _overviews(files)
        prompt = build_coverage_prompt(
            title=ticket.title,
            why=str(brief.get("why", "")),
            expectations=[(e["id"], e["text"]) for e in expectations],
            files=overviews,
            codebase=worktree is not None,
        )
        hunks = _hunks_by_path(files)
        title = ticket.title  # noqa: F841

    if not expectations:
        return AnalysisErrorCode.UNKNOWN.value
    ids = {e["id"] for e in expectations}
    coverage, error = await _run_stage(
        await get_agent(provider),
        ticket_uuid,
        "checking the change against the expected behaviour",
        prompt,
        lambda raw: parse_coverage(raw, ids, hunks),
        worktree,
    )
    if coverage is None:
        return error or AnalysisErrorCode.UNKNOWN.value

    results = {item.id: item for item in coverage.items}
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        brief = dict(ticket.understanding_brief or {})
        updated: list[dict[str, Any]] = []
        for exp in brief.get("expectations", []):
            item = results.get(exp["id"])
            if item is not None:
                exp = {
                    **exp,
                    "status": item.status,
                    "note": item.note,
                    "evidence": [
                        {
                            "file_path": e.file_path,
                            "start_line": e.start_line,
                            "end_line": e.end_line,
                            "note": e.note,
                        }
                        for e in item.evidence
                    ],
                }
            updated.append(exp)
        brief["expectations"] = updated
        brief["gaps"] = coverage.gaps
        brief["assumptions"] = _unique(list(brief.get("assumptions", [])) + coverage.assumptions)
        ticket.understanding_brief = brief
        await session.commit()
    for item in coverage.items:
        await _log(ticket_uuid, f"✓ {item.id}: {item.status} — {_snippet(item.note, 160)}")
    if left_out:
        await _log(ticket_uuid, f"! {len(left_out)} lower-priority file(s) were not included in the check")
    return None


@activity.defn
async def plan_review_path(ticket_id: str, provider: str, worktree: str | None) -> str | None:
    """Ordered reading steps with the hunks to focus on. Returns an error code, or None."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        brief = ticket.understanding_brief or {}
        files = _analysable(await FileReviewRepository(session).get_all_by_ticket(ticket_uuid))
        overviews, left_out = _overviews(files)
        prompt = build_review_path_prompt(
            title=ticket.title,
            why=str(brief.get("why", "")),
            expectations=[e["text"] for e in brief.get("expectations", [])],
            files=overviews,
            codebase=worktree is not None,
        )
        hunks = _hunks_by_path(files)

    steps, error = await _run_stage(
        await get_agent(provider),
        ticket_uuid,
        "planning the review order",
        prompt,
        lambda raw: parse_review_path(raw, {o.path: o.hunks for o in overviews}),
        worktree,
    )
    if steps is None:
        return error or AnalysisErrorCode.UNKNOWN.value

    covered = {s.file_path for s in steps}
    rows: list[ReviewStep] = []
    for position, step in enumerate(steps, start=1):
        rows.append(
            ReviewStep(
                ticket_id=ticket_uuid,
                position=position,
                title=step.title,
                reason=step.reason,
                file_path=step.file_path,
                ranges=[{"start_line": a, "end_line": b} for a, b in step.ranges],
                note=step.note,
            )
        )
    remaining = [f for f in sorted(files, key=lambda f: -f.risk_score) if f.file_path not in covered]
    for position, f in enumerate(remaining, start=len(rows) + 1):
        hs: list[Hunk] = hunks.get(f.file_path, [])[:3]
        rows.append(
            ReviewStep(
                ticket_id=ticket_uuid,
                position=position,
                title=f"Also changed: {f.file_path.rsplit('/', 1)[-1]}",
                reason="Not prioritised by the AI; lower priority.",
                file_path=f.file_path,
                ranges=[{"start_line": h.start_line, "end_line": h.end_line} for h in hs],
                note="",
            )
        )

    async with AsyncSessionLocal() as session:
        await session.execute(delete(ReviewStep).where(ReviewStep.ticket_id == ticket_uuid))
        session.add_all(rows)
        await session.commit()
    await _log(ticket_uuid, f"✓ review path: {len(steps)} prioritised step(s), {len(remaining)} more file(s) appended")
    return None


@activity.defn
async def finalize_understanding(
    ticket_id: str, local_path: str | None, errors: list[str], note: str | None
) -> str:
    """Record the final status, drop the worktree and move the ticket to `reviewing`."""
    ticket_uuid = UUID(ticket_id)
    await remove_worktree(local_path, ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        status = AnalysisStatus.PARTIAL if errors else AnalysisStatus.COMPLETED
        ticket.understanding_status = status
        ticket.understanding_error = errors[0] if errors else None
        if note and ticket.understanding_brief:
            ticket.understanding_brief = {**ticket.understanding_brief, "coverage_note": note}
        if ticket.status in (ReviewTicketStatus.NOT_STARTED, ReviewTicketStatus.UNDERSTANDING):
            ticket.status = ReviewTicketStatus.REVIEWING
        session.add(
            AnalysisLog(
                ticket_id=ticket_uuid,
                message=f"Understanding {status.value}"
                + (f" ({len(errors)} step(s) had problems)" if errors else ""),
            )
        )
        await session.commit()
        return status.value


@activity.defn
async def mark_understanding_failed(ticket_id: str, local_path: str | None, error: str) -> None:
    """Drop the worktree and record the failure unless a specific error is already stored."""
    await remove_worktree(local_path, ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(UUID(ticket_id))
        if ticket is None:
            return
        if not (
            ticket.understanding_status == AnalysisStatus.FAILED and ticket.understanding_error
        ):
            ticket.understanding_error = error
        ticket.understanding_status = AnalysisStatus.FAILED
        session.add(AnalysisLog(ticket_id=UUID(ticket_id), message=f"✗ Understanding failed: {error}"))
        await session.commit()
