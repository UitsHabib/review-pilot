import shutil
import tempfile
from pathlib import Path

from review_pilot.core.config import settings
from review_pilot.providers.ai.interfaces import AnalysisResult, BaseAgent
from review_pilot.providers.ai.subprocess_manager import subprocess_manager
from review_pilot.providers.ai.usage import extract_copilot_usage


class CopilotAIAgent(BaseAgent):
    def __init__(self) -> None:
        self.name = "copilot-cli"
        self.cli_path = settings.copilot_cli_path

    async def analyze(
        self,
        prompt: str,
        context: str | None = None,
        timeout: int | None = None,
        cwd: str | None = None,
    ) -> AnalysisResult:
        """Analyze code using the Copilot CLI in non-interactive mode."""
        combined_prompt = f"{context}\n{prompt}" if context else prompt

        usage_dir = tempfile.mkdtemp(prefix="review-pilot-usage-")
        usage_file = Path(usage_dir) / "usage.json"
        try:
            result = await subprocess_manager.run_command(
                [
                    self.cli_path,
                    "-p",
                    combined_prompt,
                    "-s",
                    "--no-ask-user",
                    "--no-color",
                    "--usage-output-file",
                    str(usage_file),
                    *(["--available-tools", "view", "glob", "grep"] if cwd else ["--available-tools="]),
                ],
                timeout=timeout or 300,
                cwd=cwd,
            )

            if result.exit_code != 0:
                raise RuntimeError(f"Copilot CLI error: {result.stderr}")

            try:
                usage_text = usage_file.read_text()
            except OSError:
                usage_text = None
            return AnalysisResult(
                content=result.stdout,
                metadata={"provider": self.name},
                usage=extract_copilot_usage(usage_text),
            )
        except TimeoutError:
            raise
        except Exception as e:
            raise RuntimeError(f"Copilot analysis failed: {str(e)}")
        finally:
            shutil.rmtree(usage_dir, ignore_errors=True)

    async def check_availability(self) -> bool:
        try:
            result = await subprocess_manager.run_command([self.cli_path, "--version"], timeout=10)
            return result.exit_code == 0
        except (TimeoutError, Exception):
            return False
