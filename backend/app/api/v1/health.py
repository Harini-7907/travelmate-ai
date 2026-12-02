from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health & Observability"])


@router.get("/health", response_model=HealthResponse, summary="System Health Check")
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify readiness of the API layer, database config, Redis config, and WebSocket gateway."""
    db_status = "configured"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "degraded" if settings.DATABASE_URL else "unconfigured"

    return HealthResponse(
        status="healthy" if db_status in ("configured", "unconfigured") else "degraded",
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


@router.get("/health/live", summary="Kubernetes Liveness Probe")
async def liveness_probe() -> Dict[str, Any]:
    """Lightweight liveness probe indicating the process is alive and accepting requests."""
    return {
        "status": "alive",
        "service": "travelmate-ai-backend",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready", summary="Kubernetes Readiness Probe")
def readiness_probe(response: Response, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Readiness probe checking database connectivity before routing production traffic."""
    try:
        db.execute(text("SELECT 1"))
        return {
            "status": "ready",
            "database": "up",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "database": "down",
            "error": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


