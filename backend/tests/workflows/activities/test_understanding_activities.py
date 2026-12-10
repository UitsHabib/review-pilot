import json
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import select

from review_pilot.models import (
    AnalysisStatus,
    FileReview,
    ReviewStep,
    ReviewTicket,
    ReviewTicketStatus,
)
from review_pilot.providers.ai.interfaces import AnalysisResult, BaseAgent
from review_pilot.workflows.activities import analysis, understanding
from review_pilot.workflows.activities.understanding import (
    finalize_understanding,
    mark_understanding_failed,
    plan_review_path,
    prepare_understanding,
    understand_coverage,
    understand_files,
    understand_intent,
)

DIFF = "@@ -1 +1,2 @@\n a\n+b\n"


class ScriptedAgent(BaseAgent):
    """Answers by prompt content, so row order does not matter."""

    def __init__(self) -> None:
        self.cwds: list[str | None] = []

    async def analyze(
        self,
        prompt: str,
        context: str | None = None,
        timeout: int | None = None,
        cwd: str | None = None,
    ) -> AnalysisResult:
        self.cwds.append(cwd)
        if "why: why this PR exists" in prompt:
            body: dict[str, Any] = {"why": "Billing needs it.", "expectations": ["Charges users", "Logs"]}
        elif "role: what this file does" in prompt:
            body = {"files": [{"path": p, "role": "R", "contribution": "C"} for p in ("a.py", "b.py")]}
        elif "Expected behaviours" in prompt and "status:" in prompt:
            body = {
                "expectations": [
                    {"id": "e1", "status": "met", "note": "yes", "evidence": [{"file": "a.py", "hunk": "h1"}]},
                    {"id": "e2", "status": "missing", "note": "no"},
                ],
                "gaps": ["No tests"],
            }
        else:
            body = {"steps": [{"file": "b.py", "hunks": ["h1"], "title": "Start", "reason": "r", "note": "n"}]}
        return AnalysisResult(content=json.dumps(body))

    async def check_availability(self) -> bool:
        return True


@pytest.fixture
async def ticket(async_session_factory: Any) -> ReviewTicket:
    with patch.object(understanding, "AsyncSessionLocal", async_session_factory), patch.object(
        analysis, "AsyncSessionLocal", async_session_factory
    ):
        async with async_session_factory() as session:
            t = ReviewTicket(
                pr_url="https://github.com/o/r/pull/1", github_pr_id=1, repository="o/r",
                title="Add billing", author="a", status=ReviewTicketStatus.UNDERSTANDING,
            )
            session.add(t)
            await session.flush()
            session.add_all(
                [
                    FileReview(ticket_id=t.id, file_path="a.py", diff=DIFF, additions=1),
                    FileReview(ticket_id=t.id, file_path="b.py", diff=DIFF, additions=1),
                    FileReview(ticket_id=t.id, file_path="c.py", diff=DIFF, additions=1),
                ]
            )
            await session.commit()
            yield t


async def test_full_pipeline_builds_brief_roles_and_path(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    agent = ScriptedAgent()
    tid = str(ticket.id)
    with patch.object(understanding, "AsyncSessionLocal", async_session_factory), patch.object(
        analysis, "AsyncSessionLocal", async_session_factory
    ), patch.object(understanding, "get_agent", return_value=agent):
        plan = await prepare_understanding(tid, "wf", None, None, False)
        assert plan.worktree is None and sum(len(g) for g in plan.groups) == 3
        assert await understand_intent(tid, "claude", None) is None
        results = [await understand_files(tid, g, "claude", None) for g in plan.groups]
        assert await understand_coverage(tid, "claude", None) is None
        assert await plan_review_path(tid, "claude", None) is None
        assert await finalize_understanding(tid, None, [], plan.note) == "completed"

    async with async_session_factory() as session:
        loaded = await session.get(ReviewTicket, ticket.id)
        assert loaded is not None
        assert loaded.understanding_status == AnalysisStatus.COMPLETED
        brief = loaded.understanding_brief
        assert brief["why"] == "Billing needs it." and brief["codebase_used"] is False
        by_id = {e["id"]: e for e in brief["expectations"]}
        assert by_id["e1"]["status"] == "met"
        assert by_id["e1"]["evidence"][0]["start_line"] == 1
        assert by_id["e2"]["status"] == "missing"
        assert brief["gaps"] == ["No tests"]
        steps = (
            await session.execute(select(ReviewStep).order_by(ReviewStep.position))
        ).scalars().all()
        assert [s.file_path for s in steps][0] == "b.py"
        assert {s.file_path for s in steps} == {"a.py", "b.py", "c.py"}
    assert any(r.completed for r in results)


async def test_failed_intent_is_reported_and_not_overwritten(
    ticket: ReviewTicket, async_session_factory: Any
) -> None:
    class Broken(ScriptedAgent):
        async def analyze(self, prompt: str, context=None, timeout=None, cwd=None):  # type: ignore[no-untyped-def]
            return AnalysisResult(content="not json")

    with patch.object(understanding, "AsyncSessionLocal", async_session_factory), patch.object(
        analysis, "AsyncSessionLocal", async_session_factory
    ), patch.object(understanding, "get_agent", return_value=Broken()):
        await prepare_understanding(str(ticket.id), "wf", None, None, False)
        error = await understand_intent(str(ticket.id), "claude", None)
        assert error == "malformed_output"
        await mark_understanding_failed(str(ticket.id), None, error)

    async with async_session_factory() as session:
        loaded = await session.get(ReviewTicket, ticket.id)
        assert loaded is not None
        assert loaded.understanding_status == AnalysisStatus.FAILED
        assert loaded.understanding_error == "malformed_output"
