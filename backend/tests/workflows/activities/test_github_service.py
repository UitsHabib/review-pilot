import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from review_pilot.core.config import settings
from review_pilot.core.exceptions import ApplicationError
from review_pilot.workflows.activities import github_service
from review_pilot.workflows.activities.github_service import (
    GitHubPRMetadata,
    classify_gh_error,
    fetch_pr_metadata,
    parse_github_pr_url,
    persist_files,
)

PR_URL = "https://github.com/owner/repo/pull/123"
TICKET_ID = "11111111-1111-1111-1111-111111111111"


class FakeResult:
    def __init__(self, stdout: str = "", stderr: str = "", exit_code: int = 0) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.exit_code = exit_code


@pytest.fixture
def run_command() -> Any:
    with patch.object(github_service, "subprocess_manager") as mock:
        mock.run_command = AsyncMock()
        yield mock.run_command


@pytest.fixture
def upsert() -> Any:
    captured: dict[str, Any] = {}

    class FakeRepo:
        def __init__(self, session: Any) -> None:
            pass

        async def upsert_files(self, ticket_id: Any, rows: list[dict[str, Any]]) -> tuple[int, int, int]:
            captured["rows"] = rows
            return len(rows), 0, 0

    class FakeSession:
        async def __aenter__(self) -> "FakeSession":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def commit(self) -> None:
            return None

    with (
        patch.object(github_service, "FileReviewRepository", FakeRepo),
        patch.object(github_service, "AsyncSessionLocal", lambda: FakeSession()),
    ):
        yield captured


def _metadata_json(commits: list[dict[str, Any]] | None = None) -> str:
    return json.dumps(
        {
            "title": "Add feature",
            "body": "Details",
            "author": {"login": "john"},
            "number": 123,
            "additions": 10,
            "deletions": 2,
            "headRefOid": "abc",
            "commits": commits
            if commits is not None
            else [
                {
                    "oid": "c1",
                    "messageHeadline": "First",
                    "messageBody": "body",
                    "authors": [{"login": "john"}],
                }
            ],
        }
    )


def test_parse_github_pr_url() -> None:
    assert parse_github_pr_url(PR_URL) == ("owner/repo", 123)
    assert parse_github_pr_url("https://github.com/owner/repo/pull/5/files?x=1") == (
        "owner/repo",
        5,
    )
    for bad in ("https://github.com/owner/repo", "not-a-url"):
        with pytest.raises(ValueError):
            parse_github_pr_url(bad)


@pytest.mark.parametrize(
    ("stderr", "code"),
    [
        ("GraphQL: Could not resolve to a PullRequest", "not_found"),
        ("gh: Not Found (HTTP 404)", "not_found"),
        ("To get started with GitHub CLI, please run: gh auth login", "auth"),
        ("HTTP 401: Bad credentials", "auth"),
        ("HTTP 403: Resource not accessible", "auth"),
        ("API rate limit exceeded", "rate_limited"),
        ("HTTP 429", "rate_limited"),
        ("HTTP 403: API rate limit exceeded", "rate_limited"),
    ],
)
def test_classify_gh_error(stderr: str, code: str) -> None:
    result = classify_gh_error(stderr)
    assert result is not None and result.value == code


def test_classify_gh_error_unrecognised() -> None:
    assert classify_gh_error("something odd") is None


async def test_fetch_pr_metadata_success(run_command: AsyncMock) -> None:
    run_command.return_value = FakeResult(stdout=_metadata_json())

    result = await fetch_pr_metadata(PR_URL)

    assert isinstance(result, GitHubPRMetadata)
    assert result.title == "Add feature"
    assert result.description == "Details"
    assert result.author == "john"
    assert result.repository == "owner/repo"
    assert (result.additions, result.deletions, result.head_sha) == (10, 2, "abc")
    assert result.commits[0].sha == "c1"
    assert result.commits[0].message == "First\n\nbody"

    cmd = run_command.call_args.args[0]
    assert cmd[1:4] == ["pr", "view", PR_URL]
    fields = cmd[cmd.index("--json") + 1].split(",")
    assert "repository" not in fields
    assert run_command.call_args.kwargs["timeout"] == settings.gh_timeout_seconds


async def test_fetch_pr_metadata_paginates_commits_at_limit(run_command: AsyncMock) -> None:
    capped = [{"oid": f"c{i}", "messageHeadline": "m", "authors": []} for i in range(100)]
    page = [
        {"sha": f"s{i}", "commit": {"message": "msg", "author": {"name": "N"}}, "author": None}
        for i in range(150)
    ]
    run_command.side_effect = [
        FakeResult(stdout=_metadata_json(capped)),
        FakeResult(stdout=json.dumps([page[:100], page[100:]])),
    ]

    result = await fetch_pr_metadata(PR_URL)

    assert len(result.commits) == 150
    assert result.commits[0].author == "N"
    assert "repos/owner/repo/pulls/123/commits" in run_command.call_args.args[0]


@pytest.mark.parametrize(
    ("stderr", "code"),
    [
        ("Could not resolve to a PullRequest", "not_found"),
        ("gh auth login required", "auth"),
        ("API rate limit exceeded", "rate_limited"),
    ],
)
async def test_classified_errors_are_non_retryable(
    run_command: AsyncMock, stderr: str, code: str
) -> None:
    run_command.return_value = FakeResult(stderr=stderr, exit_code=1)

    with pytest.raises(ApplicationError) as exc_info:
        await fetch_pr_metadata(PR_URL)

    assert exc_info.value.type == code
    assert exc_info.value.non_retryable is True


async def test_unclassified_error_is_retryable_unknown(run_command: AsyncMock) -> None:
    run_command.return_value = FakeResult(stderr="weird failure", exit_code=1)

    with pytest.raises(ApplicationError) as exc_info:
        await fetch_pr_metadata(PR_URL)

    assert exc_info.value.type == "unknown"
    assert exc_info.value.non_retryable is False


async def test_timeout_is_retryable(run_command: AsyncMock) -> None:
    run_command.side_effect = TimeoutError("exceeded")

    with pytest.raises(ApplicationError) as exc_info:
        await fetch_pr_metadata(PR_URL)

    assert exc_info.value.type == "timeout"
    assert exc_info.value.non_retryable is False


async def test_invalid_json_is_retryable_unknown(run_command: AsyncMock) -> None:
    run_command.return_value = FakeResult(stdout="not json")

    with pytest.raises(ApplicationError) as exc_info:
        await fetch_pr_metadata(PR_URL)

    assert exc_info.value.type == "unknown"
    assert exc_info.value.non_retryable is False


async def test_invalid_url_is_non_retryable() -> None:
    with pytest.raises(ApplicationError) as exc_info:
        await fetch_pr_metadata("not-a-valid-url")

    assert exc_info.value.type == "invalid_url"
    assert exc_info.value.non_retryable is True


async def test_persist_files_maps_rows(run_command: AsyncMock, upsert: dict[str, Any]) -> None:
    pages = [
        [
            {"filename": "a.py", "status": "added", "additions": 3, "deletions": 0, "patch": "@@ +x"},
            {"filename": "b.py", "status": "removed", "additions": 0, "deletions": 4, "patch": "@@ -x"},
        ],
        [
            {
                "filename": "new.py",
                "previous_filename": "old.py",
                "status": "renamed",
                "additions": 0,
                "deletions": 0,
            },
            {"filename": "c.py", "status": "copied", "additions": 1, "deletions": 1, "patch": "p"},
        ],
    ]
    run_command.return_value = FakeResult(stdout=json.dumps(pages))

    result = await persist_files(TICKET_ID, PR_URL)

    rows = {row["file_path"]: row for row in upsert["rows"]}
    assert rows["a.py"]["change_type"].value == "added"
    assert rows["b.py"]["change_type"].value == "removed"
    assert rows["c.py"]["change_type"].value == "modified"
    assert rows["new.py"]["change_type"].value == "renamed"
    assert rows["new.py"]["previous_path"] == "old.py"
    assert rows["new.py"]["diff"] is None
    assert rows["new.py"]["diff_truncated"] is False
    assert result.created == 4
    assert "--paginate" in run_command.call_args.args[0]


async def test_persist_files_falls_back_without_slurp(
    run_command: AsyncMock, upsert: dict[str, Any]
) -> None:
    page1 = [{"filename": "a.py", "status": "added", "additions": 1, "deletions": 0, "patch": "x"}]
    page2 = [{"filename": "b.py", "status": "added", "additions": 1, "deletions": 0, "patch": "y"}]
    run_command.side_effect = [
        FakeResult(stderr="unknown flag: --slurp", exit_code=1),
        FakeResult(stdout=json.dumps(page1) + json.dumps(page2)),
    ]

    await persist_files(TICKET_ID, PR_URL)

    assert {row["file_path"] for row in upsert["rows"]} == {"a.py", "b.py"}
    assert "--slurp" not in run_command.call_args.args[0]


async def test_persist_files_truncates_on_utf8_boundary(
    run_command: AsyncMock, upsert: dict[str, Any]
) -> None:
    patch_text = "é" * 10  # 2 bytes each
    run_command.return_value = FakeResult(
        stdout=json.dumps(
            [[{"filename": "a.py", "status": "added", "additions": 1, "deletions": 0, "patch": patch_text}]]
        )
    )

    with patch.object(settings, "max_diff_bytes", 5):
        result = await persist_files(TICKET_ID, PR_URL)

    row = upsert["rows"][0]
    assert row["diff"] == "éé"
    assert row["diff_truncated"] is True
    assert result.truncated == 1
