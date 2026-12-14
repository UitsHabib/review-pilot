import logging
import re
import shutil
from pathlib import Path

from review_pilot.core.config import settings
from review_pilot.providers.ai.subprocess_manager import subprocess_manager

logger = logging.getLogger(__name__)

GIT_TIMEOUT = 120
_REMOTE_REPO = re.compile(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$")


class WorktreeError(Exception):
    """The local checkout could not be validated or the PR worktree could not be created."""


async def _git(repo: str, *args: str, timeout: int = GIT_TIMEOUT) -> str:
    result = await subprocess_manager.run_command(["git", "-C", repo, *args], timeout=timeout)
    if result.exit_code != 0:
        raise WorktreeError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout


def worktree_root() -> Path:
    return Path(settings.worktree_root).expanduser()


def worktree_path(ticket_id: str) -> Path:
    return worktree_root() / ticket_id


async def validate_local_repo(path: str, repository: str) -> tuple[str, str]:
    """Resolve the clone and find the remote that points at `repository` (owner/name).

    Returns (resolved path, remote name); raises WorktreeError with a user-facing message.
    """
    resolved = Path(path).expanduser()
    if not resolved.is_dir():
        raise WorktreeError(f"Path does not exist or is not a folder: {path}")
    try:
        await _git(str(resolved), "rev-parse", "--is-inside-work-tree")
        remotes = await _git(str(resolved), "remote", "-v")
    except WorktreeError:
        raise WorktreeError(f"Not a git repository: {path}") from None

    wanted = repository.lower()
    for line in remotes.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        match = _REMOTE_REPO.search(parts[1])
        if match and match.group(1).lower() == wanted:
            return str(resolved), parts[0]
    raise WorktreeError(f"No remote of {path} points at {repository}")


async def create_worktree(
    local_path: str, remote: str, ticket_id: str, pr_number: int, head_sha: str | None = None
) -> str:
    """Check out the PR into a detached worktree owned by this app.

    With `head_sha` the checkout is pinned to that commit, so it matches the diff the
    ticket stored even if the PR has moved since.
    """
    dest = worktree_path(ticket_id)
    await remove_worktree(local_path, ticket_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    await _git(local_path, "fetch", remote, f"pull/{pr_number}/head", timeout=300)
    target = head_sha or "FETCH_HEAD"
    if head_sha and not await _has_commit(local_path, head_sha):
        try:
            await _git(local_path, "fetch", remote, head_sha, timeout=300)
        except WorktreeError:
            raise WorktreeError(
                f"Commit {head_sha[:7]} of PR #{pr_number} is no longer available from {remote}; "
                "refresh the ticket and try again"
            ) from None
    await _git(local_path, "worktree", "add", "--detach", str(dest), target, timeout=300)
    return str(dest)


async def _has_commit(repo: str, sha: str) -> bool:
    try:
        await _git(repo, "cat-file", "-e", f"{sha}^{{commit}}")
    except WorktreeError:
        return False
    return True


async def remove_worktree(local_path: str | None, ticket_id: str) -> None:
    """Remove the ticket's worktree; never raises."""
    dest = worktree_path(ticket_id)
    try:
        if local_path and dest.exists():
            await _git(local_path, "worktree", "remove", "--force", str(dest))
    except Exception:
        logger.warning("git worktree remove failed for %s", dest, exc_info=True)
    shutil.rmtree(dest, ignore_errors=True)
    if local_path:
        try:
            await _git(local_path, "worktree", "prune")
        except Exception:
            logger.warning("git worktree prune failed for %s", local_path, exc_info=True)


async def sweep_worktrees(known_repo_paths: list[str]) -> None:
    """Delete worktrees left behind by crashed runs and prune git's bookkeeping."""
    root = worktree_root()
    if root.is_dir():
        for child in root.iterdir():
            shutil.rmtree(child, ignore_errors=True)
    for repo in known_repo_paths:
        try:
            await _git(repo, "worktree", "prune")
        except Exception:
            logger.warning("git worktree prune failed for %s", repo, exc_info=True)
