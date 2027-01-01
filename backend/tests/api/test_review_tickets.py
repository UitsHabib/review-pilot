import logging
from collections.abc import AsyncIterator, Iterator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy import select

from review_pilot.models import (
    AIUsage,
    AnalysisLog,
    AnalysisStatus,
    ChangeType,
    FileAnalysisStatus,
    FileImportance,
    FileReview,
    IngestionStatus,
    PRCommit,
    ReviewFinding,
    ReviewTicket,
    WorkflowExecution,
)
from review_pilot.repositories import ReviewTicketRepository

PR_URL = "https://github.com/owner/repo/pull/123"


@pytest.fixture
def workflow() -> Iterator[MagicMock]:
    with (
        patch("review_pilot.services.ingestion.workflow_client") as mock,
        patch("review_pilot.services.analysis.workflow_client", mock),
        patch("review_pilot.services.understanding.workflow_client", mock),
        patch("review_pilot.services.findings.workflow_client", mock),
    ):
        mock.start_findings_workflow = AsyncMock(return_value="wf")
        mock.start_pr_analysis_workflow = AsyncMock(return_value="wf")
        mock.start_file_analysis_workflow = AsyncMock(return_value="wf")
        mock.start_understanding_workflow = AsyncMock(return_value="wf")
        mock.is_workflow_running = AsyncMock(return_value=True)
        yield mock


@pytest.fixture(autouse=True)
def fresh() -> Iterator[AsyncMock]:
    with patch("review_pilot.api.routes.review_tickets.ensure_fresh", AsyncMock(return_value=False)) as mock:
        yield mock


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def _create(api: httpx.AsyncClient, url: str = PR_URL, **extra: Any) -> dict[str, Any]:
    response = await api.post("/review-tickets", json={"pr_url": url, **extra})
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


async def test_create_review_ticket_success(api: httpx.AsyncClient, workflow: MagicMock) -> None:
    data = await _create(api, priority="P1")

    assert data["pr_url"] == PR_URL
    assert data["priority"] == "P1"
    assert data["status"] == "not-started"
    assert data["ingestion_status"] == "pending"
    assert data["repository"] == "owner/repo"
    assert data["github_pr_id"] == 123
    call = workflow.start_pr_analysis_workflow.call_args
    assert call.args == (data["id"], PR_URL)
    assert call.kwargs["workflow_id"].startswith(f"pr-analysis-{data['id']}-")


async def test_create_records_pending_execution_row(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    await _create(api)

    executions = (await async_db_session.execute(select(WorkflowExecution))).scalars().all()
    assert len(executions) == 1
    assert executions[0].status == "PENDING"
    assert executions[0].workflow_id == workflow.start_pr_analysis_workflow.call_args.kwargs["workflow_id"]


async def test_create_rejects_invalid_url(api: httpx.AsyncClient, workflow: MagicMock) -> None:
    response = await api.post("/review-tickets", json={"pr_url": "https://example.com/x"})

    assert response.status_code == 422
    workflow.start_pr_analysis_workflow.assert_not_called()


async def test_create_missing_pr_url(api: httpx.AsyncClient) -> None:
    response = await api.post("/review-tickets", json={"priority": "high"})
    assert response.status_code == 422


async def test_duplicate_returns_same_ticket_without_restart(
    api: httpx.AsyncClient, workflow: MagicMock
) -> None:
    first = await _create(api, priority="P1")
    second = await _create(api, url=PR_URL + "/?tab=files#diff", priority="P4")

    assert second["id"] == first["id"]
    assert workflow.start_pr_analysis_workflow.await_count == 1


async def test_duplicate_of_failed_ticket_restarts_ingestion(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    first = await _create(api)
    ticket = await ReviewTicketRepository(async_db_session).get_by_id(UUID(first["id"]))
    assert ticket is not None
    ticket.ingestion_status = IngestionStatus.FAILED
    ticket.ingestion_error = "not_found"
    await async_db_session.commit()

    second = await _create(api)

    assert second["id"] == first["id"]
    assert second["ingestion_status"] == "pending"
    assert second["ingestion_error"] is None
    assert workflow.start_pr_analysis_workflow.await_count == 2


async def test_start_failure_is_logged_and_recorded(
    api: httpx.AsyncClient,
    workflow: MagicMock,
    async_db_session: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    workflow.start_pr_analysis_workflow.side_effect = Exception("Task runner unavailable")

    with caplog.at_level(logging.ERROR):
        data = await _create(api)

    assert data["ingestion_status"] == "failed"
    assert data["ingestion_error"] == "start_failed"
    assert any("Failed to start PR ingestion" in r.message for r in caplog.records)
    execution = (await async_db_session.execute(select(WorkflowExecution))).scalars().one()
    assert execution.status == "FAILED"


async def test_get_review_ticket_returns_commits_and_file_count(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket_id = UUID(data["id"])
    async_db_session.add(PRCommit(ticket_id=ticket_id, sha="abc", message="msg", author="me"))
    async_db_session.add(FileReview(ticket_id=ticket_id, file_path="a.py"))
    await async_db_session.commit()

    response = await api.get(f"/review-tickets/{data['id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["commits"] == [{"id": body["commits"][0]["id"], "sha": "abc", "message": "msg", "author": "me"}]
    assert body["files_count"] == 1


async def test_get_review_ticket_not_found(api: httpx.AsyncClient) -> None:
    response = await api.get(f"/review-tickets/{uuid4()}")
    assert response.status_code == 404


async def test_list_review_tickets(api: httpx.AsyncClient, workflow: MagicMock) -> None:
    for i in range(3):
        await _create(api, url=f"https://github.com/owner/repo/pull/{100 + i}")

    response = await api.get("/review-tickets")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3
    assert all("ingestion_status" in t for t in data)


async def test_list_review_tickets_searches_filters_and_paginates(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ids = []
    for i, (title, author, priority) in enumerate(
        [
            ("Add billing", "alice", "P1"),
            ("Search tickets", "bob", "P0"),
            ("Fix search index", "carol", "P1"),
        ],
        start=1,
    ):
        data = await _create(
            api, url=f"https://github.com/owner/repo/pull/{200 + i}", priority=priority
        )
        row = await async_db_session.get(ReviewTicket, UUID(data["id"]))
        assert row is not None
        row.title, row.author = title, author
        ids.append(data["id"])
    await async_db_session.commit()

    async def listed(**params: Any) -> list[dict[str, Any]]:
        response = await api.get("/review-tickets", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    assert {t["title"] for t in await listed(q="billing")} == {"Add billing"}
    assert {t["title"] for t in await listed(q="SEARCH")} == {
        "Search tickets",
        "Fix search index",
    }
    assert {t["title"] for t in await listed(q="bob")} == {"Search tickets"}
    assert {t["title"] for t in await listed(q="203")} == {"Fix search index"}
    assert {t["title"] for t in await listed(priority="P1")} == {
        "Add billing",
        "Fix search index",
    }

    first = await listed(limit=2, offset=0)
    second = await listed(limit=2, offset=2)
    assert len(first) == 2 and len(second) == 1
    assert {t["id"] for t in first + second} == set(ids)
    assert (await api.get("/review-tickets", params={"priority": "P9"})).status_code == 422


async def test_files_list_and_diff(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket = await _create(api)
    other = await _create(api, url="https://github.com/owner/repo/pull/999")
    ticket_id = UUID(ticket["id"])
    b = FileReview(
        ticket_id=ticket_id, file_path="b.py", additions=2, deletions=1, diff="@@ b", diff_truncated=True
    )
    a = FileReview(
        ticket_id=ticket_id,
        file_path="a.py",
        change_type=ChangeType.RENAMED,
        previous_path="old.py",
        diff=None,
    )
    async_db_session.add_all([b, a])
    await async_db_session.commit()

    files = (await api.get(f"/review-tickets/{ticket['id']}/files")).json()
    assert [f["file_path"] for f in files] == ["a.py", "b.py"]
    assert files[0]["change_type"] == "renamed"
    assert files[0]["previous_path"] == "old.py"
    assert all("diff" not in f for f in files)

    diff = (await api.get(f"/review-tickets/{ticket['id']}/files/{b.id}/diff")).json()
    assert diff == {
        "file_id": str(b.id),
        "file_path": "b.py",
        "diff": "@@ b",
        "diff_truncated": True,
    }
    null_diff = (await api.get(f"/review-tickets/{ticket['id']}/files/{a.id}/diff")).json()
    assert null_diff["diff"] is None

    wrong_ticket = await api.get(f"/review-tickets/{other['id']}/files/{b.id}/diff")
    assert wrong_ticket.status_code == 404
    unknown = await api.get(f"/review-tickets/{ticket['id']}/files/{uuid4()}/diff")
    assert unknown.status_code == 404
    assert (await api.get(f"/review-tickets/{uuid4()}/files")).status_code == 404


async def test_refresh_not_found(api: httpx.AsyncClient) -> None:
    response = await api.post(f"/review-tickets/{uuid4()}/refresh")
    assert response.status_code == 404


async def test_refresh_failed_ticket_starts_new_run(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.FAILED
    ticket.ingestion_error = "legacy"
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 202
    assert response.json()["ingestion_status"] == "pending"
    assert response.json()["ingestion_error"] is None
    assert workflow.start_pr_analysis_workflow.await_count == 2


async def test_refresh_conflicts_while_running(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 409
    assert workflow.start_pr_analysis_workflow.await_count == 1


async def test_refresh_recovers_stale_running_by_age(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    execution = (await async_db_session.execute(select(WorkflowExecution))).scalars().one()
    execution.updated_at = datetime.utcnow() - timedelta(hours=1)
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 202
    assert workflow.start_pr_analysis_workflow.await_count == 2


async def test_refresh_recovers_when_workflow_run_is_gone(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()
    workflow.is_workflow_running.return_value = False

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 202


async def test_try_begin_ingestion_is_atomic_claim(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket_id = UUID(data["id"])
    repo = ReviewTicketRepository(async_db_session)

    assert await repo.try_begin_ingestion(ticket_id) is True

    ticket = await async_db_session.get(ReviewTicket, ticket_id)
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()

    assert await repo.try_begin_ingestion(ticket_id) is False


async def _ready_ticket(api: httpx.AsyncClient, db: Any, **fields: Any) -> UUID:
    ticket = await _create(api)
    ticket_id = UUID(ticket["id"])
    row = await db.get(ReviewTicket, ticket_id)
    row.ingestion_status = IngestionStatus.COMPLETED
    for key, value in fields.items():
        setattr(row, key, value)
    await db.commit()
    return ticket_id


async def test_files_sort_by_risk_and_importance(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    async_db_session.add_all(
        [
            FileReview(ticket_id=ticket_id, file_path="a.py", risk_score=0.2,
                       importance=FileImportance.LOW),
            FileReview(ticket_id=ticket_id, file_path="b.py", risk_score=0.9,
                       importance=FileImportance.HIGH),
            FileReview(ticket_id=ticket_id, file_path="c.py", risk_score=0.5,
                       importance=FileImportance.CRITICAL, rationale="Auth.",
                       analysis_status=FileAnalysisStatus.COMPLETED),
        ]
    )
    await async_db_session.commit()

    def paths(files: list[dict[str, Any]]) -> list[str]:
        return [f["file_path"] for f in files]

    base = f"/review-tickets/{ticket_id}/files"
    assert paths((await api.get(base)).json()) == ["a.py", "b.py", "c.py"]
    assert paths((await api.get(base, params={"sort": "risk"})).json()) == ["b.py", "c.py", "a.py"]
    by_importance = (await api.get(base, params={"sort": "importance"})).json()
    assert paths(by_importance) == ["c.py", "b.py", "a.py"]
    assert by_importance[0]["rationale"] == "Auth."
    assert by_importance[0]["analysis_status"] == "completed"
    assert (await api.get(base, params={"sort": "bogus"})).status_code == 422


async def test_ticket_detail_includes_summary_and_progress(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(
        api,
        async_db_session,
        analysis_status=AnalysisStatus.RUNNING,
        analysis_summary="Adds billing.",
        analysis_areas=["Billing"],
    )
    async_db_session.add_all(
        [
            FileReview(ticket_id=ticket_id, file_path="a.py",
                       analysis_status=FileAnalysisStatus.COMPLETED),
            FileReview(ticket_id=ticket_id, file_path="b.py"),
        ]
    )
    await async_db_session.commit()

    data = (await api.get(f"/review-tickets/{ticket_id}")).json()
    assert data["analysis_status"] == "running"
    assert data["analysis_summary"] == "Adds billing."
    assert data["analysis_areas"] == ["Billing"]
    assert (data["analysis_done"], data["analysis_total"]) == (1, 2)


async def test_analyze_starts_workflow_for_failed_files_only(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(
        api, async_db_session,
        analysis_status=AnalysisStatus.PARTIAL, analysis_error="malformed_output",
    )
    response = await api.post(f"/review-tickets/{ticket_id}/analyze", json={"failed_only": True})
    assert response.status_code == 202
    assert response.json()["analysis_status"] == "pending"
    assert response.json()["analysis_error"] is None
    args = workflow.start_file_analysis_workflow.await_args
    assert args.args[0] == str(ticket_id) and args.kwargs["failed_only"] is True

    # No body means a full re-run.
    row = await async_db_session.get(ReviewTicket, ticket_id)
    row.analysis_status = AnalysisStatus.COMPLETED
    await async_db_session.commit()
    assert (await api.post(f"/review-tickets/{ticket_id}/analyze")).status_code == 202
    assert workflow.start_file_analysis_workflow.await_args.kwargs["failed_only"] is False


async def test_analyze_conflicts_and_guards(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    assert (await api.post(f"/review-tickets/{uuid4()}/analyze")).status_code == 404

    not_ingested = await _create(api, url="https://github.com/owner/repo/pull/7")
    assert (await api.post(f"/review-tickets/{not_ingested['id']}/analyze")).status_code == 409

    ticket_id = await _ready_ticket(
        api, async_db_session,
        analysis_status=AnalysisStatus.RUNNING, analysis_workflow_id="wf-live",
    )
    assert (await api.post(f"/review-tickets/{ticket_id}/analyze")).status_code == 409
    workflow.start_file_analysis_workflow.assert_not_awaited()

    workflow.is_workflow_running.return_value = False
    assert (await api.post(f"/review-tickets/{ticket_id}/analyze")).status_code == 202


async def test_analyze_start_failure_is_recorded(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session, analysis_status=AnalysisStatus.FAILED)
    workflow.start_file_analysis_workflow.side_effect = RuntimeError("down")
    response = await api.post(f"/review-tickets/{ticket_id}/analyze")
    assert response.status_code == 202
    assert response.json()["analysis_status"] == "failed"
    assert response.json()["analysis_error"] == "start_failed"


async def test_new_ticket_has_analysis_not_started(
    api: httpx.AsyncClient, workflow: MagicMock
) -> None:
    ticket = await _create(api)
    assert ticket["analysis_status"] == "not_started"
    workflow.start_file_analysis_workflow.assert_not_awaited()


async def test_analysis_log_is_incremental(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    async_db_session.add_all(
        [AnalysisLog(ticket_id=ticket_id, message="one"), AnalysisLog(ticket_id=ticket_id, message="two")]
    )
    await async_db_session.commit()

    url = f"/review-tickets/{ticket_id}/analysis-log"
    lines = (await api.get(url)).json()
    assert [line["message"] for line in lines] == ["one", "two"]
    newer = (await api.get(url, params={"after": lines[0]["id"]})).json()
    assert [line["message"] for line in newer] == ["two"]
    assert (await api.get(f"/review-tickets/{uuid4()}/analysis-log")).status_code == 404


async def test_usage_totals_stay_in_native_units(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    async_db_session.add_all(
        [
            AIUsage(ticket_id=ticket_id, stage="summary", label="PR summary", provider="claude",
                    cost_usd=0.25, input_tokens=10, output_tokens=5, source="native"),
            AIUsage(ticket_id=ticket_id, stage="file", label="a.py", provider="claude",
                    cost_usd=0.5, input_tokens=20, output_tokens=7, source="native"),
            AIUsage(ticket_id=ticket_id, stage="understanding", label="intent", provider="copilot",
                    aic=3, premium_requests=1, source="partial"),
        ]
    )
    await async_db_session.commit()

    body = (await api.get(f"/review-tickets/{ticket_id}/usage")).json()
    assert body["claude"] == {"calls": 2, "cost_usd": 0.75, "aic": None, "premium_requests": None,
                              "input_tokens": 30, "output_tokens": 12}
    assert body["copilot"]["aic"] == 3 and body["copilot"]["cost_usd"] is None
    assert body["incomplete"] is True
    assert [c["label"] for c in body["calls"]] == ["PR summary", "a.py", "intent"]
    assert (await api.get(f"/review-tickets/{uuid4()}/usage")).status_code == 404


async def test_analyze_runs_from_not_started(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    response = await api.post(f"/review-tickets/{ticket_id}/analyze")
    assert response.status_code == 202
    assert response.json()["analysis_status"] == "pending"


async def test_findings_run_list_and_update(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    response = await api.post(
        f"/review-tickets/{ticket_id}/findings/run", json={"provider": "copilot", "mode": "per_file"}
    )
    assert response.status_code == 202
    assert response.json()["findings_status"] == "pending"
    kwargs = workflow.start_findings_workflow.await_args.kwargs
    assert kwargs["provider"] == "copilot" and kwargs["mode"] == "per_file"

    async_db_session.add_all(
        [
            ReviewFinding(ticket_id=ticket_id, position=1, severity="low", category="gap",
                          title="Low", description="d", file_path="a.py", start_line=1, end_line=2),
            ReviewFinding(ticket_id=ticket_id, position=2, severity="high", category="bug",
                          title="High", description="d", file_path="a.py", start_line=5, end_line=6),
        ]
    )
    await async_db_session.commit()

    findings = (await api.get(f"/review-tickets/{ticket_id}/findings")).json()
    assert [f["title"] for f in findings] == ["High", "Low"]

    patched = await api.patch(
        f"/review-tickets/{ticket_id}/findings/{findings[0]['id']}", json={"done": True}
    )
    assert patched.json()["done"] is True and patched.json()["dismissed"] is False
    other = await api.patch(f"/review-tickets/{uuid4()}/findings/{findings[0]['id']}", json={"done": True})
    assert other.status_code == 404


async def test_findings_run_rejects_invalid_path(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    response = await api.post(
        f"/review-tickets/{ticket_id}/findings/run", json={"local_path": "/definitely/not/here"}
    )
    assert response.status_code == 400
    workflow.start_findings_workflow.assert_not_awaited()


async def test_understand_over_limit_requires_confirmation(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    workflow.start_understanding_workflow = AsyncMock(return_value="wf")
    ticket_id = await _ready_ticket(api, async_db_session)
    async_db_session.add(
        FileReview(ticket_id=ticket_id, file_path="a.py", diff="@@ -1 +1 @@\n+x", additions=20000)
    )
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{ticket_id}/understand", json={"provider": "claude"})
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "over_limit" and detail["changed_lines"] == 20000
    workflow.start_understanding_workflow.assert_not_awaited()

    response = await api.post(
        f"/review-tickets/{ticket_id}/understand", json={"provider": "copilot", "confirmed": True}
    )
    assert response.status_code == 202
    assert response.json()["understanding_status"] == "pending"
    assert workflow.start_understanding_workflow.await_args.kwargs["provider"] == "copilot"


async def test_understand_rejects_invalid_path_and_recheck_without_brief(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    workflow.start_understanding_workflow = AsyncMock(return_value="wf")
    ticket_id = await _ready_ticket(api, async_db_session)

    response = await api.post(
        f"/review-tickets/{ticket_id}/understand", json={"local_path": "/definitely/not/here"}
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_path"

    response = await api.post(f"/review-tickets/{ticket_id}/understand", json={"recheck": True})
    assert response.status_code == 409
    workflow.start_understanding_workflow.assert_not_awaited()


async def test_edit_expectations_resets_only_changed_items(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    keep = {"id": "e1", "text": "Keeps", "status": "met", "evidence": [], "note": "ok", "edited": False}
    change = {"id": "e2", "text": "Old", "status": "missing", "evidence": [], "note": "", "edited": False}
    ticket_id = await _ready_ticket(
        api,
        async_db_session,
        understanding_brief={"why": "w", "expectations": [keep, change], "gaps": [], "assumptions": []},
    )
    response = await api.put(
        f"/review-tickets/{ticket_id}/expectations",
        json={
            "expectations": [
                {"id": "e1", "text": "Keeps"},
                {"id": "e2", "text": "New wording"},
                {"text": "Brand new"},
            ]
        },
    )
    assert response.status_code == 200
    items = response.json()["understanding_brief"]["expectations"]
    assert items[0]["status"] == "met" and not items[0]["edited"]
    assert items[1]["status"] == "unchecked" and items[1]["edited"] and items[1]["id"] != "e2"
    assert items[2]["status"] == "unchecked" and items[2]["text"] == "Brand new"


async def test_review_path_listing_and_ticking(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    from review_pilot.models import ReviewStep

    ticket_id = await _ready_ticket(api, async_db_session)
    file = FileReview(ticket_id=ticket_id, file_path="a.py", diff="@@")
    step = ReviewStep(
        ticket_id=ticket_id, position=1, title="Start", reason="r", file_path="a.py",
        ranges=[{"start_line": 1, "end_line": 5}], note="n",
    )
    async_db_session.add_all([file, step])
    await async_db_session.commit()

    steps = (await api.get(f"/review-tickets/{ticket_id}/review-path")).json()
    assert steps[0]["file_id"] == str(file.id) and steps[0]["ranges"] == [{"start_line": 1, "end_line": 5}]
    patched = await api.patch(
        f"/review-tickets/{ticket_id}/review-path/{steps[0]['id']}", json={"done": True}
    )
    assert patched.status_code == 200 and patched.json()["done"] is True


async def test_list_includes_usage_per_ticket(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any
) -> None:
    used = await _ready_ticket(api, async_db_session)
    async_db_session.add_all(
        [
            AIUsage(ticket_id=used, stage="file", provider="claude", cost_usd=0.25, source="native"),
            AIUsage(ticket_id=used, stage="file", provider="claude", cost_usd=0.5, source="partial"),
            AIUsage(ticket_id=used, stage="understanding", provider="copilot", aic=3, source="native"),
        ]
    )
    await async_db_session.commit()

    listed = {t["id"]: t["usage"] for t in (await api.get("/review-tickets")).json()}
    usage = listed[str(used)]
    assert usage["claude"]["cost_usd"] == 0.75 and usage["claude"]["calls"] == 2
    assert usage["copilot"]["aic"] == 3 and usage["copilot"]["cost_usd"] is None
    assert usage["incomplete"] is True


async def test_update_priority(api: httpx.AsyncClient, workflow: MagicMock) -> None:
    ticket = await _create(api)
    assert ticket["priority"] == "P2"

    updated = await api.patch(f"/review-tickets/{ticket['id']}", json={"priority": "P0"})
    assert updated.status_code == 200
    assert updated.json()["priority"] == "P0"
    assert (await api.get(f"/review-tickets/{ticket['id']}")).json()["priority"] == "P0"

    assert (await api.patch(f"/review-tickets/{ticket['id']}", json={"priority": "P9"})).status_code == 422


async def test_analysis_runs_check_the_pr_head_and_record_it(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any, fresh: AsyncMock
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    row = await async_db_session.get(ReviewTicket, ticket_id)
    row.head_sha = "abc123"
    await async_db_session.commit()

    body = {"provider": "claude", "mode": "per_file"}
    assert (await api.post(f"/review-tickets/{ticket_id}/analyze")).status_code == 202
    assert (await api.post(f"/review-tickets/{ticket_id}/understand", json={"confirmed": True})).status_code == 202
    assert (await api.post(f"/review-tickets/{ticket_id}/findings/run", json={**body, "confirmed": True})).status_code == 202

    assert fresh.await_count == 3
    data = (await api.get(f"/review-tickets/{ticket_id}")).json()
    assert data["analysis_head_sha"] == data["understanding_head_sha"] == data["findings_head_sha"] == "abc123"


async def test_run_is_refused_when_latest_changes_cannot_be_fetched(
    api: httpx.AsyncClient, workflow: MagicMock, async_db_session: Any, fresh: AsyncMock
) -> None:
    fresh.side_effect = HTTPException(status_code=502, detail="Could not fetch")
    ticket_id = await _ready_ticket(api, async_db_session)

    response = await api.post(f"/review-tickets/{ticket_id}/analyze")

    assert response.status_code == 502
    workflow.start_file_analysis_workflow.assert_not_awaited()
