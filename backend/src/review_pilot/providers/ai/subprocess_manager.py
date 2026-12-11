import asyncio
import logging
import os
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ProcessResult:
    stdout: str
    stderr: str
    exit_code: int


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

        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE if stdin_text is not None else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
                env={**os.environ, **env} if env else None,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(
                    stdin_text.encode("utf-8") if stdin_text is not None else None
                ),
                timeout=timeout,
            )

            return ProcessResult(
                stdout=stdout.decode("utf-8", errors="replace"),
                stderr=stderr.decode("utf-8", errors="replace"),
                exit_code=process.returncode or 0,
            )
        except asyncio.TimeoutError:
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
