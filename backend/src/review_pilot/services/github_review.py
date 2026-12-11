import json
import os
import tempfile
from dataclasses import dataclass

from review_pilot.core.config import settings
from review_pilot.providers.ai import subprocess_manager


class GitHubReviewError(Exception):
    """GitHub rejected the review, or the gh CLI failed."""


@dataclass
class ReviewLineComment:
    path: str
    start_line: int
    end_line: int
    body: str


def build_review_payload(
    head_sha: str | None, event: str, summary: str, comments: list[ReviewLineComment]
) -> dict[str, object]:
    payload: dict[str, object] = {"event": event, "body": summary.strip()}
    if head_sha:
        payload["commit_id"] = head_sha
    line_comments: list[dict[str, object]] = []
    for c in comments:
        item: dict[str, object] = {"path": c.path, "line": c.end_line, "side": "RIGHT", "body": c.body}
        if c.start_line != c.end_line:
            item["start_line"] = c.start_line
            item["start_side"] = "RIGHT"
        line_comments.append(item)
    payload["comments"] = line_comments
    return payload


async def submit_review(
    repository: str,
    number: int,
    head_sha: str | None,
    event: str,
    summary: str,
    comments: list[ReviewLineComment],
) -> str | None:
    """Create one GitHub review holding every comment; returns the review's URL."""
    payload = build_review_payload(head_sha, event, summary, comments)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(payload, handle)
        path = handle.name
    try:
        result = await subprocess_manager.run_command(
            [
                settings.github_cli_path,
                "api",
                "-X",
                "POST",
                f"repos/{repository}/pulls/{number}/reviews",
                "--input",
                path,
            ],
            timeout=settings.gh_timeout_seconds,
        )
    except TimeoutError as exc:
        raise GitHubReviewError(f"GitHub CLI timed out: {exc}") from exc
    finally:
        os.unlink(path)

    if result.exit_code != 0:
        raise GitHubReviewError(result.stderr.strip() or result.stdout.strip() or "GitHub rejected the review")
    try:
        url = json.loads(result.stdout).get("html_url")
    except (json.JSONDecodeError, AttributeError):
        return None
    return url if isinstance(url, str) else None
