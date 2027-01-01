from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from review_pilot.core.config import settings

_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


def _create_async_engine() -> AsyncEngine:
    url = make_url(settings.database_url)
    kwargs: dict[str, Any] = {"echo": False, "future": True}
    is_sqlite = url.get_backend_name() == "sqlite"
    is_memory = is_sqlite and (not url.database or url.database == ":memory:")

    if is_sqlite:
        if not is_memory and url.database:
            Path(url.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"check_same_thread": False}
        if is_memory:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 20
        kwargs["max_overflow"] = 0

    engine = create_async_engine(settings.database_url, **kwargs)

    if is_sqlite:
        @event.listens_for(engine.sync_engine, "connect")
        def _sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=5000")
            if not is_memory:
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
            cur.close()

    return engine


def _get_engine() -> AsyncEngine:
    """Get or create the async engine."""
    global _engine
    if _engine is None:
        _engine = _create_async_engine()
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
