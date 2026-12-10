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
    AnalysisPlan,
    BatchResult,
    GitHubPRMetadata,
    PersistFilesResult,
    PRCommitData,
)
from review_pilot.workflows.sandbox import create_workflow_runner
from review_pilot.workflows.definitions import (
    FileAnalysisInput,
    FileAnalysisResult,
    FileAnalysisWorkflow,
    PRAnalysisInput,
    PRAnalysisResult,
    PRAnalysisWorkflow,
)

TICKET_ID = str(uuid.uuid4())
PR_URL = "https://github.com/owner/repo/pull/1"


class Recorder:
    def __init__(
        self,
        fetch_error: Exception | None = None,
        batches: list[list[str]] | None = None,
        summary_ok: bool = True,
        batch_error: Exception | None = None,
    ) -> None:
        self.batches = [["a", "b"], ["c"]] if batches is None else batches
        self.summary_ok = summary_ok
        self.batch_error = batch_error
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

        @activity.defn(name="prepare_analysis")
        async def prepare_analysis(
            ticket_id: str, workflow_id: str, failed_only: bool
        ) -> AnalysisPlan:
            recorder.calls.append(("prepare_analysis", (failed_only,)))
            return AnalysisPlan(
                batches=recorder.batches, total=4, skipped=1, summary_needed=True
            )

        @activity.defn(name="analyze_pr_summary")
        async def analyze_pr_summary(ticket_id: str, provider: str) -> bool:
            recorder.calls.append(("analyze_pr_summary", ()))
            return recorder.summary_ok

        @activity.defn(name="analyze_file_batch")
        async def analyze_file_batch(
            ticket_id: str, file_ids: list[str], provider: str
        ) -> BatchResult:
            recorder.calls.append(("analyze_file_batch", tuple(file_ids)))
            if recorder.batch_error:
                raise recorder.batch_error
            return BatchResult(completed=len(file_ids), failed=0)

        @activity.defn(name="finalize_analysis")
        async def finalize_analysis(ticket_id: str, summary_ok: bool) -> str:
            recorder.calls.append(("finalize_analysis", (summary_ok,)))
            return "completed" if summary_ok else "partial"

        @activity.defn(name="mark_analysis_failed")
        async def mark_analysis_failed(ticket_id: str, error: str) -> None:
            recorder.calls.append(("mark_analysis_failed", (error,)))

        return [
            update_status,
            fetch_pr_metadata,
            persist_metadata,
            persist_files,
            prepare_analysis,
            analyze_pr_summary,
            analyze_file_batch,
            finalize_analysis,
            mark_analysis_failed,
        ]


async def _run(recorder: Recorder) -> PRAnalysisResult:
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test",
            workflows=[PRAnalysisWorkflow, FileAnalysisWorkflow],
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
    assert recorder.calls[-1] == ("update_status", ("completed", None))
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


async def test_ingestion_does_not_start_analysis() -> None:
    recorder = Recorder()
    await _run(recorder)

    assert not any(name.startswith(("prepare", "analyze", "finalize")) for name, _ in recorder.calls)


async def test_file_analysis_workflow_reports_counts_and_partial_summary() -> None:
    recorder = Recorder(summary_ok=False)
    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test",
            workflows=[FileAnalysisWorkflow],
            activities=recorder.activities(),
            workflow_runner=create_workflow_runner(),
        ):
            result: FileAnalysisResult = await env.client.execute_workflow(
                FileAnalysisWorkflow.run,
                FileAnalysisInput(ticket_id=TICKET_ID, failed_only=True),
                id=f"file-analysis-{TICKET_ID}-{uuid.uuid4()}",
                task_queue="test",
            )

    assert result == FileAnalysisResult(status="partial", analyzed=3, failed=0, skipped=1)
    assert recorder.calls[0] == ("prepare_analysis", (True,))
    assert ("finalize_analysis", (False,)) in recorder.calls
