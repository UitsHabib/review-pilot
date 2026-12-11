import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from review_pilot.core.config import settings
    from review_pilot.core.exceptions import AnalysisErrorCode
    from review_pilot.workflows.activities.findings import (
        finalize_findings,
        mark_findings_failed,
        prepare_findings,
        review_files,
    )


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


@workflow.defn
class FindingsWorkflow:
    @workflow.run
    async def run(self, params: FindingsInput) -> FindingsResult:
        """Find bugs, gaps and edge cases in a PR, one AI call per file or per group of files.

        AI output never passes through workflow history; activities only return counts or codes.
        """
        short = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=10),
            maximum_attempts=3,
        )
        once = RetryPolicy(maximum_attempts=1)
        call = settings.understanding_timeout_seconds
        tid = params.ticket_id
        errors: list[str] = []

        try:
            plan = await workflow.execute_activity(
                prepare_findings,
                args=[
                    tid,
                    workflow.info().workflow_id,
                    params.local_path,
                    params.remote,
                    params.mode,
                ],
                start_to_close_timeout=timedelta(seconds=300),
                retry_policy=once,
            )
            for group in plan.groups:
                try:
                    result = await workflow.execute_activity(
                        review_files,
                        args=[tid, group, params.provider, plan.worktree],
                        start_to_close_timeout=timedelta(seconds=call * len(group) * 2 + 60),
                        retry_policy=once,
                    )
                    if result.failed:
                        errors.append(AnalysisErrorCode.MALFORMED_OUTPUT.value)
                except ActivityError:
                    errors.append(AnalysisErrorCode.UNKNOWN.value)

            status = await workflow.execute_activity(
                finalize_findings,
                args=[tid, params.local_path, errors],
                start_to_close_timeout=timedelta(seconds=120),
                retry_policy=short,
            )
        except (ActivityError, asyncio.CancelledError, TimeoutError):
            try:
                await asyncio.shield(
                    workflow.execute_activity(
                        mark_findings_failed,
                        args=[tid, params.local_path, AnalysisErrorCode.UNKNOWN.value],
                        start_to_close_timeout=timedelta(seconds=60),
                        retry_policy=short,
                    )
                )
            except Exception:
                workflow.logger.exception("Failed to record review failure for %s", tid)
            raise
        return FindingsResult(status=status)
