import uuid
from datetime import timedelta
from typing import Any

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from review_pilot.workflows.activities import (
    GitHubPRMetadata,
    PersistFilesResult,
    PRCommitData,
)
from review_pilot.workflows.sandbox import create_workflow_runner
from review_pilot.workflows.definitions import (
    PRAnalysisInput,
    PRAnalysisResult,
    PRAnalysisWorkflow,
)

TICKET_ID = str(uuid.uuid4())
PR_URL = "https://github.com/owner/repo/pull/1"


class Recorder:
    def __init__(self, fetch_error: Exception | None = None) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.fetch_error = fetch_error

    def activities(self) -> list[Any]:
        recorder = self

        @activity.defn(name="update_status")
        async def update_status(
            ticket_id: str, workflow_id: str, run_id: str, status: str, error: str | None
        ) -> None:
            recorder.calls.append(("update_status", (status, error)))

        @activity.defn(name="fetch_pr_metadata")
        async def fetch_pr_metadata(pr_url: str) -> GitHubPRMetadata:
            recorder.calls.append(("fetch_pr_metadata", ()))
            if recorder.fetch_error:
                raise recorder.fetch_error
            return GitHubPRMetadata(
                title="T",
                author="a",
                pr_number=1,
                repository="owner/repo",
                commits=[PRCommitData(sha="s", message="m", author="a")],
            )

        @activity.defn(name="persist_metadata")
        async def persist_metadata(ticket_id: str, metadata: GitHubPRMetadata) -> None:
            recorder.calls.append(("persist_metadata", ()))

        @activity.defn(name="persist_files")
        async def persist_files(ticket_id: str, pr_url: str) -> PersistFilesResult:
            recorder.calls.append(("persist_files", ()))
            return PersistFilesResult(created=2, updated=0, deleted=0, truncated=0)

        return [update_status, fetch_pr_metadata, persist_metadata, persist_files]


async def _run(recorder: Recorder) -> PRAnalysisResult:
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test",
            workflows=[PRAnalysisWorkflow],
            activities=recorder.activities(),
            workflow_runner=create_workflow_runner(),
        ):
            return await env.client.execute_workflow(
                PRAnalysisWorkflow.run,
                PRAnalysisInput(ticket_id=TICKET_ID, pr_url=PR_URL),
                id=f"pr-analysis-{TICKET_ID}-{uuid.uuid4()}",
                task_queue="test",
                execution_timeout=timedelta(minutes=10),
            )


async def test_workflow_runs_activities_in_order() -> None:
    recorder = Recorder()
    result = await _run(recorder)

    assert [name for name, _ in recorder.calls] == [
        "update_status",
        "fetch_pr_metadata",
        "persist_metadata",
        "persist_files",
        "update_status",
    ]
    assert recorder.calls[0][1] == ("running", None)
    assert recorder.calls[-1][1] == ("completed", None)
    assert result.files_count == 2
    assert result.commits_count == 1


async def test_non_retryable_failure_records_error_code() -> None:
    recorder = Recorder(
        fetch_error=ApplicationError("nope", type="not_found", non_retryable=True)
    )
    with pytest.raises(WorkflowFailureError):
        await _run(recorder)

    names = [name for name, _ in recorder.calls]
    assert names.count("fetch_pr_metadata") == 1
    assert recorder.calls[-1] == ("update_status", ("failed", "not_found"))


async def test_retryable_failure_retries_then_records_unknown() -> None:
    recorder = Recorder(fetch_error=ApplicationError("boom", type="unknown"))
    with pytest.raises(WorkflowFailureError):
        await _run(recorder)

    names = [name for name, _ in recorder.calls]
    assert names.count("fetch_pr_metadata") == 3
    assert recorder.calls[-1] == ("update_status", ("failed", "unknown"))
