from typing import Any

from pydantic_settings import BaseSettings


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
        env_file = ".env.local"
        case_sensitive = False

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
