from abc import ABC, abstractmethod
from typing import Any


class AnalysisResult:
    def __init__(self, content: str, metadata: dict[str, Any] | None = None) -> None:
        self.content = content
        self.metadata = metadata or {}


class BaseAgent(ABC):
    @abstractmethod
    async def analyze(
        self,
        prompt: str,
        context: str | None = None,
        timeout: int | None = None,
        cwd: str | None = None,
    ) -> AnalysisResult:
        """Analyze code and return structured result."""
        pass

    @abstractmethod
    async def check_availability(self) -> bool:
        """Check if the agent is available and functional."""
        pass
