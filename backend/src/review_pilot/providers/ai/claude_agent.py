from review_pilot.core.config import settings
from review_pilot.providers.ai.interfaces import BaseAgent, AnalysisResult
from review_pilot.providers.ai.subprocess_manager import subprocess_manager


class ClaudeAIAgent(BaseAgent):
    def __init__(self) -> None:
        self.name = "claude-cli"
        self.cli_path = settings.claude_cli_path

    async def analyze(
        self, prompt: str, context: str | None = None
    ) -> AnalysisResult:
        """Analyze code using Claude CLI."""
        combined_prompt = f"{context}\n{prompt}" if context else prompt

        try:
            result = await subprocess_manager.run_command(
                [self.cli_path, "api", "messages", "create", "--prompt", combined_prompt],
                timeout=300,
            )

            if result.exit_code != 0:
                raise RuntimeError(f"Claude CLI error: {result.stderr}")

            return AnalysisResult(
                content=result.stdout,
                metadata={"provider": self.name},
            )
        except Exception as e:
            raise RuntimeError(f"Claude analysis failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if Claude CLI is available and authenticated."""
        try:
            result = await subprocess_manager.run_command(
                [self.cli_path, "--version"],
                timeout=10,
            )
            return result.exit_code == 0
        except (TimeoutError, Exception):
            return False
