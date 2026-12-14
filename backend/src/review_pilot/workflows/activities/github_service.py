import json
import re
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from temporalio import activity
from temporalio.exceptions import ApplicationError

from review_pilot.core.config import settings
from review_pilot.core.exceptions import IngestionErrorCode
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import ChangeType
from review_pilot.providers.ai import subprocess_manager
from review_pilot.repositories import FileReviewRepository

# `gh pr view --json commits` returns at most this many commits.
GH_PR_VIEW_COMMIT_LIMIT = 100

_PR_URL_RE = re.compile(r"https://(?i:github\.com)/([^/]+)/([^/]+)/pull/(\d+)(?:[/?#].*)?$")

_CHANGE_TYPES = {
    "added": "added",
    "removed": "removed",
    "renamed": "renamed",
    "modified": "modified",
    "changed": "modified",
    "copied": "modified",
    "unchanged": "modified",
}


@dataclass
class PRCommitData:
    sha: str
    message: str
    author: str


@dataclass
class GitHubPRMetadata:
    title: str
    author: str
    pr_number: int
    repository: str
    description: str = ""
    additions: int = 0
    deletions: int = 0
    head_sha: str = ""
    merged_at: str | None = None
    commits: list[PRCommitData] = field(default_factory=list)


@dataclass
class PersistFilesResult:
    created: int
    updated: int
    deleted: int
    truncated: int


def parse_github_pr_url(pr_url: str) -> tuple[str, int]:
    """Parse GitHub PR URL to extract owner, repo, and PR number.

    Expects URLs like: https://github.com/owner/repo/pull/123
    Returns: (owner/repo, pr_number)
    """
    match = _PR_URL_RE.match(pr_url)
    if not match:
        raise ValueError(f"Invalid GitHub PR URL: {pr_url}")

    owner, repo, pr_number = match.groups()
    return f"{owner}/{repo}", int(pr_number)


def classify_gh_error(stderr: str) -> IngestionErrorCode | None:
    """Map gh stderr to a non-retryable error code, or None when unrecognised."""
    text = stderr.lower()
    if "rate limit" in text or "http 429" in text:
        return IngestionErrorCode.RATE_LIMITED
    if "could not resolve" in text or "404" in text or "not found" in text:
        return IngestionErrorCode.NOT_FOUND
    if "auth login" in text or "http 401" in text or "http 403" in text or "bad credentials" in text:
        return IngestionErrorCode.AUTH
    return None


def _parse_pr_url_or_raise(pr_url: str) -> tuple[str, int]:
    try:
        return parse_github_pr_url(pr_url)
    except ValueError as exc:
        raise ApplicationError(
            str(exc), type=IngestionErrorCode.INVALID_URL.value, non_retryable=True
        ) from exc


async def _run_gh(args: list[str]) -> str:
    """Run gh and return stdout, raising classified ApplicationErrors on failure."""
    try:
        result = await subprocess_manager.run_command(
            [settings.github_cli_path, *args], timeout=settings.gh_timeout_seconds
        )
    except TimeoutError as exc:
        raise ApplicationError(
            f"GitHub CLI timed out: {exc}", type=IngestionErrorCode.TIMEOUT.value
        ) from exc

    if result.exit_code != 0:
        code = classify_gh_error(result.stderr)
        message = f"GitHub CLI error: {result.stderr.strip()}"
        if code is not None:
            raise ApplicationError(message, type=code.value, non_retryable=True)
        raise ApplicationError(message, type=IngestionErrorCode.UNKNOWN.value)
    return result.stdout


def _decode_json_values(text: str) -> list[Any]:
    """Decode one or more concatenated JSON documents (gh --paginate output)."""
    decoder = json.JSONDecoder()
    values: list[Any] = []
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index].isspace():
            index += 1
        if index >= length:
            break
        value, index = decoder.raw_decode(text, index)
        values.append(value)
    return values


def _flatten_pages(values: list[Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for value in values:
        if isinstance(value, list):
            for item in value:
                if isinstance(item, list):
                    items.extend(item)
                else:
                    items.append(item)
        else:
            items.append(value)
    return items


async def _gh_paginated(endpoint: str) -> list[dict[str, Any]]:
    try:
        stdout = await _run_gh(["api", endpoint, "--paginate", "--slurp"])
    except ApplicationError as exc:
        # Older gh versions do not know --slurp.
        if "unknown flag" not in str(exc).lower():
            raise
        stdout = await _run_gh(["api", endpoint, "--paginate"])
    try:
        return _flatten_pages(_decode_json_values(stdout))
    except json.JSONDecodeError as exc:
        raise ApplicationError(
            f"Invalid JSON from GitHub CLI: {exc}", type=IngestionErrorCode.UNKNOWN.value
        ) from exc


def _commit_from_view(raw: dict[str, Any]) -> PRCommitData:
    authors = raw.get("authors") or []
    author = ""
    if authors:
        author = authors[0].get("login") or authors[0].get("name") or ""
    headline = raw.get("messageHeadline", "")
    body = raw.get("messageBody", "")
    message = f"{headline}\n\n{body}".strip() if body else headline
    return PRCommitData(sha=raw.get("oid", ""), message=message, author=author or "unknown")


def _commit_from_api(raw: dict[str, Any]) -> PRCommitData:
    commit = raw.get("commit") or {}
    author = (raw.get("author") or {}).get("login") or (commit.get("author") or {}).get(
        "name", ""
    )
    return PRCommitData(
        sha=raw.get("sha", ""), message=commit.get("message", ""), author=author or "unknown"
    )


@activity.defn
async def fetch_pr_metadata(pr_url: str) -> GitHubPRMetadata:
    """Fetch PR metadata and commits using the GitHub CLI."""
    repo, pr_number = _parse_pr_url_or_raise(pr_url)

    stdout = await _run_gh(
        [
            "pr",
            "view",
            pr_url,
            "--json",
            "title,body,author,number,additions,deletions,headRefOid,commits,mergedAt",
        ]
    )
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise ApplicationError(
            f"Invalid JSON from GitHub CLI: {exc}", type=IngestionErrorCode.UNKNOWN.value
        ) from exc

    commits = [_commit_from_view(c) for c in data.get("commits") or []]
    if len(commits) >= GH_PR_VIEW_COMMIT_LIMIT:
        raw_commits = await _gh_paginated(f"repos/{repo}/pulls/{pr_number}/commits")
        commits = [_commit_from_api(c) for c in raw_commits]

    return GitHubPRMetadata(
        title=data.get("title") or "",
        author=(data.get("author") or {}).get("login") or "unknown",
        pr_number=data.get("number") or pr_number,
        repository=repo,
        description=data.get("body") or "",
        additions=data.get("additions") or 0,
        deletions=data.get("deletions") or 0,
        head_sha=data.get("headRefOid") or "",
        merged_at=data.get("mergedAt") or None,
        commits=commits,
    )


async def fetch_head_sha(pr_url: str) -> str:
    """The PR's current head commit, read live from GitHub."""
    _parse_pr_url_or_raise(pr_url)
    stdout = await _run_gh(["pr", "view", pr_url, "--json", "headRefOid"])
    try:
        return str(json.loads(stdout).get("headRefOid") or "")
    except json.JSONDecodeError as exc:
        raise ApplicationError(
            f"Invalid JSON from GitHub CLI: {exc}", type=IngestionErrorCode.UNKNOWN.value
        ) from exc


def _truncate_utf8(text: str, max_bytes: int) -> tuple[str, bool]:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False
    return encoded[:max_bytes].decode("utf-8", errors="ignore"), True


def _file_row(raw: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    patch = raw.get("patch")
    diff: str | None = None
    truncated = False
    if patch is not None:
        diff, truncated = _truncate_utf8(patch, max_bytes)
    return {
        "file_path": raw["filename"],
        "change_type": _CHANGE_TYPES.get(raw.get("status", "modified"), "modified"),
        "additions": raw.get("additions", 0),
        "deletions": raw.get("deletions", 0),
        "previous_path": raw.get("previous_filename"),
        "diff": diff,
        "diff_truncated": truncated,
    }


@activity.defn
async def persist_files(ticket_id: str, pr_url: str) -> PersistFilesResult:
    """Fetch the PR's files (GitHub caps this endpoint at 3000) and store them.

    Diffs go straight to the database so they never enter Temporal history.
    """
    repo, pr_number = _parse_pr_url_or_raise(pr_url)
    raw_files = await _gh_paginated(f"repos/{repo}/pulls/{pr_number}/files")

    rows = [_file_row(raw, settings.max_diff_bytes) for raw in raw_files]
    for row in rows:
        row["change_type"] = ChangeType(row["change_type"])

    async with AsyncSessionLocal() as session:
        created, updated, deleted = await FileReviewRepository(session).upsert_files(
            UUID(ticket_id), rows
        )
        await session.commit()

    return PersistFilesResult(
        created=created,
        updated=updated,
        deleted=deleted,
        truncated=sum(1 for row in rows if row["diff_truncated"]),
    )
