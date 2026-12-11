import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, select
from temporalio import activity

from review_pilot.analysis.parsing import (
    FileAnalysis,
    MalformedOutputError,
    parse_file_analysis,
    parse_pr_summary,
)
from review_pilot.analysis.prompts import FileStat, build_file_prompt, build_summary_prompt
from review_pilot.analysis.skip_rules import skip_reason
from review_pilot.core.config import settings
from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import (
    AIUsage,
    AnalysisLog,
    AnalysisStatus,
    FileAnalysisStatus,
    FileImportance,
    FileReview,
    ReviewTicketStatus,
)
from review_pilot.providers.ai import ClaudeAIAgent, CopilotAIAgent
from review_pilot.providers.ai.interfaces import AnalysisResult, BaseAgent
from review_pilot.repositories import (
    FileReviewRepository,
    PRCommitRepository,
    ReviewTicketRepository,
)

logger = logging.getLogger(__name__)


@dataclass
class AnalysisPlan:
    batches: list[list[str]]
    total: int
    skipped: int
    summary_needed: bool


@dataclass
class BatchResult:
    completed: int
    failed: int


MAX_LOG_CHARS = 2000
LogFn = Callable[[str], Awaitable[None]]


async def _log(ticket_id: UUID, message: str) -> None:
    """Append a line to the live analysis output; never lets logging break the analysis."""
    try:
        async with AsyncSessionLocal() as session:
            session.add(AnalysisLog(ticket_id=ticket_id, message=message[:MAX_LOG_CHARS]))
            await session.commit()
    except Exception:
        logger.warning("Could not write analysis log line", exc_info=True)


def _label(agent: BaseAgent) -> str:
    return "copilot" if isinstance(agent, CopilotAIAgent) else "claude"


async def _record_usage(
    ticket_id: UUID, stage: str, label: str | None, result: AnalysisResult
) -> None:
    """Store the usage of one CLI call; never lets bookkeeping break the analysis."""
    usage = result.usage
    if usage is None:
        return
    try:
        async with AsyncSessionLocal() as session:
            session.add(
                AIUsage(
                    ticket_id=ticket_id,
                    stage=stage,
                    label=label[:512] if label else None,
                    provider=usage.cli,
                    model=usage.model[:64] if usage.model else None,
                    cost_usd=usage.cost_usd,
                    aic=usage.aic,
                    premium_requests=usage.premium_requests,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    cache_read_tokens=usage.cache_read_tokens,
                    cache_write_tokens=usage.cache_write_tokens,
                    source=usage.source,
                )
            )
            await session.commit()
    except Exception:
        logger.warning("Could not record AI usage", exc_info=True)


def _snippet(text: str, limit: int = 300) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def get_agent(provider: str = "claude") -> BaseAgent:
    return CopilotAIAgent() if provider == "copilot" else ClaudeAIAgent()


def _chunk(ids: list[str], size: int) -> list[list[str]]:
    size = max(1, size)
    return [ids[i : i + size] for i in range(0, len(ids), size)]


@activity.defn
async def prepare_analysis(ticket_id: str, workflow_id: str, failed_only: bool) -> AnalysisPlan:
    """Mark analysis running, apply skip rules and plan the batches of files to analyse.

    Safe to re-run: file state is reset rather than appended to.
    """
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        ticket.analysis_status = AnalysisStatus.RUNNING
        ticket.analysis_error = None
        ticket.analysis_workflow_id = workflow_id

        files = await FileReviewRepository(session).get_all_by_ticket(ticket_uuid)
        pending: list[str] = []
        skipped = 0
        for file in files:
            reason = skip_reason(file.file_path, file.diff)
            if reason is not None:
                file.analysis_status = FileAnalysisStatus.SKIPPED
                file.importance = FileImportance.LOW
                file.risk_score = 0.0
                file.rationale = reason
                file.analysis_error = None
                skipped += 1
            elif failed_only and file.analysis_status == FileAnalysisStatus.COMPLETED:
                continue
            else:
                file.analysis_status = FileAnalysisStatus.PENDING
                file.analysis_error = None
                pending.append(str(file.id))

        plan = AnalysisPlan(
            batches=_chunk(pending, settings.analysis_batch_size),
            total=len(files),
            skipped=skipped,
            summary_needed=not failed_only or not ticket.analysis_summary,
        )
        await session.execute(delete(AnalysisLog).where(AnalysisLog.ticket_id == ticket_uuid))
        session.add(
            AnalysisLog(
                ticket_id=ticket_uuid,
                message=(
                    f"$ analysis started: {len(pending)} file(s) to analyse, "
                    f"{skipped} skipped, {len(plan.batches)} batch(es)"
                ),
            )
        )
        await session.commit()
        return plan


@activity.defn
async def analyze_pr_summary(ticket_id: str, provider: str = "claude") -> bool:
    """Generate and store the business summary. Returns False if it could not be produced."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        commits = await PRCommitRepository(session).get_all_by_ticket(ticket_uuid)
        files = await FileReviewRepository(session).get_all_by_ticket(ticket_uuid)
        prompt = build_summary_prompt(
            title=ticket.title,
            description=ticket.description,
            commit_messages=[c.message for c in commits],
            files=[
                FileStat(f.file_path, f.change_type.value, f.additions, f.deletions)
                for f in files
            ],
        )

    agent = get_agent(provider)
    await _log(ticket_uuid, f"$ {provider}: summarising the pull request…")
    for _ in range(2):
        try:
            result = await agent.analyze(prompt, timeout=settings.analysis_timeout_seconds)
            await _record_usage(ticket_uuid, "summary", "PR summary", result)
            summary = parse_pr_summary(result.content)
        except MalformedOutputError:
            logger.warning("Malformed PR summary output for ticket %s", ticket_id)
            await _log(ticket_uuid, "! summary: output was not valid JSON, retrying")
            continue
        except Exception:
            logger.exception("PR summary failed for ticket %s", ticket_id)
            await _log(ticket_uuid, f"✗ summary: {provider} call failed")
            return False
        async with AsyncSessionLocal() as session:
            ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
            if ticket is None:
                raise ValueError(f"Review ticket {ticket_id} not found")
            ticket.analysis_summary = summary.summary
            ticket.analysis_areas = summary.areas
            await session.commit()
        await _log(ticket_uuid, f"✓ summary: {_snippet(summary.summary)}")
        return True
    await _log(ticket_uuid, "✗ summary: could not be generated")
    return False


async def _analyze_one(
    agent: BaseAgent,
    prompt: str,
    path: str,
    log: LogFn,
    ticket_id: UUID | None = None,
) -> tuple[FileAnalysis | None, str | None]:
    """Call the model; retry once on malformed output. Returns (result, error_code)."""
    await log(f"$ {_label(agent)}: analysing {path}")
    for attempt in (1, 2):
        try:
            response = await agent.analyze(prompt, timeout=settings.analysis_timeout_seconds)
        except TimeoutError:
            await log(f"✗ {path}: timed out")
            return None, AnalysisErrorCode.TIMEOUT.value
        except Exception:
            logger.exception("Claude call failed")
            await log(f"✗ {path}: {_label(agent)} CLI error")
            return None, AnalysisErrorCode.CLI_ERROR.value
        if ticket_id is not None:
            await _record_usage(ticket_id, "file", path, response)
        try:
            result = parse_file_analysis(response.content)
        except MalformedOutputError as exc:
            logger.warning("Malformed file analysis output (attempt %s): %s", attempt, exc)
            retry = ", retrying" if attempt == 1 else ""
            await log(f"! {path}: malformed output{retry}: {_snippet(response.content, 200)}")
            continue
        await log(
            f"✓ {path}: {result.importance.value}, risk {round(result.risk_score * 100)}%"
            f" — {_snippet(result.rationale, 200)}"
        )
        return result, None
    await log(f"✗ {path}: giving up after malformed output")
    return None, AnalysisErrorCode.MALFORMED_OUTPUT.value


@activity.defn
async def analyze_file_batch(
    ticket_id: str, file_ids: list[str], provider: str = "claude"
) -> BatchResult:
    """Analyse one batch of files with bounded concurrency and write results to the database.

    Only files still pending are processed, so retries do not redo finished work.
    """
    ticket_uuid = UUID(ticket_id)
    ids = [UUID(i) for i in file_ids]
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        commits = await PRCommitRepository(session).get_all_by_ticket(ticket_uuid)
        rows = (
            (
                await session.execute(
                    select(FileReview).where(
                        FileReview.ticket_id == ticket_uuid,
                        FileReview.id.in_(ids),
                        FileReview.analysis_status == FileAnalysisStatus.PENDING,
                    )
                )
            )
            .scalars()
            .all()
        )
        commit_messages = [c.message for c in commits]
        paths = {row.id: row.file_path for row in rows}
        prompts = {
            row.id: build_file_prompt(
                title=ticket.title,
                description=ticket.description,
                commit_messages=commit_messages,
                file_path=row.file_path,
                change_type=row.change_type.value,
                diff=row.diff or "",
                diff_truncated=row.diff_truncated,
                max_diff_bytes=settings.analysis_max_diff_bytes,
            )
            for row in rows
        }

    agent = get_agent(provider)
    semaphore = asyncio.Semaphore(max(1, settings.analysis_concurrency))

    async def log(message: str) -> None:
        await _log(ticket_uuid, message)

    async def run(key: UUID) -> tuple[FileAnalysis | None, str | None]:
        async with semaphore:
            return await _analyze_one(agent, prompts[key], paths[key], log, ticket_uuid)

    keys = list(prompts)
    outcomes = await asyncio.gather(*(run(k) for k in keys))

    completed = failed = 0
    async with AsyncSessionLocal() as session:
        for key, (analysis, error) in zip(keys, outcomes):
            file = await session.get(FileReview, key)
            if file is None:
                continue
            if analysis is None:
                file.analysis_status = FileAnalysisStatus.FAILED
                file.analysis_error = error
                failed += 1
                logger.warning("Analysis failed for %s: %s", file.file_path, error)
            else:
                file.analysis_status = FileAnalysisStatus.COMPLETED
                file.analysis_error = None
                file.importance = analysis.importance
                file.risk_score = analysis.risk_score
                file.rationale = analysis.rationale
                completed += 1
        await session.commit()
    return BatchResult(completed=completed, failed=failed)


@activity.defn
async def finalize_analysis(ticket_id: str, summary_ok: bool) -> str:
    """Compute the final analysis status and move the ticket to `reviewing`."""
    ticket_uuid = UUID(ticket_id)
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(ticket_uuid)
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        files = await FileReviewRepository(session).get_all_by_ticket(ticket_uuid)

        for file in files:
            if file.analysis_status == FileAnalysisStatus.PENDING:
                file.analysis_status = FileAnalysisStatus.FAILED
                file.analysis_error = AnalysisErrorCode.UNKNOWN.value

        analysable = [f for f in files if f.analysis_status != FileAnalysisStatus.SKIPPED]
        failed = [f for f in analysable if f.analysis_status == FileAnalysisStatus.FAILED]

        if analysable and len(failed) == len(analysable):
            status, error = AnalysisStatus.FAILED, failed[0].analysis_error
        elif failed:
            status, error = AnalysisStatus.PARTIAL, failed[0].analysis_error
        elif not summary_ok:
            status, error = AnalysisStatus.PARTIAL, AnalysisErrorCode.SUMMARY_FAILED.value
        else:
            status, error = AnalysisStatus.COMPLETED, None

        ticket.analysis_status = status
        ticket.analysis_error = error
        if status != AnalysisStatus.FAILED and ticket.status in (
            ReviewTicketStatus.NOT_STARTED,
            ReviewTicketStatus.UNDERSTANDING,
        ):
            ticket.status = ReviewTicketStatus.REVIEWING
        await session.commit()
        message = f"Analysis {status.value}: {len(analysable) - len(failed)} of {len(analysable)} file(s) analysed"
        session.add(AnalysisLog(ticket_id=ticket_uuid, message=message))
        await session.commit()
        return status.value


@activity.defn
async def mark_analysis_failed(ticket_id: str, error: str) -> None:
    async with AsyncSessionLocal() as session:
        ticket = await ReviewTicketRepository(session).get_by_id(UUID(ticket_id))
        if ticket is None:
            raise ValueError(f"Review ticket {ticket_id} not found")
        ticket.analysis_status = AnalysisStatus.FAILED
        ticket.analysis_error = error
        await session.commit()
