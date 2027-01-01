import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.workflows.activities.findings import (
    finalize_findings,
    mark_findings_failed,
    prepare_findings,
    review_files,
)
from review_pilot.workflows.retry import call

logger = logging.getLogger(__name__)


@dataclass
class FindingsInput:
    ticket_id: str
    provider: str = "claude"
    local_path: str | None = None
    remote: str | None = None
    mode: str = "grouped"


@dataclass
class FindingsResult:
    status: str


async def run_findings(params: FindingsInput, workflow_id: str) -> FindingsResult:
    """Find bugs, gaps and edge cases in a PR, one AI call per file or per group of files."""
    short: dict[str, Any] = {"attempts": 3, "max_interval": 10.0}
    once: dict[str, Any] = {"attempts": 1}
    tid = params.ticket_id
    errors: list[str] = []

    try:
        plan = await call(
            prepare_findings,
            tid,
            workflow_id,
            params.local_path,
            params.remote,
            params.mode,
            **once,
        )
        for group in plan.groups:
            try:
                result = await call(
                    review_files, tid, group, params.provider, plan.worktree, **once
                )
                if result.failed:
                    errors.append(AnalysisErrorCode.MALFORMED_OUTPUT.value)
            except Exception:
                errors.append(AnalysisErrorCode.UNKNOWN.value)

        status = await call(
            finalize_findings, tid, params.local_path, errors, **short
        )
    except (Exception, asyncio.CancelledError):
        try:
            await asyncio.shield(
                call(
                    mark_findings_failed,
                    tid,
                    params.local_path,
                    AnalysisErrorCode.UNKNOWN.value,
                    **short,
                )
            )
        except Exception:
            logger.exception("Failed to record review failure for %s", tid)
        raise
    return FindingsResult(status=status)
