import sys
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_database_path() -> Path:
    """Per-user data directory. The app bundle is read-only (and signed), so the DB lives here."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ReviewPilot" / "reviewpilot.db"
    return Path.home() / ".local" / "share" / "reviewpilot" / "reviewpilot.db"


def default_database_url() -> str:
    return f"sqlite+aiosqlite:///{default_database_path()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RP_",
        env_file=".env.local",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = Field(default_factory=default_database_url)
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


settings = Settings()
