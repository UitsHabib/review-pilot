import asyncio
import logging
import os
import shutil
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from review_pilot.api.routes import ai_providers, health, review_comments, review_tickets
from review_pilot.core.config import settings
from review_pilot.core.exceptions import register_exception_handlers
from review_pilot.core.logging import setup_logging
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.migrate import run_migrations
from review_pilot.models import RepositorySetting
from review_pilot.providers.ai import subprocess_manager
from review_pilot.services.merge_sync import run_merge_sync_loop
from review_pilot.workflows import workflow_client
from review_pilot.workflows.recovery import mark_interrupted_jobs, sweep_stale_worktrees

logger = logging.getLogger(__name__)


async def _startup() -> None:
    run_migrations()
    logger.info("Validating startup requirements...")

    await mark_interrupted_jobs()
    try:
        async with AsyncSessionLocal() as session:
            paths = list((await session.execute(select(RepositorySetting.local_path))).scalars())
        await sweep_stale_worktrees(paths)
    except Exception:
        logger.warning("Worktree sweep failed", exc_info=True)

    # Check GitHub CLI
    try:
        result = await subprocess_manager.run_command(
            [settings.github_cli_path, "--version"],
            timeout=10,
        )
        if result.exit_code != 0:
            raise Exception(
                "GitHub CLI not available. Install via 'brew install gh' "
                "and authenticate with 'gh auth login'"
            )
    except Exception as e:
        raise Exception(
            f"GitHub CLI not available. Install via 'brew install gh' "
            f"and authenticate with 'gh auth login'. Error: {str(e)}"
        )

    # AI CLIs are optional individually: users enable the ones they have in the app.
    found = [
        name
        for name, path in (("claude", settings.claude_cli_path), ("copilot", settings.copilot_cli_path))
        if shutil.which(path)
    ]
    if found:
        logger.info("AI CLIs found on PATH: %s", ", ".join(found))
    else:
        logger.warning(
            "No claude or copilot CLI found on PATH. Add an AI provider in the app settings."
        )

    logger.info("All startup checks passed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await _startup()
    app.state.merge_sync = asyncio.create_task(run_merge_sync_loop())
    try:
        yield
    finally:
        logger.info("Application shutting down")
        task = getattr(app.state, "merge_sync", None)
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await workflow_client.disconnect()


def _mount_static(app: FastAPI) -> None:
    """Serve the built frontend when the Electron shell passes RP_STATIC_DIR."""
    static = os.environ.get("RP_STATIC_DIR")
    if not static:
        return
    dist = Path(static).resolve()
    if not (dist / "index.html").is_file():
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if (
            full_path == "api"
            or full_path.startswith("api/")
            or full_path == "health"
            or full_path == "review-tickets"
            or full_path.startswith("review-tickets/")
            or full_path == "ai-providers"
            or full_path.startswith("ai-providers/")
        ):
            raise HTTPException(404, "Not found")
        candidate = (dist / full_path).resolve()
        if candidate.is_relative_to(dist) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    setup_logging(settings.log_level)

    app = FastAPI(
        title="ReviewPilot",
        description="AI-assisted GitHub PR review workstation",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Add CORS middleware for frontend
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ],
        allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):\d+$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register exception handlers
    register_exception_handlers(app)

    # Include routes
    app.include_router(health.router)
    app.include_router(review_tickets.router)
    app.include_router(review_comments.router)
    app.include_router(ai_providers.router)

    _mount_static(app)
    return app


app = create_app()
