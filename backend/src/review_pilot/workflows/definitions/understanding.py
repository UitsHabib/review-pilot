import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from review_pilot.core.config import settings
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


@workflow.defn
class UnderstandingWorkflow:
    @workflow.run
    async def run(self, params: UnderstandingInput) -> UnderstandingResult:
        """Brief, per-file roles, coverage and a review path for one PR.

        AI output never passes through workflow history; activities only return counts or codes.
        """
        short = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=10),
            maximum_attempts=3,
        )
        once = RetryPolicy(maximum_attempts=1)
        call = settings.understanding_timeout_seconds
        stage_timeout = timedelta(seconds=call * 2 + 60)
        group_timeout = timedelta(seconds=call * settings.understanding_group_size * 2 + 60)
        setup_timeout = timedelta(seconds=300)
        tid, provider = params.ticket_id, params.provider
        errors: list[str] = []

        try:
            plan = await workflow.execute_activity(
                prepare_understanding,
                args=[
                    tid,
                    workflow.info().workflow_id,
                    params.local_path,
                    params.remote,
                    params.recheck,
                ],
                start_to_close_timeout=setup_timeout,
                retry_policy=once,
            )
            worktree = plan.worktree

            async def stage(activity, *args, timeout=stage_timeout) -> str | None:  # type: ignore[no-untyped-def]
                try:
                    result: str | None = await workflow.execute_activity(
                        activity,
                        args=list(args),
                        start_to_close_timeout=timeout,
                        retry_policy=once,
                    )
                    return result
                except ActivityError:
                    workflow.logger.exception("Understanding stage failed for %s", tid)
                    return AnalysisErrorCode.UNKNOWN.value

            if not params.recheck:
                error = await stage(understand_intent, tid, provider, worktree)
                if error:
                    await workflow.execute_activity(
                        mark_understanding_failed,
                        args=[tid, params.local_path, error],
                        start_to_close_timeout=timedelta(seconds=60),
                        retry_policy=short,
                    )
                    return UnderstandingResult(status="failed")
                for group in plan.groups:
                    try:
                        result = await workflow.execute_activity(
                            understand_files,
                            args=[tid, group, provider, worktree],
                            start_to_close_timeout=group_timeout,
                            retry_policy=once,
                        )
                        if result.failed:
                            errors.append(AnalysisErrorCode.MALFORMED_OUTPUT.value)
                    except ActivityError:
                        errors.append(AnalysisErrorCode.UNKNOWN.value)

            for activity in (understand_coverage,) + (() if params.recheck else (plan_review_path,)):
                error = await stage(activity, tid, provider, worktree)
                if error:
                    errors.append(error)

            status = await workflow.execute_activity(
                finalize_understanding,
                args=[tid, params.local_path, errors, plan.note],
                start_to_close_timeout=timedelta(seconds=120),
                retry_policy=short,
            )
        except (ActivityError, asyncio.CancelledError, TimeoutError):
            try:
                await asyncio.shield(
                    workflow.execute_activity(
                        mark_understanding_failed,
                        args=[tid, params.local_path, AnalysisErrorCode.UNKNOWN.value],
                        start_to_close_timeout=timedelta(seconds=60),
                        retry_policy=short,
                    )
                )
            except Exception:
                workflow.logger.exception("Failed to record understanding failure for %s", tid)
            raise
        return UnderstandingResult(status=status)
