import asyncio
from dataclasses import dataclass
from datetime import timedelta
from math import ceil

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from review_pilot.core.config import settings
    from review_pilot.core.exceptions import AnalysisErrorCode
    from review_pilot.workflows.activities import (
        analyze_file_batch,
        analyze_pr_summary,
        finalize_analysis,
        mark_analysis_failed,
        prepare_analysis,
    )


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


@workflow.defn
class FileAnalysisWorkflow:
    @workflow.run
    async def run(self, params: FileAnalysisInput) -> FileAnalysisResult:
        """Summarise the PR and score every changed file, in bounded batches.

        AI output never passes through workflow history; activities only return counts.
        """
        workflow_id = workflow.info().workflow_id
        short = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=10),
            maximum_attempts=3,
        )
        batch_policy = RetryPolicy(
            initial_interval=timedelta(seconds=2),
            maximum_interval=timedelta(seconds=30),
            maximum_attempts=2,
        )
        call_timeout = settings.analysis_timeout_seconds
        waves = ceil(settings.analysis_batch_size / max(1, settings.analysis_concurrency))
        batch_timeout = timedelta(seconds=waves * call_timeout * 2 + 60)
        summary_timeout = timedelta(seconds=call_timeout * 2 + 60)

        try:
            plan = await workflow.execute_activity(
                prepare_analysis,
                args=[params.ticket_id, workflow_id, params.failed_only],
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=short,
            )

            summary_ok = True
            if plan.summary_needed:
                try:
                    summary_ok = await workflow.execute_activity(
                        analyze_pr_summary,
                        args=[params.ticket_id, params.provider],
                        start_to_close_timeout=summary_timeout,
                        retry_policy=batch_policy,
                    )
                except ActivityError:
                    summary_ok = False

            analyzed = failed = 0
            for batch in plan.batches:
                try:
                    result = await workflow.execute_activity(
                        analyze_file_batch,
                        args=[params.ticket_id, batch, params.provider],
                        start_to_close_timeout=batch_timeout,
                        retry_policy=batch_policy,
                    )
                    analyzed += result.completed
                    failed += result.failed
                except ActivityError:
                    failed += len(batch)
                    workflow.logger.exception("Analysis batch failed for %s", params.ticket_id)

            status = await workflow.execute_activity(
                finalize_analysis,
                args=[params.ticket_id, summary_ok],
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=short,
            )
        except (ActivityError, asyncio.CancelledError, TimeoutError):
            try:
                await asyncio.shield(
                    workflow.execute_activity(
                        mark_analysis_failed,
                        args=[params.ticket_id, AnalysisErrorCode.UNKNOWN.value],
                        start_to_close_timeout=timedelta(seconds=30),
                        retry_policy=short,
                    )
                )
            except Exception:
                workflow.logger.exception(
                    "Failed to record analysis failure for ticket %s", params.ticket_id
                )
            raise

        return FileAnalysisResult(
            status=status, analyzed=analyzed, failed=failed, skipped=plan.skipped
        )
