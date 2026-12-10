from datetime import datetime
from fastapi import APIRouter

from review_pilot.schemas import HealthCheckResponse

router = APIRouter(prefix="", tags=["health"])


@router.get("/health")
async def health_check() -> HealthCheckResponse:
    """Health check endpoint."""
    return HealthCheckResponse(status="healthy", timestamp=datetime.utcnow())
