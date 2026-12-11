import json

from typing import Any

from review_pilot.core.config import settings
from review_pilot.providers.ai.interfaces import BaseAgent, AnalysisResult
from review_pilot.providers.ai.subprocess_manager import subprocess_manager
from review_pilot.providers.ai.usage import extract_claude_usage


def _extract_result(stdout: str) -> str:
    """`claude --output-format json` wraps the reply in {"result": "..."}."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return stdout
    if isinstance(data, dict) and isinstance(data.get("result"), str):
        return str(data["result"])
    return stdout


class ClaudeAIAgent(BaseAgent):
    def __init__(
        self,
        command: list[str] | None = None,
        env: dict[str, str] | None = None,
        label: str = "claude",
    ) -> None:
        self.name = "claude-cli"
        self.label = label
        self.command = command or [settings.claude_cli_path]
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
        """Analyze code using Claude CLI."""
        combined_prompt = f"{context}\n{prompt}" if context else prompt

        try:
            result = await subprocess_manager.run_command(
                [
                    *self.command,
                    "-p",
                    combined_prompt,
                    "--output-format",
                    "json",
                    "--tools",
                    "Read,Grep,Glob" if cwd else "",
                ],
                timeout=timeout or 300,
                cwd=cwd,
                **self._run_kwargs,
            )

            if result.exit_code != 0:
                raise RuntimeError(f"Claude CLI error: {result.stderr}")

            return AnalysisResult(
                content=_extract_result(result.stdout),
                metadata={"provider": self.name},
                usage=extract_claude_usage(result.stdout),
            )
        except TimeoutError:
            raise
        except Exception as e:
            raise RuntimeError(f"Claude analysis failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if Claude CLI is available and authenticated."""
        try:
            result = await subprocess_manager.run_command(
                [*self.command, "--version"],
                timeout=10,
                **self._run_kwargs,
            )
            return result.exit_code == 0
        except (TimeoutError, Exception):
            return False
