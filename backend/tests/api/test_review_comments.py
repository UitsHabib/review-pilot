from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from review_pilot.services.github_review import (
    GitHubReviewError,
    ReviewLineComment,
    build_review_payload,
)
from tests.api.test_review_tickets import _ready_ticket, api, temporal  # noqa: F401


async def test_review_comments_draft_and_submit(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any  # noqa: F811
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    created = await api.post(
        f"/review-tickets/{ticket_id}/comments",
        json={"file_path": "a.py", "start_line": 3, "end_line": 5, "body": "Why?"},
    )
    assert created.status_code == 201
    comment_id = created.json()["id"]

    bad = await api.post(
        f"/review-tickets/{ticket_id}/comments",
        json={"file_path": "a.py", "start_line": 5, "end_line": 3, "body": "x"},
    )
    assert bad.status_code == 422

    edited = await api.patch(
        f"/review-tickets/{ticket_id}/comments/{comment_id}", json={"body": "Why this?"}
    )
    assert edited.json()["body"] == "Why this?"

    unconfirmed = await api.post(f"/review-tickets/{ticket_id}/review/submit", json={})
    assert unconfirmed.status_code == 409

    with patch(
        "review_pilot.api.routes.review_comments.submit_review",
        new=AsyncMock(return_value="https://github.com/owner/repo/pull/123#pullrequestreview-1"),
    ) as submit:
        response = await api.post(
            f"/review-tickets/{ticket_id}/review/submit",
            json={"event": "REQUEST_CHANGES", "summary": "Please fix", "confirmed": True},
        )
    assert response.status_code == 200 and response.json()["posted"] == 1
    args = submit.await_args.args
    assert args[0] == "owner/repo" and args[1] == 123 and args[3] == "REQUEST_CHANGES"
    assert [(c.path, c.start_line, c.end_line) for c in args[5]] == [("a.py", 3, 5)]

    listed = (await api.get(f"/review-tickets/{ticket_id}/comments")).json()
    assert listed[0]["posted_at"] is not None
    assert listed[0]["github_url"].endswith("pullrequestreview-1")
    locked = await api.delete(f"/review-tickets/{ticket_id}/comments/{comment_id}")
    assert locked.status_code == 409


async def test_review_submit_surfaces_github_errors(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any  # noqa: F811
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    await api.post(
        f"/review-tickets/{ticket_id}/comments",
        json={"file_path": "a.py", "start_line": 1, "end_line": 1, "body": "x"},
    )
    with patch(
        "review_pilot.api.routes.review_comments.submit_review",
        new=AsyncMock(side_effect=GitHubReviewError("Can not request changes on your own pull request")),
    ):
        response = await api.post(
            f"/review-tickets/{ticket_id}/review/submit", json={"confirmed": True}
        )
    assert response.status_code == 502
    assert "own pull request" in response.json()["detail"]
    still_pending = (await api.get(f"/review-tickets/{ticket_id}/comments")).json()
    assert still_pending[0]["posted_at"] is None


def test_build_review_payload_uses_right_side_and_ranges() -> None:
    payload = build_review_payload(
        "abc",
        "COMMENT",
        " hi ",
        [ReviewLineComment("a.py", 2, 2, "one"), ReviewLineComment("b.py", 4, 6, "two")],
    )
    assert payload["commit_id"] == "abc" and payload["body"] == "hi"
    single, multi = payload["comments"]  # type: ignore[misc]
    assert single == {"path": "a.py", "line": 2, "side": "RIGHT", "body": "one"}
    assert multi["start_line"] == 4 and multi["line"] == 6 and multi["start_side"] == "RIGHT"


async def test_delete_ticket_removes_it_and_its_comments(
    api: httpx.AsyncClient, temporal: MagicMock, async_db_session: Any  # noqa: F811
) -> None:
    ticket_id = await _ready_ticket(api, async_db_session)
    await api.post(
        f"/review-tickets/{ticket_id}/comments",
        json={"file_path": "a.py", "start_line": 1, "end_line": 1, "body": "x"},
    )

    assert (await api.delete(f"/review-tickets/{ticket_id}")).status_code == 204
    assert (await api.get(f"/review-tickets/{ticket_id}")).status_code == 404
    assert (await api.delete(f"/review-tickets/{ticket_id}")).status_code == 404
