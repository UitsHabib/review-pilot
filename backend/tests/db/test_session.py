import pytest

from review_pilot.core.config import Settings
from review_pilot.db import session


@pytest.mark.parametrize("scheme", ["postgresql+asyncpg", "postgresql+psycopg"])
async def test_engine_uses_psycopg_for_old_and_new_urls(
    scheme: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The API and the worker: the old `.env.example` URL raised ModuleNotFoundError (asyncpg)."""
    settings = Settings(
        database_url=f"{scheme}://user:password@localhost:5432/review_pilot",
        temporal_host="localhost",
        temporal_port=7233,
        temporal_namespace="default",
        _env_file=None,
    )
    monkeypatch.setattr(session, "settings", settings)
    monkeypatch.setattr(session, "_engine", None)
    monkeypatch.setattr(session, "_session_maker", None)

    engine = session._get_engine()
    try:
        assert engine.url.drivername == "postgresql+psycopg"
    finally:
        await engine.dispose()
