from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.trip import InvitationJoinRequest, JoinTripResponse
from app.services.trip_service import join_trip_by_invitation_code

router = APIRouter(prefix="/invitations", tags=["Invitations & Joining"])


@router.post(
    "/join",
    response_model=JoinTripResponse,
    status_code=status.HTTP_200_OK,
    summary="Join a Trip Room using an invitation code",
)
def join_trip_endpoint(
    payload: InvitationJoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JoinTripResponse:
    return join_trip_by_invitation_code(db, current_user, payload.invite_code)
