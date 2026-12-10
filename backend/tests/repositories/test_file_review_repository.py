import uuid
from typing import Any

from review_pilot.models import ChangeType, ReviewTicket
from review_pilot.repositories import FileReviewRepository


async def _ticket(session: Any, url: str) -> ReviewTicket:
    ticket = ReviewTicket(pr_url=url, github_pr_id=1, repository="o/r", title="", author="")
    session.add(ticket)
    await session.flush()
    return ticket


def _row(path: str) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "file_path": path,
        "change_type": ChangeType.MODIFIED,
        "additions": 1,
        "deletions": 0,
        "previous_path": None,
        "diff": "d",
        "diff_truncated": False,
    }


async def test_get_by_ticket_and_path_applies_both_conditions(async_db_session: Any) -> None:
    repo = FileReviewRepository(async_db_session)
    t1 = await _ticket(async_db_session, "https://github.com/o/r/pull/1")
    t2 = await _ticket(async_db_session, "https://github.com/o/r/pull/2")
    await repo.upsert_files(t1.id, [_row("a.py"), _row("b.py")])
    await repo.upsert_files(t2.id, [_row("a.py")])

    assert await repo.get_by_ticket_and_path(t2.id, "b.py") is None

    found = await repo.get_by_ticket_and_path(t2.id, "a.py")
    assert found is not None and found.ticket_id == t2.id
