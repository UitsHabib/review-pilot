import uuid
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import func, select

from review_pilot.models import (
    ChangeType,
    FileReview,
    IngestionStatus,
    PRCommit,
    ReviewTicket,
    ReviewTicketStatus,
    WorkflowExecution,
)
from review_pilot.workflows.activities import github_service, persistence
from review_pilot.workflows.activities.github_service import (
    GitHubPRMetadata,
    PRCommitData,
    persist_files,
)
from review_pilot.services import merge_sync
from review_pilot.workflows.activities.persistence import persist_metadata, update_status

PR_URL = "https://github.com/owner/repo/pull/1"


@pytest.fixture
async def ticket(async_session_factory: Any) -> ReviewTicket:
    async with async_session_factory() as session:
        ticket = ReviewTicket(
            pr_url=PR_URL, github_pr_id=1, repository="owner/repo", title="", author=""
        )
        session.add(ticket)
        await session.commit()
        return ticket


@pytest.fixture(autouse=True)
def patch_session(async_session_factory: Any) -> Any:
    with (
        patch.object(persistence, "AsyncSessionLocal", async_session_factory),
        patch.object(github_service, "AsyncSessionLocal", async_session_factory),
    ):
        yield


async def _count(factory: Any, model: Any) -> int:
    async with factory() as session:
        return int(await session.scalar(select(func.count()).select_from(model)) or 0)


async def _reload(factory: Any, ticket: ReviewTicket) -> ReviewTicket:
    async with factory() as session:
        loaded = await session.get(ReviewTicket, ticket.id)
        assert loaded is not None
        return loaded


async def test_update_status_running_sets_understanding_and_started_at(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    await update_status(str(ticket.id), "wf-1", "run-1", "running", None)

    loaded = await _reload(async_session_factory, ticket)
    assert loaded.ingestion_status == IngestionStatus.RUNNING
    assert loaded.status == ReviewTicketStatus.UNDERSTANDING
    assert loaded.started_at is not None
    first_started = loaded.started_at

    await update_status(str(ticket.id), "wf-2", "run-2", "running", None)
    assert (await _reload(async_session_factory, ticket)).started_at == first_started


async def test_update_status_creates_missing_execution_row(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    await update_status(str(ticket.id), "wf-1", "run-1", "running", None)
    await update_status(str(ticket.id), "wf-1", "run-1", "completed", None)

    async with async_session_factory() as session:
        rows = (await session.execute(select(WorkflowExecution))).scalars().all()
    assert len(rows) == 1
    assert rows[0].workflow_id == "wf-1"
    assert rows[0].run_id == "run-1"
    assert rows[0].status == "COMPLETED"
    loaded = await _reload(async_session_factory, ticket)
    assert loaded.ingestion_status == IngestionStatus.COMPLETED
    assert loaded.status == ReviewTicketStatus.UNDERSTANDING


async def test_update_status_failed_records_error_on_ticket_and_execution(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    async with async_session_factory() as session:
        session.add(
            WorkflowExecution(
                ticket_id=ticket.id,
                workflow_id="wf-1",
                workflow_type="pr_analysis",
                status="PENDING",
            )
        )
        await session.commit()

    await update_status(str(ticket.id), "wf-1", "run-1", "failed", "not_found")

    loaded = await _reload(async_session_factory, ticket)
    assert loaded.ingestion_status == IngestionStatus.FAILED
    assert loaded.ingestion_error == "not_found"
    async with async_session_factory() as session:
        execution = (await session.execute(select(WorkflowExecution))).scalars().one()
    assert execution.status == "FAILED"
    assert execution.run_id == "run-1"


async def test_persist_metadata_is_idempotent(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    metadata = GitHubPRMetadata(
        title="Title",
        author="john",
        pr_number=42,
        repository="owner/repo",
        description="desc",
        additions=5,
        deletions=1,
        head_sha="abc",
        commits=[
            PRCommitData(sha="c1", message="one", author="john"),
            PRCommitData(sha="c2", message="two", author="jane"),
        ],
    )

    await persist_metadata(str(ticket.id), metadata)
    await persist_metadata(str(ticket.id), metadata)

    loaded = await _reload(async_session_factory, ticket)
    assert (loaded.title, loaded.github_pr_id, loaded.head_sha) == ("Title", 42, "abc")
    assert (loaded.additions, loaded.deletions, loaded.description) == (5, 1, "desc")
    assert await _count(async_session_factory, PRCommit) == 2


async def test_persist_metadata_completes_merged_pr(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    metadata = GitHubPRMetadata(
        title="T", author="a", pr_number=1, repository="o/r", merged_at="2026-01-01T00:00:00Z"
    )

    await persist_metadata(str(ticket.id), metadata)

    loaded = await _reload(async_session_factory, ticket)
    assert loaded.status == ReviewTicketStatus.COMPLETED
    assert loaded.completed_at is not None


async def test_sync_merged_tickets_completes_only_merged(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    async with async_session_factory() as session:
        row = await session.get(ReviewTicket, ticket.id)
        assert row is not None
        row.ingestion_status = IngestionStatus.COMPLETED
        await session.commit()

    async def merged(url: str) -> bool:
        return True

    async def open_pr(url: str) -> bool:
        return False

    with (
        patch.object(merge_sync, "AsyncSessionLocal", async_session_factory),
        patch.object(merge_sync, "_is_merged", open_pr),
    ):
        assert await merge_sync.sync_merged_tickets() == 0
    assert (await _reload(async_session_factory, ticket)).status != ReviewTicketStatus.COMPLETED

    with (
        patch.object(merge_sync, "AsyncSessionLocal", async_session_factory),
        patch.object(merge_sync, "_is_merged", merged),
    ):
        assert await merge_sync.sync_merged_tickets() == 1
    loaded = await _reload(async_session_factory, ticket)
    assert loaded.status == ReviewTicketStatus.COMPLETED and loaded.completed_at is not None


class _Gh:
    def __init__(self, files: list[dict[str, Any]]) -> None:
        self.files = files

    async def __call__(self, endpoint: str) -> list[dict[str, Any]]:
        return self.files


def _gh_file(name: str, patch_text: str = "p") -> dict[str, Any]:
    return {
        "filename": name,
        "status": "modified",
        "additions": 1,
        "deletions": 1,
        "patch": patch_text,
    }


async def test_persist_files_idempotent_and_deletes_stale_files(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    with patch.object(github_service, "_gh_paginated", _Gh([_gh_file("a.py"), _gh_file("b.py")])):
        first = await persist_files(str(ticket.id), PR_URL)
        again = await persist_files(str(ticket.id), PR_URL)
    assert (first.created, again.created, again.updated) == (2, 0, 2)
    assert await _count(async_session_factory, FileReview) == 2

    with patch.object(
        github_service, "_gh_paginated", _Gh([_gh_file("b.py", "new"), _gh_file("c.py")])
    ):
        result = await persist_files(str(ticket.id), PR_URL)

    assert (result.created, result.updated, result.deleted) == (1, 1, 1)
    async with async_session_factory() as session:
        files = {
            f.file_path: f for f in (await session.execute(select(FileReview))).scalars().all()
        }
    assert set(files) == {"b.py", "c.py"}
    assert files["b.py"].diff == "new"
    assert files["b.py"].change_type == ChangeType.MODIFIED


async def test_started_at_not_overwritten_by_later_stages(
    async_session_factory: Any, ticket: ReviewTicket
) -> None:
    async with async_session_factory() as session:
        loaded = await session.get(ReviewTicket, ticket.id)
        assert loaded is not None
        past = datetime.utcnow() - timedelta(days=1)
        loaded.started_at = past
        await session.commit()

    await update_status(str(ticket.id), "wf", str(uuid.uuid4()), "running", None)

    assert (await _reload(async_session_factory, ticket)).started_at == past
