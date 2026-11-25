from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.ai_engine.recommendations.hybrid_model import (
    DEFAULT_ALPHA,
    generate_hybrid_recommendations,
)
from app.api.deps import get_current_user, verify_trip_room_access
from app.core.exceptions import NotFoundException
from app.core.security import UserRole
from app.database.session import get_db
from app.models.trip import Trip
from app.models.user import User
from app.schemas.recommendation import RecommendationRailResponse

router = APIRouter(tags=["Hybrid Recommendations"])


@router.get(
    "/recommendations",
    response_model=RecommendationRailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get personalized hybrid recommendations for a trip room",
)
def get_trip_recommendations(
    trip_id: str = Query(..., alias="tripId", description="Trip room ID"),
    limit: int = Query(5, ge=1, le=20, description="Maximum number of recommendations"),
    category: Optional[str] = Query(None, description="Optional venue category filter"),
    alpha: float = Query(
        DEFAULT_ALPHA,
        ge=0.0,
        le=1.0,
        description="Weight alpha for content score vs (1-alpha) collaborative score",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecommendationRailResponse:
    """Return 'Recommended for Your Group' rail driven by hybrid content + collaborative filtering (PRD FR-3.2)."""
    # 1. Enforce trip membership and authorization (viewer role or higher)
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    # 2. Load trip
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip room '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    # 3. Generate recommendations using deterministic hybrid engine with hard constraints
    return generate_hybrid_recommendations(
        db=db,
        trip=trip,
        requesting_user=current_user,
        limit=limit,
        category=category,
        alpha=alpha,
    )
