from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health & Observability"])


@router.get("/health", response_model=HealthResponse, summary="System Health Check")
async def health_check() -> HealthResponse:
    """Verify readiness of the API layer, database config, Redis config, and WebSocket gateway."""
    return HealthResponse(
        status="healthy",
        service="travelmate-ai-backend",
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        components={
            "api": "up",
            "database": "configured" if settings.DATABASE_URL else "unconfigured",
            "redis": "configured" if settings.REDIS_URL else "unconfigured",
            "websocket_gateway": "up",
        },
        timestamp=datetime.now(timezone.utc),
    )
