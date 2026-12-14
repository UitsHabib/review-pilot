from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from review_pilot.analysis import worktree
from review_pilot.analysis.worktree import WorktreeError, create_worktree


def _git_calls(mock: AsyncMock) -> list[tuple[str, ...]]:
    return [call.args[1:] for call in mock.await_args_list]


@pytest.fixture
def git(tmp_path: Path) -> Iterator[AsyncMock]:
    with (
        patch.object(worktree, "_git", AsyncMock(return_value="")) as mock,
        patch.object(worktree, "remove_worktree", AsyncMock()),
        patch.object(worktree, "worktree_root", return_value=tmp_path),
    ):
        yield mock


async def test_checkout_is_pinned_to_the_stored_head(git: AsyncMock) -> None:
    await create_worktree("/repo", "origin", "t1", 7, "abc123")

    calls = _git_calls(git)
    assert calls[-1][:3] == ("worktree", "add", "--detach") and calls[-1][-1] == "abc123"
    assert ("fetch", "origin", "abc123") not in calls


async def test_without_a_head_the_latest_pr_head_is_checked_out(git: AsyncMock) -> None:
    await create_worktree("/repo", "origin", "t1", 7)

    assert _git_calls(git)[-1][-1] == "FETCH_HEAD"


async def test_missing_commit_is_fetched_by_sha(git: AsyncMock) -> None:
    async def fake(repo: str, *args: str, **kwargs: object) -> str:
        if args[0] == "cat-file":
            raise WorktreeError("missing")
        return ""

    git.side_effect = fake
    await create_worktree("/repo", "origin", "t1", 7, "abc123")

    assert ("fetch", "origin", "abc123") in _git_calls(git)


async def test_unavailable_commit_reports_a_refresh_hint(git: AsyncMock) -> None:
    async def fake(repo: str, *args: str, **kwargs: object) -> str:
        if args[0] == "cat-file" or args[-1] == "abc123":
            raise WorktreeError("nope")
        return ""

    git.side_effect = fake
    with pytest.raises(WorktreeError, match="refresh"):
        await create_worktree("/repo", "origin", "t1", 7, "abc123")
