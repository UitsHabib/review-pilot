from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from review_pilot.core.exceptions import ApplicationError
from review_pilot.models import IngestionStatus, ReviewTicket
from review_pilot.services.freshness import ensure_fresh

MODULE = "review_pilot.services.freshness"


async def _ticket(session: Any, head_sha: str | None) -> ReviewTicket:
    ticket = ReviewTicket(
        pr_url="https://github.com/o/r/pull/1",
        github_pr_id=1,
        repository="o/r",
        title="",
        author="",
        head_sha=head_sha,
        ingestion_status=IngestionStatus.COMPLETED,
    )
    session.add(ticket)
    await session.commit()
    return ticket


@pytest.fixture
def sync() -> Any:
    with (
        patch(f"{MODULE}.fetch_head_sha", AsyncMock()) as head,
        patch(f"{MODULE}.fetch_pr_metadata", AsyncMock()) as metadata,
        patch(f"{MODULE}.persist_metadata", AsyncMock()) as persist_metadata,
        patch(f"{MODULE}.persist_files", AsyncMock()) as persist_files,
    ):
        yield head, metadata, persist_metadata, persist_files


async def test_unchanged_head_skips_the_sync(async_db_session: Any, sync: Any) -> None:
    head, metadata, _, persist_files = sync
    head.return_value = "abc"
    ticket = await _ticket(async_db_session, "abc")

    assert await ensure_fresh(ticket, async_db_session) is False

    metadata.assert_not_awaited()
    persist_files.assert_not_awaited()


@pytest.mark.parametrize("stored", ["old", None])
async def test_moved_or_unknown_head_re_ingests(
    async_db_session: Any, sync: Any, stored: str | None
) -> None:
    head, metadata, persist_metadata, persist_files = sync
    head.return_value = "new"
    ticket = await _ticket(async_db_session, stored)

    assert await ensure_fresh(ticket, async_db_session) is True

    persist_metadata.assert_awaited_once_with(str(ticket.id), metadata.return_value)
    persist_files.assert_awaited_once_with(str(ticket.id), ticket.pr_url)
    assert ticket.ingestion_status == IngestionStatus.COMPLETED


async def test_failed_sync_is_refused_and_marks_ingestion_failed(
    async_db_session: Any, sync: Any
) -> None:
    head, _, _, persist_files = sync
    head.return_value = "new"
    persist_files.side_effect = ApplicationError("boom", type="timeout")
    ticket = await _ticket(async_db_session, "old")

    with pytest.raises(HTTPException) as excinfo:
        await ensure_fresh(ticket, async_db_session)

    assert excinfo.value.status_code == 502
    assert ticket.ingestion_status == IngestionStatus.FAILED
    assert ticket.ingestion_error == "timeout"


async def test_unreadable_head_is_refused_without_touching_ingestion(
    async_db_session: Any, sync: Any
) -> None:
    head, *_ = sync
    head.side_effect = ApplicationError("gh down", type="unknown")
    ticket = await _ticket(async_db_session, "old")

    with pytest.raises(HTTPException) as excinfo:
        await ensure_fresh(ticket, async_db_session)

    assert excinfo.value.status_code == 502
    assert ticket.ingestion_status == IngestionStatus.COMPLETED
