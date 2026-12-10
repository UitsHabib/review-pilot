import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from review_pilot.core.config import settings
    from review_pilot.core.exceptions import (
        NON_RETRYABLE_INGESTION_CODES,
        IngestionErrorCode,
    )
    from review_pilot.workflows.activities import (
        fetch_pr_metadata,
        persist_files,
        persist_metadata,
        update_status,
    )

_KNOWN_CODES = {code.value for code in IngestionErrorCode}


@dataclass
class PRAnalysisInput:
    ticket_id: str
    pr_url: str


@dataclass
class PRAnalysisResult:
    pr_url: str
    title: str
    author: str
    pr_number: int
    repository: str
    files_count: int
    commits_count: int


def _failure_code(exc: BaseException) -> str:
    if isinstance(exc, ActivityError) and isinstance(exc.cause, ApplicationError):
        cause_type = exc.cause.type
        if cause_type in _KNOWN_CODES:
            return cause_type
    if isinstance(exc, TimeoutError):
        return IngestionErrorCode.TIMEOUT.value
    return IngestionErrorCode.UNKNOWN.value


@workflow.defn
class PRAnalysisWorkflow:
    @workflow.run
    async def run(self, params: PRAnalysisInput) -> PRAnalysisResult:
        """Ingest a GitHub PR into the database."""
        info = workflow.info()
        workflow_id = info.workflow_id
        run_id = info.run_id

        activity_timeout = timedelta(seconds=settings.gh_timeout_seconds * 2 + 30)
        retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(minutes=1),
            maximum_attempts=3,
            non_retryable_error_types=NON_RETRYABLE_INGESTION_CODES,
        )
        status_retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=10),
            maximum_attempts=3,
        )

        try:
            await workflow.execute_activity(
                update_status,
                args=[params.ticket_id, workflow_id, run_id, "running", None],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=status_retry_policy,
            )
            metadata = await workflow.execute_activity(
                fetch_pr_metadata,
                params.pr_url,
                start_to_close_timeout=activity_timeout,
                retry_policy=retry_policy,
            )
            await workflow.execute_activity(
                persist_metadata,
                args=[params.ticket_id, metadata],
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=retry_policy,
            )
            files = await workflow.execute_activity(
                persist_files,
                args=[params.ticket_id, params.pr_url],
                start_to_close_timeout=activity_timeout,
                retry_policy=retry_policy,
            )
            await workflow.execute_activity(
                update_status,
                args=[params.ticket_id, workflow_id, run_id, "completed", None],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=status_retry_policy,
            )
        except (ActivityError, asyncio.CancelledError, TimeoutError) as exc:
            code = _failure_code(exc)
            try:
                await asyncio.shield(
                    workflow.execute_activity(
                        update_status,
                        args=[params.ticket_id, workflow_id, run_id, "failed", code],
                        start_to_close_timeout=timedelta(seconds=30),
                        retry_policy=status_retry_policy,
                    )
                )
            except Exception:
                workflow.logger.exception(
                    "Failed to record ingestion failure for ticket %s", params.ticket_id
                )
            raise

        return PRAnalysisResult(
            pr_url=params.pr_url,
            title=metadata.title,
            author=metadata.author,
            pr_number=metadata.pr_number,
            repository=metadata.repository,
            files_count=files.created + files.updated,
            commits_count=len(metadata.commits),
        )
