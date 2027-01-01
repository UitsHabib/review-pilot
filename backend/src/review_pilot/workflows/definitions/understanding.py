import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.workflows.activities.understanding import (
    finalize_understanding,
    mark_understanding_failed,
    plan_review_path,
    prepare_understanding,
    understand_coverage,
    understand_files,
    understand_intent,
)
from review_pilot.workflows.retry import call

logger = logging.getLogger(__name__)


@dataclass
class UnderstandingInput:
    ticket_id: str
    provider: str = "claude"
    local_path: str | None = None
    remote: str | None = None
    recheck: bool = False


@dataclass
class UnderstandingResult:
    status: str


async def run_understanding(
    params: UnderstandingInput, workflow_id: str
) -> UnderstandingResult:
    """Brief, per-file roles, coverage and a review path for one PR."""
    short: dict[str, Any] = {"attempts": 3, "max_interval": 10.0}
    once: dict[str, Any] = {"attempts": 1}
    tid, provider = params.ticket_id, params.provider
    errors: list[str] = []

    try:
        plan = await call(
            prepare_understanding,
            tid,
            workflow_id,
            params.local_path,
            params.remote,
            params.recheck,
            **once,
        )
        worktree = plan.worktree

        async def stage(activity: Callable[..., Coroutine[Any, Any, str | None]], *args: object) -> str | None:
            try:
                return await call(activity, *args, **once)
            except Exception:
                logger.exception("Understanding stage failed for %s", tid)
                return AnalysisErrorCode.UNKNOWN.value

        if not params.recheck:
            error = await stage(understand_intent, tid, provider, worktree)
            if error:
                await call(
                    mark_understanding_failed,
                    tid,
                    params.local_path,
                    error,
                    **short,
                )
                return UnderstandingResult(status="failed")
            for group in plan.groups:
                try:
                    result = await call(
                        understand_files, tid, group, provider, worktree, **once
                    )
                    if result.failed:
                        errors.append(AnalysisErrorCode.MALFORMED_OUTPUT.value)
                except Exception:
                    errors.append(AnalysisErrorCode.UNKNOWN.value)

        activities: tuple[Callable[..., Coroutine[Any, Any, str | None]], ...] = (
            (understand_coverage,)
            if params.recheck
            else (understand_coverage, plan_review_path)
        )
        for activity in activities:
            error = await stage(activity, tid, provider, worktree)
            if error:
                errors.append(error)

        status = await call(
            finalize_understanding,
            tid,
            params.local_path,
            errors,
            plan.note,
            **short,
        )
    except (Exception, asyncio.CancelledError):
        try:
            await asyncio.shield(
                call(
                    mark_understanding_failed,
                    tid,
                    params.local_path,
                    AnalysisErrorCode.UNKNOWN.value,
                    **short,
                )
            )
        except Exception:
            logger.exception("Failed to record understanding failure for %s", tid)
        raise
    return UnderstandingResult(status=status)
