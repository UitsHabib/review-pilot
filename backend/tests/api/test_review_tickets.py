import logging
from collections.abc import AsyncIterator, Iterator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from review_pilot.models import (
    ChangeType,
    FileReview,
    IngestionStatus,
    PRCommit,
    ReviewTicket,
    WorkflowExecution,
)
from review_pilot.repositories import ReviewTicketRepository

PR_URL = "https://github.com/owner/repo/pull/123"


@pytest.fixture
def temporal() -> Iterator[MagicMock]:
    with patch("review_pilot.services.ingestion.temporal_client") as mock:
        mock.start_pr_analysis_workflow = AsyncMock(return_value="wf")
        mock.is_workflow_running = AsyncMock(return_value=True)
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


async def test_create_review_ticket_success(api: httpx.AsyncClient, temporal: MagicMock) -> None:
    data = await _create(api, priority="high")

    assert data["pr_url"] == PR_URL
    assert data["priority"] == "high"
    assert data["status"] == "not-started"
    assert data["ingestion_status"] == "pending"
    assert data["repository"] == "owner/repo"
    assert data["github_pr_id"] == 123
    call = temporal.start_pr_analysis_workflow.call_args
    assert call.args == (data["id"], PR_URL)
    assert call.kwargs["workflow_id"].startswith(f"pr-analysis-{data['id']}-")


async def test_create_records_pending_execution_row(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
) -> None:
    await _create(api)

    executions = (await async_db_session.execute(select(WorkflowExecution))).scalars().all()
    assert len(executions) == 1
    assert executions[0].status == "PENDING"
    assert executions[0].workflow_id == temporal.start_pr_analysis_workflow.call_args.kwargs["workflow_id"]


async def test_create_rejects_invalid_url(api: httpx.AsyncClient, temporal: MagicMock) -> None:
    response = await api.post("/review-tickets", json={"pr_url": "https://example.com/x"})

    assert response.status_code == 422
    temporal.start_pr_analysis_workflow.assert_not_called()


async def test_create_missing_pr_url(api: httpx.AsyncClient) -> None:
    response = await api.post("/review-tickets", json={"priority": "high"})
    assert response.status_code == 422


async def test_duplicate_returns_same_ticket_without_restart(
    api: httpx.AsyncClient, temporal: MagicMock
) -> None:
    first = await _create(api, priority="high")
    second = await _create(api, url=PR_URL + "/?tab=files#diff", priority="low")

    assert second["id"] == first["id"]
    assert temporal.start_pr_analysis_workflow.await_count == 1


async def test_duplicate_of_failed_ticket_restarts_ingestion(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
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
    assert temporal.start_pr_analysis_workflow.await_count == 2


async def test_start_failure_is_logged_and_recorded(
    api: httpx.AsyncClient,
    temporal: MagicMock,
    async_db_session: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    temporal.start_pr_analysis_workflow.side_effect = Exception("Temporal unavailable")

    with caplog.at_level(logging.ERROR):
        data = await _create(api)

    assert data["ingestion_status"] == "failed"
    assert data["ingestion_error"] == "start_failed"
    assert any("Failed to start PR ingestion" in r.message for r in caplog.records)
    execution = (await async_db_session.execute(select(WorkflowExecution))).scalars().one()
    assert execution.status == "FAILED"


async def test_get_review_ticket_returns_commits_and_file_count(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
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


async def test_list_review_tickets(api: httpx.AsyncClient, temporal: MagicMock) -> None:
    for i in range(3):
        await _create(api, url=f"https://github.com/owner/repo/pull/{100 + i}")

    response = await api.get("/review-tickets")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3
    assert all("ingestion_status" in t for t in data)


async def test_files_list_and_diff(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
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
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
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
    assert temporal.start_pr_analysis_workflow.await_count == 2


async def test_refresh_conflicts_while_running(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 409
    assert temporal.start_pr_analysis_workflow.await_count == 1


async def test_refresh_recovers_stale_running_by_age(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    execution = (await async_db_session.execute(select(WorkflowExecution))).scalars().one()
    execution.updated_at = datetime.utcnow() - timedelta(hours=1)
    await async_db_session.commit()

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 202
    assert temporal.start_pr_analysis_workflow.await_count == 2


async def test_refresh_recovers_when_temporal_run_is_gone(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket = await async_db_session.get(ReviewTicket, UUID(data["id"]))
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()
    temporal.is_workflow_running.return_value = False

    response = await api.post(f"/review-tickets/{data['id']}/refresh")

    assert response.status_code == 202


async def test_try_begin_ingestion_is_atomic_claim(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any
) -> None:
    data = await _create(api)
    ticket_id = UUID(data["id"])
    repo = ReviewTicketRepository(async_db_session)

    assert await repo.try_begin_ingestion(ticket_id) is True

    ticket = await async_db_session.get(ReviewTicket, ticket_id)
    ticket.ingestion_status = IngestionStatus.RUNNING
    await async_db_session.commit()

    assert await repo.try_begin_ingestion(ticket_id) is False
