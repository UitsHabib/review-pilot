import json
from dataclasses import dataclass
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


async def fetch_pr_metadata(pr_url: str) -> GitHubPRMetadata:
    """Fetch PR metadata using GitHub CLI."""
    try:
        result = await subprocess_manager.run_command(
            [settings.github_cli_path, "pr", "view", pr_url, "--json",
             "title,author,number,repository,files,commits"],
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
