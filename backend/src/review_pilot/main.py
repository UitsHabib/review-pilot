import asyncio
import logging
import shutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from review_pilot.core.config import settings
from review_pilot.core.logging import setup_logging
from review_pilot.core.exceptions import register_exception_handlers
from review_pilot.providers.ai import subprocess_manager
from review_pilot.api.routes import ai_providers, health, review_comments, review_tickets
from review_pilot.services.merge_sync import run_merge_sync_loop
from review_pilot.workflows import temporal_client

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    setup_logging(settings.log_level)

    app = FastAPI(
        title="ReviewPilot",
        description="AI-assisted GitHub PR review workstation",
        version="0.1.0",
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

    # Startup and shutdown events
    @app.on_event("startup")
    async def startup() -> None:
        """Validate environment and AI providers on startup."""
        logger.info("Validating startup requirements...")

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
        app.state.merge_sync = asyncio.create_task(run_merge_sync_loop())

    @app.on_event("shutdown")
    async def shutdown() -> None:
        """Cleanup on shutdown."""
        logger.info("Application shutting down")
        task = getattr(app.state, "merge_sync", None)
        if task is not None:
            task.cancel()
        await temporal_client.disconnect()

    return app


app = create_app()
