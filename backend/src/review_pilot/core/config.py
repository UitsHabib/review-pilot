import logging
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

# This file is backend/src/review_pilot/core/config.py.
BACKEND_DIR = Path(__file__).resolve().parents[3]

PSYCOPG_SCHEME = "postgresql+psycopg://"


def env_files(backend_dir: Path = BACKEND_DIR) -> tuple[Path, ...]:
    """Candidate `.env.local` files, lowest priority first. Missing ones are skipped.

    The repo root and `backend/` are absolute paths, so the API, the worker and Alembic read the
    same file from any working directory. The working-directory-relative one is a fallback.
    """
    return (Path(".env.local"), backend_dir.parent / ".env.local", backend_dir / ".env.local")


class Settings(BaseSettings):
    database_url: str
    temporal_host: str
    temporal_port: int
    temporal_namespace: str
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    github_cli_path: str = "gh"
    claude_cli_path: str = "claude"
    copilot_cli_path: str = "copilot"
    max_diff_bytes: int = 204800
    ingestion_stale_after_seconds: int = 900
    gh_timeout_seconds: int = 120
    analysis_batch_size: int = 10
    analysis_concurrency: int = 4
    analysis_timeout_seconds: int = 120
    analysis_max_diff_bytes: int = 30000
    understanding_max_files: int = 30
    understanding_max_changed_lines: int = 10000
    understanding_timeout_seconds: int = 300
    understanding_group_size: int = 6
    worktree_root: str = "~/.review-pilot/worktrees"

    class Config:
        env_file = env_files()
        case_sensitive = False

    @field_validator("database_url")
    @classmethod
    def _use_psycopg(cls, url: str) -> str:
        """Point PostgreSQL URLs at psycopg 3, the only PostgreSQL driver installed.

        This is the one place the URL is converted: the API, the worker and Alembic all read the
        result. Only the scheme changes; the rest of the URL is kept as given.
        """
        # A bare `postgresql://` would otherwise select psycopg2.
        for scheme in ("postgresql+asyncpg://", "postgresql://"):
            if url.startswith(scheme):
                logger.warning(
                    "DATABASE_URL uses %s, but psycopg 3 is the only PostgreSQL driver installed: "
                    "using %s instead. Driver-specific query options (e.g. asyncpg's ssl=) are "
                    "not translated.",
                    scheme,
                    PSYCOPG_SCHEME,
                )
                return PSYCOPG_SCHEME + url[len(scheme):]
        return url

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        self._validate_required_vars()

    def _validate_required_vars(self) -> None:
        required = [
            "database_url",
            "temporal_host",
            "temporal_port",
            "temporal_namespace",
        ]
        for var in required:
            if not getattr(self, var):
                raise ValueError(f"Required configuration variable '{var}' is not set")


settings = Settings()

# Dedicated queue so other apps sharing this Temporal server never pick up our tasks.
TASK_QUEUE = "review-pilot"
