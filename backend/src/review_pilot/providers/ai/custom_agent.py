import os
import shlex
from typing import Any

from review_pilot.providers.ai.interfaces import AnalysisResult, BaseAgent
from review_pilot.providers.ai.subprocess_manager import subprocess_manager

PROMPT_PLACEHOLDER = "{prompt}"


def split_command(command: str) -> list[str]:
    """Split a user-entered command line into arguments."""
    return shlex.split(command, posix=os.name != "nt")


class CustomCLIAgent(BaseAgent):
    """Runs any AI CLI from a user-supplied command line.

    `{prompt}` in the command is replaced by the prompt. Without it, the prompt is sent on
    stdin. The CLI's stdout is the result. Usage is not reported.
    """

    def __init__(self, command: list[str], env: dict[str, str] | None = None, label: str = "custom") -> None:
        self.name = f"{label}-cli"
        self.label = label
        self.command = command
        self.env = env or {}

    @property
    def _run_kwargs(self) -> dict[str, Any]:
        return {"env": self.env} if self.env else {}

    async def analyze(
        self,
        prompt: str,
        context: str | None = None,
        timeout: int | None = None,
        cwd: str | None = None,
    ) -> AnalysisResult:
        combined_prompt = f"{context}\n{prompt}" if context else prompt
        uses_arg = any(PROMPT_PLACEHOLDER in part for part in self.command)
        cmd = [part.replace(PROMPT_PLACEHOLDER, combined_prompt) for part in self.command]

        try:
            result = await subprocess_manager.run_command(
                cmd,
                timeout=timeout or 300,
                cwd=cwd,
                stdin_text=None if uses_arg else combined_prompt,
                **self._run_kwargs,
            )
            if result.exit_code != 0:
                raise RuntimeError(f"{self.label} CLI error: {result.stderr.strip()}")
            return AnalysisResult(content=result.stdout, metadata={"provider": self.name})
        except TimeoutError:
            raise
        except Exception as e:
            raise RuntimeError(f"{self.label} analysis failed: {e}")

    async def check_availability(self) -> bool:
        return executable_exists(self.command)


def executable_exists(command: list[str]) -> bool:
    import shutil

    return bool(command) and shutil.which(command[0]) is not None
