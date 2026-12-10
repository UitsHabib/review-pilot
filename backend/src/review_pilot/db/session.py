from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker,
)
from review_pilot.core.config import settings

_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


def _get_engine() -> AsyncEngine:
    """Get or create the async engine."""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.database_url,
            echo=False,
            future=True,
            pool_size=20,
            max_overflow=0,
        )
    return _engine


def _get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Get or create the session maker."""
    global _session_maker
    if _session_maker is None:
        engine = _get_engine()
        _session_maker = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            autocommit=False,
        )
    return _session_maker


class _EngineProxy:
    """Lazy proxy for engine to avoid initialization at module load time."""
    def __getattr__(self, name: str) -> Any:
        return getattr(_get_engine(), name)


class _SessionMakerProxy:
    """Lazy proxy for session maker to avoid initialization at module load time."""
    def __call__(self, *args: Any, **kwargs: Any) -> AsyncSession:
        return _get_session_maker()(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(_get_session_maker(), name)


engine = _EngineProxy()
AsyncSessionLocal = _SessionMakerProxy()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    session_maker = _get_session_maker()
    async with session_maker() as session:
        yield session
