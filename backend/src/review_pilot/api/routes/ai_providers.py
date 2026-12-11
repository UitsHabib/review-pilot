import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.config import settings
from review_pilot.db.session import get_db
from review_pilot.models import AIProvider
from review_pilot.providers.ai.custom_agent import executable_exists, split_command
from review_pilot.providers.ai.registry import BUILTIN_KEYS, agent_from_provider, build_agent
from review_pilot.schemas.ai_provider import (
    AIProviderInput,
    AIProviderResponse,
    AIProviderTestResponse,
)

router = APIRouter(prefix="/ai-providers", tags=["ai-providers"])

TEST_PROMPT = "Reply with the single word OK."


def _builtin(key: str) -> AIProviderResponse:
    command = settings.claude_cli_path if key == "claude" else settings.copilot_cli_path
    return AIProviderResponse(
        key=key,
        name="Claude" if key == "claude" else "Copilot",
        kind="claude" if key == "claude" else "copilot",
        command=command,
        env={},
        builtin=True,
        available=executable_exists([command]),
    )


def _response(row: AIProvider) -> AIProviderResponse:
    try:
        available = executable_exists(split_command(row.command))
    except ValueError:
        available = False
    return AIProviderResponse(
        key=row.key,
        name=row.name,
        kind=row.kind,  # type: ignore[arg-type]
        command=row.command,
        env={str(k): str(v) for k, v in (row.env or {}).items()},
        builtin=False,
        available=available,
    )


def _check_command(command: str) -> None:
    try:
        if not split_command(command):
            raise ValueError("empty")
    except ValueError:
        raise HTTPException(status_code=422, detail="Command could not be parsed")


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return slug or "provider"


async def _unique_key(db: AsyncSession, name: str) -> str:
    base = _slug(name)
    key, n = base, 1
    while key in BUILTIN_KEYS or (
        await db.execute(select(AIProvider.id).where(AIProvider.key == key))
    ).first():
        n += 1
        key = f"{base}-{n}"
    return key


async def _get_row(db: AsyncSession, key: str) -> AIProvider:
    row = (await db.execute(select(AIProvider).where(AIProvider.key == key))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="AI provider not found")
    return row


@router.get("", response_model=list[AIProviderResponse])
async def list_providers(db: AsyncSession = Depends(get_db)) -> list[AIProviderResponse]:
    rows = (await db.execute(select(AIProvider).order_by(AIProvider.created_at))).scalars().all()
    return [*(_builtin(k) for k in BUILTIN_KEYS), *(_response(r) for r in rows)]


@router.post("", response_model=AIProviderResponse, status_code=201)
async def create_provider(
    body: AIProviderInput, db: AsyncSession = Depends(get_db)
) -> AIProviderResponse:
    _check_command(body.command)
    row = AIProvider(
        key=await _unique_key(db, body.name),
        name=body.name,
        kind=body.kind,
        command=body.command,
        env=body.env,
    )
    db.add(row)
    await db.commit()
    return _response(row)


@router.put("/{key}", response_model=AIProviderResponse)
async def update_provider(
    key: str, body: AIProviderInput, db: AsyncSession = Depends(get_db)
) -> AIProviderResponse:
    _check_command(body.command)
    row = await _get_row(db, key)
    row.name, row.kind, row.command, row.env = body.name, body.kind, body.command, body.env
    await db.commit()
    return _response(row)


@router.delete("/{key}", status_code=204)
async def delete_provider(key: str, db: AsyncSession = Depends(get_db)) -> None:
    await db.delete(await _get_row(db, key))
    await db.commit()


@router.post("/{key}/test", response_model=AIProviderTestResponse)
async def test_provider(key: str, db: AsyncSession = Depends(get_db)) -> AIProviderTestResponse:
    """Run a tiny prompt through the provider so the user can see that it works."""
    agent = build_agent(key, None, None, key) if key in BUILTIN_KEYS else agent_from_provider(await _get_row(db, key))
    try:
        result = await agent.analyze(TEST_PROMPT, timeout=90)
    except Exception as exc:
        return AIProviderTestResponse(ok=False, error=str(exc)[:500])
    return AIProviderTestResponse(ok=True, output=result.content.strip()[:500])
