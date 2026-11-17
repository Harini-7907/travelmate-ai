from datetime import datetime
from typing import Dict

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health-check payload for API, Database, Redis, and WebSocket Sync Gateway."""

    status: str = Field(..., examples=["healthy"])
    service: str = Field(..., examples=["travelmate-ai-backend"])
    version: str = Field(..., examples=["1.0.0"])
    environment: str = Field(..., examples=["development"])
    components: Dict[str, str] = Field(
        ...,
        examples=[
            {
                "api": "up",
                "database": "configured",
                "redis": "configured",
                "websocket_gateway": "up",
            }
        ],
    )
    timestamp: datetime
