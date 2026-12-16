import logging
from pathlib import Path

import pytest

from review_pilot.core.config import Settings, env_files

TEMPORAL = {"temporal_host": "localhost", "temporal_port": 7233, "temporal_namespace": "default"}
PLAIN = "user:password@localhost:5432/review_pilot"
ENCODED = "us%40er:p%40ss%2Fw%3Ard@db.example:6543/review_pilot?ssl=require&application_name=a%20b"


@pytest.fixture
def backend_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`backend/` of an empty temp repo as the working directory, with no settings in the env."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.delenv(name, raising=False)
    backend = tmp_path / "backend"
    backend.mkdir()
    monkeypatch.chdir(backend)
    return backend


def write_env_local(directory: Path, database_url: str) -> None:
    lines = [f"DATABASE_URL={database_url}", *(f"{k.upper()}={v}" for k, v in TEMPORAL.items())]
    (directory / ".env.local").write_text("\n".join(lines))


def test_settings_read_env_local_from_the_repo_root_and_backend() -> None:
    _, root, backend = Settings.model_config["env_file"]

    assert root.is_absolute() and backend.is_absolute()
    assert root.with_name(".env.example").is_file()
    assert backend.with_name("alembic.ini").is_file()


def test_root_env_local_is_found_from_backend(backend_dir: Path) -> None:
    write_env_local(backend_dir.parent, "sqlite+aiosqlite:///root.db")

    settings = Settings(_env_file=env_files(backend_dir))

    assert settings.database_url == "sqlite+aiosqlite:///root.db"
    assert settings.temporal_port == 7233


def test_env_local_precedence(
    backend_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Working directory < repo root < backend/ < environment variables."""

    def database_url() -> str:
        return Settings(_env_file=env_files(backend_dir)).database_url

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    write_env_local(elsewhere, "sqlite+aiosqlite:///cwd.db")
    assert database_url() == "sqlite+aiosqlite:///cwd.db"

    write_env_local(backend_dir.parent, "sqlite+aiosqlite:///root.db")
    assert database_url() == "sqlite+aiosqlite:///root.db"

    write_env_local(backend_dir, "sqlite+aiosqlite:///backend.db")
    assert database_url() == "sqlite+aiosqlite:///backend.db"

    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///env.db")
    assert database_url() == "sqlite+aiosqlite:///env.db"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"postgresql+asyncpg://{PLAIN}", f"postgresql+psycopg://{PLAIN}"),
        (f"postgresql://{PLAIN}", f"postgresql+psycopg://{PLAIN}"),
        (f"postgresql+asyncpg://{ENCODED}", f"postgresql+psycopg://{ENCODED}"),
        (f"postgresql+psycopg://{ENCODED}", f"postgresql+psycopg://{ENCODED}"),
        ("sqlite+aiosqlite:///:memory:", "sqlite+aiosqlite:///:memory:"),
    ],
)
def test_database_url_scheme_is_converted_to_psycopg(
    url: str, expected: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Only the scheme changes: encoded credentials and the query string stay byte-for-byte."""
    with caplog.at_level(logging.WARNING, logger="review_pilot.core.config"):
        settings = Settings(database_url=url, **TEMPORAL, _env_file=None)

    assert settings.database_url == expected
    assert len(caplog.records) == int(url != expected)  # one warning per conversion
    assert PLAIN not in caplog.text and ENCODED not in caplog.text  # never the credentials
