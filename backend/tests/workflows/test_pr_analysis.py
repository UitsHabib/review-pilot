import uuid
from contextlib import ExitStack
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from review_pilot.core.exceptions import ApplicationError
from review_pilot.workflows import retry
from review_pilot.workflows.activities import (
    AnalysisPlan,
    BatchResult,
    GitHubPRMetadata,
    PersistFilesResult,
    PRCommitData,
)
from review_pilot.workflows.definitions import (
    FileAnalysisInput,
    FileAnalysisResult,
    PRAnalysisInput,
    PRAnalysisResult,
    run_file_analysis,
    run_pr_analysis,
)
from review_pilot.workflows.definitions import file_analysis as file_analysis_module
from review_pilot.workflows.definitions import pr_analysis as pr_analysis_module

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

    def activities(self) -> dict[str, Any]:
        recorder = self

        async def update_status(
            ticket_id: str, workflow_id: str, run_id: str, status: str, error: str | None
        ) -> None:
            recorder.calls.append(("update_status", (status, error)))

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

        async def persist_metadata(ticket_id: str, metadata: GitHubPRMetadata) -> None:
            recorder.calls.append(("persist_metadata", ()))

        async def persist_files(ticket_id: str, pr_url: str) -> PersistFilesResult:
            recorder.calls.append(("persist_files", ()))
            return PersistFilesResult(created=2, updated=0, deleted=0, truncated=0)

        async def prepare_analysis(
            ticket_id: str, workflow_id: str, failed_only: bool
        ) -> AnalysisPlan:
            recorder.calls.append(("prepare_analysis", (failed_only,)))
            return AnalysisPlan(
                batches=recorder.batches, total=4, skipped=1, summary_needed=True
            )

        async def analyze_pr_summary(ticket_id: str, provider: str) -> bool:
            recorder.calls.append(("analyze_pr_summary", ()))
            return recorder.summary_ok

        async def analyze_file_batch(
            ticket_id: str, file_ids: list[str], provider: str
        ) -> BatchResult:
            recorder.calls.append(("analyze_file_batch", tuple(file_ids)))
            if recorder.batch_error:
                raise recorder.batch_error
            return BatchResult(completed=len(file_ids), failed=0)

        async def finalize_analysis(ticket_id: str, summary_ok: bool) -> str:
            recorder.calls.append(("finalize_analysis", (summary_ok,)))
            return "completed" if summary_ok else "partial"

        async def mark_analysis_failed(ticket_id: str, error: str) -> None:
            recorder.calls.append(("mark_analysis_failed", (error,)))

        return {
            "update_status": update_status,
            "fetch_pr_metadata": fetch_pr_metadata,
            "persist_metadata": persist_metadata,
            "persist_files": persist_files,
            "prepare_analysis": prepare_analysis,
            "analyze_pr_summary": analyze_pr_summary,
            "analyze_file_batch": analyze_file_batch,
            "finalize_analysis": finalize_analysis,
            "mark_analysis_failed": mark_analysis_failed,
        }


def _patch_activities(stack: ExitStack, module: Any, activities: dict[str, Any]) -> None:
    for name, fn in activities.items():
        if hasattr(module, name):
            stack.enter_context(patch.object(module, name, fn))


async def _run(recorder: Recorder) -> PRAnalysisResult:
    activities = recorder.activities()
    with ExitStack() as stack:
        stack.enter_context(patch.object(retry, "_sleep", AsyncMock()))
        _patch_activities(stack, pr_analysis_module, activities)
        return await run_pr_analysis(
            PRAnalysisInput(ticket_id=TICKET_ID, pr_url=PR_URL), "wf-test"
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
    with pytest.raises(ApplicationError):
        await _run(recorder)

    names = [name for name, _ in recorder.calls]
    assert names.count("fetch_pr_metadata") == 1
    assert recorder.calls[-1] == ("update_status", ("failed", "not_found"))


async def test_retryable_failure_retries_then_records_unknown() -> None:
    recorder = Recorder(fetch_error=ApplicationError("boom", type="unknown"))
    with pytest.raises(ApplicationError):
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
    activities = recorder.activities()
    with ExitStack() as stack:
        stack.enter_context(patch.object(retry, "_sleep", AsyncMock()))
        _patch_activities(stack, file_analysis_module, activities)
        result: FileAnalysisResult = await run_file_analysis(
            FileAnalysisInput(ticket_id=TICKET_ID, failed_only=True), "wf-test"
        )

    assert result == FileAnalysisResult(status="partial", analyzed=3, failed=0, skipped=1)
    assert recorder.calls[0] == ("prepare_analysis", (True,))
    assert ("finalize_analysis", (False,)) in recorder.calls
