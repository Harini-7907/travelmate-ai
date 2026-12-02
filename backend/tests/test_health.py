import importlib
import pytest
from fastapi.testclient import TestClient

BACKEND_MODULES = [
    "app",
    "app.main",
    "app.core",
    "app.core.config",
    "app.core.exceptions",
    "app.core.security",
    "app.database",
    "app.database.base",
    "app.database.session",
    "app.api",
    "app.api.deps",
    "app.api.v1",
    "app.api.v1.health",
    "app.api.v1.auth",
    "app.api.v1.users",
    "app.api.v1.recommendations",
    "app.api.v1.trips",
    "app.api.v1.invitations",
    "app.api.v1.collaboration",
    "app.api.v1.concierge",
    "app.api.v1.admin",
    "app.api.v1.router",
    "app.models",
    "app.models.enums",
    "app.models.user",
    "app.models.destination",
    "app.models.trip",
    "app.models.itinerary",
    "app.models.budget",
    "app.models.collaboration",
    "app.schemas",
    "app.schemas.health",
    "app.schemas.auth",
    "app.schemas.trip",
    "app.schemas.collaboration",
    "app.schemas.concierge",
    "app.schemas.dashboard",
    "app.schemas.recommendation",
    "app.services",
    "app.services.auth_service",
    "app.services.trip_service",
    "app.services.collaboration_service",
    "app.services.budget_service",
    "app.services.dashboard_service",
    "app.websocket",
    "app.websocket.manager",
    "app.websocket.gateway",
    "app.ai_engine",
    "app.ai_engine.rag",
    "app.ai_engine.rag.retriever",
    "app.ai_engine.rag.ingestion",
    "app.ai_engine.concierge",
    "app.ai_engine.concierge.parser",
    "app.ai_engine.concierge.llm_provider",
    "app.ai_engine.concierge.service",
    "app.ai_engine.constraints",
    "app.ai_engine.constraints.matcher",
    "app.ai_engine.constraints.ranker",
    "app.ai_engine.conflict_detection",
    "app.ai_engine.conflict_detection.detector",
    "app.ai_engine.recommendations",
    "app.ai_engine.recommendations.hybrid_model",
    "app.utils",
]


@pytest.mark.parametrize("module_name", BACKEND_MODULES)
def test_backend_module_imports(module_name: str) -> None:
    """Verify every backend module imports cleanly without errors."""
    module = importlib.import_module(module_name)
    assert module is not None


def test_health_check_endpoint(client: TestClient) -> None:
    """Verify GET /api/v1/health returns 200 OK and expected readiness schema."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["service"] == "travelmate-ai-backend"
    assert payload["version"] == "1.0.0"
    assert payload["components"]["api"] == "up"
    assert payload["components"]["websocket_gateway"] == "up"
    assert "timestamp" in payload


def test_openapi_schema_endpoint(client: TestClient) -> None:
    """Verify OpenAPI v1 specification generates cleanly with health, auth, trip, invitation, and member routes."""
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "TravelMate AI — Trip War Room"
    expected_paths = [
        "/api/v1/health",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/me",
        "/api/v1/trips",
        "/api/v1/trips/{trip_id}",
        "/api/v1/trips/{trip_id}/invitations",
        "/api/v1/trips/{trip_id}/invitations/{invitation_id}",
        "/api/v1/trips/{trip_id}/members",
        "/api/v1/trips/{trip_id}/members/{user_id}",
        "/api/v1/invitations/join",
        "/api/v1/trips/{trip_id}/ws-ticket",
        "/api/v1/trips/{trip_id}/sync",
        "/api/v1/trips/{trip_id}/presence",
        "/api/v1/trips/{trip_id}/items",
        "/api/v1/trips/{trip_id}/items/{item_id}",
        "/api/v1/trips/{trip_id}/items/{item_id}/move",
        "/api/v1/trips/{trip_id}/items/{item_id}/lock",
        "/api/v1/trips/{trip_id}/items/{item_id}/vote/open",
        "/api/v1/trips/{trip_id}/items/{item_id}/vote/cast",
        "/api/v1/trips/{trip_id}/items/{item_id}/vote/resolve",
        "/api/v1/trips/{trip_id}/chat",
        "/api/v1/trips/{trip_id}/budget",
        "/api/v1/trips/{trip_id}/budget/records",
        "/api/v1/trips/{trip_id}/conflicts",
        "/api/v1/trips/{trip_id}/ai/ask",
        "/api/v1/venues",
        "/api/v1/destinations/{destination}/venues",
        "/api/v1/recommendations",
        "/api/v1/users/me/dashboard",
        "/api/v1/users/me/preferences",
        "/api/v1/interactions",
        "/api/v1/admin/destinations/upload",
        "/api/v1/admin/destinations/seed",
    ]
    for path in expected_paths:
        assert path in schema["paths"], f"Missing expected route in OpenAPI schema: {path}"


def test_health_live_and_ready_probes(client: TestClient) -> None:
    """Verify Kubernetes liveness and readiness probe endpoints."""
    live_res = client.get("/api/v1/health/live")
    assert live_res.status_code == 200
    assert live_res.json()["status"] == "alive"

    ready_res = client.get("/api/v1/health/ready")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "ready"


def test_production_security_headers_and_correlation_id(client: TestClient) -> None:
    """Verify that responses include production security headers and correlation tracking."""
    res = client.get("/api/v1/health", headers={"X-Correlation-ID": "test-corr-123"})
    assert res.status_code == 200
    assert res.headers.get("X-Correlation-ID") == "test-corr-123"
    assert "X-Process-Time" in res.headers
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "geolocation=()" in res.headers.get("Permissions-Policy", "")

