import asyncio
import logging
import os
import subprocess
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# If this backend process was itself started from inside a Claude Code session, these leak into
# every spawned subprocess and make an AI provider call behave as a nested child of whatever
# account/session launched the backend, instead of a fresh one. Stripped before any explicit
# `env` override (e.g. a per-account CLAUDE_CONFIG_DIR) is applied.
AMBIENT_CLAUDE_SESSION_VAR_PREFIXES = ("CLAUDE", "AI_AGENT")


def _base_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items()
            if not any(k.startswith(p) for p in AMBIENT_CLAUDE_SESSION_VAR_PREFIXES)}


@dataclass
class ProcessResult:
    stdout: str
    stderr: str
    exit_code: int


def _run_in_thread(
    cmd: list[str],
    timeout: int,
    cwd: Optional[str],
    env: dict[str, str],
    stdin: Optional[bytes],
) -> tuple[bytes, bytes, int]:
    """Blocking twin of the asyncio subprocess calls in `run_command`, for a worker thread."""
    process = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if stdin is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
        env=env,
    )
    try:
        stdout, stderr = process.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        # Not `subprocess.run`: on Windows it then waits for the pipes to close, which a
        # grandchild can delay far past the timeout (Git for Windows' git.exe is a wrapper).
        process.kill()
        process.wait(timeout=5)
        raise
    return stdout, stderr, process.returncode


class SubprocessManager:
    async def run_command(
        self,
        cmd: list[str],
        timeout: int = 300,
        cwd: Optional[str] = None,
        env: Optional[dict[str, str]] = None,
        stdin_text: Optional[str] = None,
    ) -> ProcessResult:
        """Run command asynchronously with timeout and proper cleanup.

        `env` is merged over the current environment; `stdin_text` is piped to the process.
        """
        if not isinstance(cmd, list) or not cmd:
            raise ValueError("Command must be a non-empty list")

        full_env = {**_base_env(), **env} if env else _base_env()
        stdin = stdin_text.encode("utf-8") if stdin_text is not None else None

        process = None
        try:
            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE if stdin is not None else None,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd,
                    env=full_env,
                )
            except NotImplementedError:
                # This event loop can't spawn subprocesses: Windows' SelectorEventLoop, which
                # `uvicorn --reload` picks and psycopg's async mode needs. Use a thread instead.
                stdout, stderr, exit_code = await asyncio.to_thread(
                    _run_in_thread, cmd, timeout, cwd, full_env, stdin
                )
            else:
                stdout, stderr = await asyncio.wait_for(process.communicate(stdin), timeout=timeout)
                exit_code = process.returncode or 0

            return ProcessResult(
                stdout=stdout.decode("utf-8", errors="replace"),
                stderr=stderr.decode("utf-8", errors="replace"),
                exit_code=exit_code,
            )
        except (asyncio.TimeoutError, subprocess.TimeoutExpired):
            if process:
                process.kill()
                try:
                    await asyncio.wait_for(process.wait(), timeout=5)
                except asyncio.TimeoutError:
                    process.kill()
            raise TimeoutError(f"Command {cmd[0]} exceeded timeout of {timeout}s")
        except Exception as e:
            logger.error(f"Subprocess execution failed: {e}")
            raise


subprocess_manager = SubprocessManager()
