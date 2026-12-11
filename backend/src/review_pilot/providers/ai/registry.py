from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import AIProvider
from review_pilot.providers.ai.claude_agent import ClaudeAIAgent
from review_pilot.providers.ai.copilot_agent import CopilotAIAgent
from review_pilot.providers.ai.custom_agent import CustomCLIAgent, split_command
from review_pilot.providers.ai.interfaces import BaseAgent

BUILTIN_KEYS = ("claude", "copilot")
KINDS = ("claude", "copilot", "custom")


def build_agent(
    kind: str, command: list[str] | None, env: dict[str, str] | None, label: str
) -> BaseAgent:
    if kind == "claude":
        return ClaudeAIAgent(command=command, env=env, label=label)
    if kind == "copilot":
        return CopilotAIAgent(command=command, env=env, label=label)
    return CustomCLIAgent(command=command or [], env=env, label=label)


def agent_from_provider(provider: AIProvider) -> BaseAgent:
    env = {str(k): str(v) for k, v in (provider.env or {}).items()}
    return build_agent(provider.kind, split_command(provider.command), env, provider.key)


async def provider_exists(session: AsyncSession, provider: str) -> bool:
    if provider in BUILTIN_KEYS:
        return True
    found = await session.execute(select(AIProvider.id).where(AIProvider.key == provider))
    return found.first() is not None


async def get_agent(provider: str = "claude") -> BaseAgent:
    """Resolve a provider key: the built-in claude/copilot, or a user-defined provider."""
    if provider in BUILTIN_KEYS:
        return build_agent(provider, None, None, provider)

    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(select(AIProvider).where(AIProvider.key == provider))
        ).scalar_one_or_none()
    if row is None:
        raise ValueError(f"Unknown AI provider: {provider}")
    return agent_from_provider(row)
