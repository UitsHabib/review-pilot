from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import func, select

from review_pilot.models import (
    AIUsage,
    AnalysisLog,
    AnalysisStatus,
    FileAnalysisStatus,
    FileImportance,
    FileReview,
    PRCommit,
    ReviewTicket,
    ReviewTicketStatus,
)
from review_pilot.providers.ai.interfaces import AnalysisResult, BaseAgent
from review_pilot.providers.ai.usage import Usage
from review_pilot.workflows.activities import analysis
from review_pilot.workflows.activities.analysis import (
    analyze_file_batch,
    analyze_pr_summary,
    finalize_analysis,
    prepare_analysis,
)

GOOD = '{"importance": "high", "risk_score": 0.8, "rationale": "Core logic."}'


class FakeAgent(BaseAgent):
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.timeouts: list[int | None] = []

    async def analyze(
        self, prompt: str, context: str | None = None, timeout: int | None = None
    ) -> AnalysisResult:
        self.prompts.append(prompt)
        self.timeouts.append(timeout)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return AnalysisResult(content=response)

    async def check_availability(self) -> bool:
        return True


@pytest.fixture(autouse=True)
def patch_session(async_session_factory: Any) -> Any:
    with (
        patch.object(analysis, "AsyncSessionLocal", async_session_factory),
        patch.object(analysis.settings, "analysis_concurrency", 1),
    ):
        yield


@pytest.fixture
async def ticket(async_session_factory: Any) -> ReviewTicket:
    async with async_session_factory() as session:
        ticket = ReviewTicket(
            pr_url="https://github.com/o/r/pull/1",
            github_pr_id=1,
            repository="o/r",
            title="Add billing",
            author="a",
            status=ReviewTicketStatus.UNDERSTANDING,
        )
        session.add(ticket)
        await session.flush()
        session.add(PRCommit(ticket_id=ticket.id, sha="s", message="feat: x", author="a"))
        session.add_all(
            [
                FileReview(ticket_id=ticket.id, file_path="a.py", diff="@@ a"),
                FileReview(ticket_id=ticket.id, file_path="b.py", diff="@@ b"),
                FileReview(ticket_id=ticket.id, file_path="poetry.lock", diff="@@ lock"),
                FileReview(ticket_id=ticket.id, file_path="logo.png", diff=None),
            ]
        )
        await session.commit()
        return ticket


async def _files(factory: Any, ticket: ReviewTicket) -> dict[str, FileReview]:
    async with factory() as session:
        rows = (
            await session.execute(select(FileReview).where(FileReview.ticket_id == ticket.id))
        ).scalars()
        return {row.file_path: row for row in rows}


async def _ticket(factory: Any, ticket: ReviewTicket) -> ReviewTicket:
    async with factory() as session:
        loaded = await session.get(ReviewTicket, ticket.id)
        assert loaded is not None
        return loaded


async def test_prepare_skips_generated_and_binary_and_batches_the_rest(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    with patch.object(analysis.settings, "analysis_batch_size", 1):
        plan = await prepare_analysis(str(ticket.id), "wf-1", False)

    assert plan.total == 4 and plan.skipped == 2 and plan.summary_needed
    assert len(plan.batches) == 2 and all(len(b) == 1 for b in plan.batches)

    files = await _files(async_session_factory, ticket)
    for name in ("poetry.lock", "logo.png"):
        assert files[name].analysis_status == FileAnalysisStatus.SKIPPED
        assert files[name].importance == FileImportance.LOW
        assert files[name].risk_score == 0.0
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_status == AnalysisStatus.RUNNING
    assert loaded.analysis_workflow_id == "wf-1"


async def test_batch_stores_results_and_is_idempotent(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    plan = await prepare_analysis(str(ticket.id), "wf", False)
    agent = FakeAgent([GOOD])
    with patch.object(analysis, "get_agent", return_value=agent):
        result = await analyze_file_batch(str(ticket.id), plan.batches[0])
        again = await analyze_file_batch(str(ticket.id), plan.batches[0])
        # Re-planning a full run overwrites rather than duplicates.
        await prepare_analysis(str(ticket.id), "wf", False)
        await analyze_file_batch(str(ticket.id), plan.batches[0])

    assert (result.completed, result.failed) == (2, 0)
    assert (again.completed, again.failed) == (0, 0)
    assert len(agent.prompts) == 4
    assert agent.timeouts[0] == analysis.settings.analysis_timeout_seconds

    files = await _files(async_session_factory, ticket)
    assert files["a.py"].analysis_status == FileAnalysisStatus.COMPLETED
    assert files["a.py"].importance == FileImportance.HIGH
    assert files["a.py"].risk_score == 0.8
    assert files["a.py"].rationale == "Core logic."
    async with async_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(FileReview))
    assert count == 4


async def test_malformed_output_is_retried_once_then_recorded_as_failure(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    plan = await prepare_analysis(str(ticket.id), "wf", False)
    # a.py: malformed then valid. b.py: malformed twice.
    agent = FakeAgent(["nope", GOOD, "nope", "still nope"])
    with patch.object(analysis, "get_agent", return_value=agent):
        result = await analyze_file_batch(str(ticket.id), plan.batches[0])

    assert (result.completed, result.failed) == (1, 1)
    assert len(agent.prompts) == 4
    files = await _files(async_session_factory, ticket)
    statuses = {files["a.py"].analysis_status, files["b.py"].analysis_status}
    assert statuses == {FileAnalysisStatus.COMPLETED, FileAnalysisStatus.FAILED}
    failed = next(f for f in files.values() if f.analysis_status == FileAnalysisStatus.FAILED)
    assert failed.analysis_error == "malformed_output"


async def test_timeout_and_cli_errors_are_recorded_without_retry(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    plan = await prepare_analysis(str(ticket.id), "wf", False)
    agent = FakeAgent([TimeoutError("slow"), RuntimeError("boom")])
    with patch.object(analysis, "get_agent", return_value=agent):
        result = await analyze_file_batch(str(ticket.id), plan.batches[0])

    assert result.failed == 2 and len(agent.prompts) == 2
    files = await _files(async_session_factory, ticket)
    assert {files["a.py"].analysis_error, files["b.py"].analysis_error} == {
        "timeout",
        "cli_error",
    }


async def test_failed_only_keeps_completed_files(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    plan = await prepare_analysis(str(ticket.id), "wf", False)
    with patch.object(analysis, "get_agent", return_value=FakeAgent([GOOD, "bad", "bad"])):
        await analyze_file_batch(str(ticket.id), plan.batches[0])

    retry = await prepare_analysis(str(ticket.id), "wf-2", True)
    assert len(retry.batches) == 1 and len(retry.batches[0]) == 1
    files = await _files(async_session_factory, ticket)
    pending = [f for f in files.values() if f.analysis_status == FileAnalysisStatus.PENDING]
    assert [str(f.id) for f in pending] == retry.batches[0]
    completed = [f for f in files.values() if f.analysis_status == FileAnalysisStatus.COMPLETED]
    assert len(completed) == 1


async def test_summary_is_stored(ticket: ReviewTicket, async_session_factory: Any) -> None:
    agent = FakeAgent(['{"summary": "Adds billing.", "areas": ["Billing"]}'])
    with patch.object(analysis, "get_agent", return_value=agent):
        assert await analyze_pr_summary(str(ticket.id)) is True
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_summary == "Adds billing."
    assert loaded.analysis_areas == ["Billing"]

    with patch.object(analysis, "get_agent", return_value=FakeAgent(["junk"])):
        assert await analyze_pr_summary(str(ticket.id)) is False
    with patch.object(analysis, "get_agent", return_value=FakeAgent([RuntimeError("x")])):
        assert await analyze_pr_summary(str(ticket.id)) is False


async def _run_all(ticket: ReviewTicket, responses: list[Any]) -> str:
    plan = await prepare_analysis(str(ticket.id), "wf", False)
    with patch.object(analysis, "get_agent", return_value=FakeAgent(responses)):
        for batch in plan.batches:
            await analyze_file_batch(str(ticket.id), batch)
    return await finalize_analysis(str(ticket.id), True)


async def test_finalize_completed_moves_ticket_to_reviewing(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    assert await _run_all(ticket, [GOOD]) == "completed"
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_status == AnalysisStatus.COMPLETED
    assert loaded.analysis_error is None
    assert loaded.status == ReviewTicketStatus.REVIEWING


async def test_finalize_partial_and_failed(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    assert await _run_all(ticket, [GOOD, "bad", "bad"]) == "partial"
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_error == "malformed_output"
    assert loaded.status == ReviewTicketStatus.REVIEWING

    assert await _run_all(ticket, [RuntimeError("x")]) == "failed"
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_status == AnalysisStatus.FAILED
    assert loaded.analysis_error == "cli_error"


async def test_finalize_marks_unprocessed_files_failed_and_summary_failure_is_partial(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    await prepare_analysis(str(ticket.id), "wf", False)
    assert await finalize_analysis(str(ticket.id), True) == "failed"
    files = await _files(async_session_factory, ticket)
    assert files["a.py"].analysis_status == FileAnalysisStatus.FAILED

    await _run_all(ticket, [GOOD])
    assert await finalize_analysis(str(ticket.id), False) == "partial"
    loaded = await _ticket(async_session_factory, ticket)
    assert loaded.analysis_error == "summary_failed"


async def test_activities_write_live_log_lines(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    await _run_all(ticket, [GOOD, "bad", "bad"])
    async with async_session_factory() as session:
        lines = [
            row.message
            for row in (
                await session.execute(
                    select(AnalysisLog).where(AnalysisLog.ticket_id == ticket.id).order_by(AnalysisLog.id)
                )
            ).scalars()
        ]
    assert lines[0].startswith("$ analysis started")
    assert any("$ claude: analysing" in line for line in lines)
    assert any("✓" in line and "risk 80%" in line for line in lines)
    assert any("malformed output, retrying" in line for line in lines)
    assert lines[-1].startswith("Analysis partial")

    # A new run replaces the previous run's output.
    await prepare_analysis(str(ticket.id), "wf", False)
    async with async_session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(AnalysisLog).where(AnalysisLog.ticket_id == ticket.id)
        )
    assert count == 1


async def test_each_call_records_usage(ticket: ReviewTicket, async_session_factory: Any) -> None:
    class Metered(FakeAgent):
        async def analyze(self, prompt: str, context: str | None = None, timeout: int | None = None) -> AnalysisResult:
            result = await super().analyze(prompt, context, timeout)
            result.usage = Usage(cli="copilot", model="gpt-5", aic=1.5, premium_requests=1, source="native")
            return result

    with patch.object(analysis, "get_agent", return_value=Metered(['{"summary": "S.", "areas": []}'])):
        await analyze_pr_summary(str(ticket.id))
    async with async_session_factory() as session:
        rows = (await session.execute(select(AIUsage))).scalars().all()
    assert [(r.stage, r.provider, float(r.aic)) for r in rows] == [("summary", "copilot", 1.5)]
