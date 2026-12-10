import json
import re
from dataclasses import dataclass
from temporalio import activity
from review_pilot.providers.ai import subprocess_manager
from review_pilot.core.config import settings


@dataclass
class GitHubPRMetadata:
    title: str
    author: str
    pr_number: int
    repository: str
    files: list[str]
    commits: list[str]


def parse_github_pr_url(pr_url: str) -> tuple[str, int]:
    """Parse GitHub PR URL to extract owner, repo, and PR number.

    Expects URLs like: https://github.com/owner/repo/pull/123
    Returns: (owner/repo, pr_number)
    """
    match = re.match(
        r'https://github\.com/([^/]+)/([^/]+)/pull/(\d+)',
        pr_url
    )
    if not match:
        raise ValueError(f"Invalid GitHub PR URL: {pr_url}")

    owner, repo, pr_number = match.groups()
    return f"{owner}/{repo}", int(pr_number)


@activity.defn
async def fetch_pr_metadata(pr_url: str) -> GitHubPRMetadata:
    """Fetch PR metadata using GitHub CLI."""
    repo, pr_number = parse_github_pr_url(pr_url)

    try:
        result = await subprocess_manager.run_command(
            [
                settings.github_cli_path,
                "pr",
                "view",
                str(pr_number),
                "--repo",
                repo,
                "--json",
                "title,author,number,repository,files,commits",
            ],
            timeout=60,
        )

        if result.exit_code != 0:
            raise RuntimeError(f"GitHub CLI error: {result.stderr}")

        data = json.loads(result.stdout)
        return GitHubPRMetadata(
            title=data.get("title", ""),
            author=data.get("author", {}).get("login", "unknown"),
            pr_number=data.get("number", 0),
            repository=data.get("repository", {}).get("nameWithOwner", ""),
            files=[f.get("path", "") for f in data.get("files", [])],
            commits=[c.get("oid", "") for c in data.get("commits", [])],
        )
    except Exception as e:
        raise RuntimeError(f"Failed to fetch PR metadata: {str(e)}")
