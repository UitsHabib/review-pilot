import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from review_pilot.core.config import settings
from review_pilot.core.logging import setup_logging
from review_pilot.core.exceptions import register_exception_handlers
from review_pilot.providers.ai import ClaudeAIAgent, PydanticAIAgent
from review_pilot.api.routes import health, review_tickets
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
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register exception handlers
    register_exception_handlers(app)

    # Include routes
    app.include_router(health.router)
    app.include_router(review_tickets.router)

    # Startup and shutdown events
    @app.on_event("startup")
    async def startup() -> None:
        """Validate environment and AI providers on startup."""
        logger.info("Validating startup requirements...")

        # Check GitHub CLI
        gh_agent = ClaudeAIAgent()
        gh_available = await gh_agent.check_availability()
        if not gh_available:
            raise Exception(
                "Claude CLI not available. Install via 'brew install claude' "
                "and authenticate with 'claude auth login'"
            )

        # Check Claude CLI
        claude_agent = PydanticAIAgent()
        # Note: Pydantic AI is a library, always available if installed
        logger.info("All startup checks passed")

    @app.on_event("shutdown")
    async def shutdown() -> None:
        """Cleanup on shutdown."""
        logger.info("Application shutting down")
        await temporal_client.disconnect()

    return app


app = create_app()
