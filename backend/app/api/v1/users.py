from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.dashboard import (
    InteractionCreateRequest,
    InteractionResponse,
    TravelPreferenceProfileSchema,
    UserDashboardResponse,
)
from app.services.dashboard_service import (
    get_travel_preference_profile,
    get_user_dashboard,
    record_interaction,
)

router = APIRouter(tags=["Users & Personal Dashboard"])


@router.get(
    "/users/me/dashboard",
    response_model=UserDashboardResponse,
    summary="Get personal home base trip dashboard",
)
def get_my_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserDashboardResponse:
    """Retrieve personal dashboard with categorized trips (active, past, finalized), quick-rejoin metadata, and travel preference profile."""
    return get_user_dashboard(db, current_user)


@router.get(
    "/users/me/preferences",
    response_model=TravelPreferenceProfileSchema,
    summary="Get user personal travel preference profile",
)
def get_my_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TravelPreferenceProfileSchema:
    """Retrieve personal travel preferences aggregated deterministically from user profile and interaction history."""
    return get_travel_preference_profile(db, current_user)


@router.post(
    "/interactions",
    response_model=InteractionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Log user-venue affinity interaction",
)
def create_interaction(
    req: InteractionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InteractionResponse:
    """Record a user affinity interaction (like/dislike) for a venue or destination category with anti-spoofing and RBAC."""
    return record_interaction(db, current_user, req)
