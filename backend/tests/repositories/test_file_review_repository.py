import uuid
from typing import Any

from review_pilot.models import ChangeType, FileAnalysisStatus, FileReviewStatus, ReviewTicket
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


async def test_changed_diff_resets_stale_review_results(async_db_session: Any) -> None:
    repo = FileReviewRepository(async_db_session)
    ticket = await _ticket(async_db_session, "https://github.com/o/r/pull/3")
    await repo.upsert_files(ticket.id, [_row("a.py"), _row("b.py")])
    for row in await repo.get_all_by_ticket(ticket.id):
        row.status = FileReviewStatus.REVIEWED
        row.risk_score = 0.9
        row.rationale = "old"
        row.analysis_status = FileAnalysisStatus.COMPLETED
    await async_db_session.flush()

    await repo.upsert_files(ticket.id, [{**_row("a.py"), "diff": "new"}, _row("b.py")])

    changed = await repo.get_by_ticket_and_path(ticket.id, "a.py")
    kept = await repo.get_by_ticket_and_path(ticket.id, "b.py")
    assert changed is not None and kept is not None
    assert (changed.status, changed.risk_score, changed.rationale, changed.analysis_status) == (
        FileReviewStatus.NOT_REVIEWED,
        0.0,
        None,
        FileAnalysisStatus.PENDING,
    )
    assert (kept.status, kept.risk_score, kept.analysis_status) == (
        FileReviewStatus.REVIEWED,
        0.9,
        FileAnalysisStatus.COMPLETED,
    )
