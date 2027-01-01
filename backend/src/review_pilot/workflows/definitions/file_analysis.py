import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.workflows.activities import (
    analyze_file_batch,
    analyze_pr_summary,
    finalize_analysis,
    mark_analysis_failed,
    prepare_analysis,
)
from review_pilot.workflows.retry import call

logger = logging.getLogger(__name__)


@dataclass
class FileAnalysisInput:
    ticket_id: str
    failed_only: bool = False
    provider: str = "claude"


@dataclass
class FileAnalysisResult:
    status: str
    analyzed: int
    failed: int
    skipped: int


async def run_file_analysis(
    params: FileAnalysisInput, workflow_id: str
) -> FileAnalysisResult:
    """Summarise the PR and score every changed file, in bounded batches."""
    short: dict[str, Any] = {"attempts": 3, "max_interval": 10.0}
    batch_policy: dict[str, Any] = {"attempts": 2, "initial": 2.0, "max_interval": 30.0}

    try:
        plan = await call(
            prepare_analysis, params.ticket_id, workflow_id, params.failed_only, **short
        )

        summary_ok = True
        if plan.summary_needed:
            try:
                summary_ok = await call(
                    analyze_pr_summary, params.ticket_id, params.provider, **batch_policy
                )
            except Exception:
                summary_ok = False

        analyzed = failed = 0
        for batch in plan.batches:
            try:
                result = await call(
                    analyze_file_batch, params.ticket_id, batch, params.provider, **batch_policy
                )
                analyzed += result.completed
                failed += result.failed
            except Exception:
                failed += len(batch)
                logger.exception("Analysis batch failed for %s", params.ticket_id)

        status = await call(finalize_analysis, params.ticket_id, summary_ok, **short)
    except (Exception, asyncio.CancelledError):
        try:
            await asyncio.shield(
                call(
                    mark_analysis_failed,
                    params.ticket_id,
                    AnalysisErrorCode.UNKNOWN.value,
                    **short,
                )
            )
        except Exception:
            logger.exception("Failed to record analysis failure for ticket %s", params.ticket_id)
        raise

    return FileAnalysisResult(
        status=status, analyzed=analyzed, failed=failed, skipped=plan.skipped
    )
