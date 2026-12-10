import pytest
import json
from unittest.mock import AsyncMock, patch
from review_pilot.workflows.activities.github_service import (
    fetch_pr_metadata,
    parse_github_pr_url,
    GitHubPRMetadata,
)


def test_parse_github_pr_url_valid() -> None:
    """Test parsing valid GitHub PR URLs."""
    url = "https://github.com/owner/repo/pull/123"
    repo, pr_number = parse_github_pr_url(url)
    assert repo == "owner/repo"
    assert pr_number == 123


def test_parse_github_pr_url_invalid() -> None:
    """Test parsing invalid GitHub PR URLs."""
    with pytest.raises(ValueError):
        parse_github_pr_url("https://github.com/owner/repo")

    with pytest.raises(ValueError):
        parse_github_pr_url("not-a-url")


@pytest.mark.asyncio
async def test_fetch_pr_metadata_success() -> None:
    """Test fetching PR metadata with successful gh CLI response."""
    mock_response = {
        "title": "Add new feature",
        "author": {"login": "john.doe"},
        "number": 123,
        "repository": {"nameWithOwner": "owner/repo"},
        "files": [
            {"path": "src/main.py"},
            {"path": "tests/test_main.py"},
        ],
        "commits": [
            {"oid": "abc123"},
            {"oid": "def456"},
        ],
    }

    with patch("review_pilot.workflows.activities.github_service.subprocess_manager") as mock_subprocess:
        mock_subprocess.run_command = AsyncMock(
            return_value=type('ProcessResult', (), {
                'exit_code': 0,
                'stdout': json.dumps(mock_response),
                'stderr': '',
            })()
        )

        result = await fetch_pr_metadata("https://github.com/owner/repo/pull/123")

        assert isinstance(result, GitHubPRMetadata)
        assert result.title == "Add new feature"
        assert result.author == "john.doe"
        assert result.pr_number == 123
        assert result.repository == "owner/repo"
        assert len(result.files) == 2
        assert len(result.commits) == 2


@pytest.mark.asyncio
async def test_fetch_pr_metadata_gh_cli_error() -> None:
    """Test handling gh CLI errors."""
    with patch("review_pilot.workflows.activities.github_service.subprocess_manager") as mock_subprocess:
        mock_subprocess.run_command = AsyncMock(
            return_value=type('ProcessResult', (), {
                'exit_code': 1,
                'stdout': '',
                'stderr': 'Error: Not Found',
            })()
        )

        with pytest.raises(RuntimeError, match="GitHub CLI error"):
            await fetch_pr_metadata("https://github.com/owner/repo/pull/999")


@pytest.mark.asyncio
async def test_fetch_pr_metadata_invalid_url() -> None:
    """Test handling invalid PR URLs."""
    with pytest.raises(ValueError, match="Invalid GitHub PR URL"):
        await fetch_pr_metadata("not-a-valid-url")
