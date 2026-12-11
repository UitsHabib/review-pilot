import asyncio
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from review_pilot.core.config import settings
from review_pilot.core.logging import setup_logging
from review_pilot.core.exceptions import register_exception_handlers
from review_pilot.providers.ai import subprocess_manager
from review_pilot.api.routes import health, review_comments, review_tickets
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

        # Check Claude CLI
        try:
            result = await subprocess_manager.run_command(
                [settings.claude_cli_path, "--version"],
                timeout=10,
            )
            if result.exit_code != 0:
                raise Exception(
                    "Claude CLI not available. Install via 'brew install claude' "
                    "and authenticate with 'claude auth login'"
                )
        except Exception as e:
            raise Exception(
                f"Claude CLI not available. Install via 'brew install claude' "
                f"and authenticate with 'claude auth login'. Error: {str(e)}"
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
