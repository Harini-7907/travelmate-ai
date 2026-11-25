from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.analytics import TripAnalyticsResponse
from app.schemas.trip import (
    InvitationCreateRequest,
    InvitationListResponse,
    InvitationResponse,
    MemberListResponse,
    MemberRemoveResponse,
    MemberUpdateRequest,
    TripCreateRequest,
    TripDeleteResponse,
    TripListResponse,
    TripMemberResponse,
    TripResponse,
    TripUpdateRequest,
)
from app.services.trip_service import (
    create_or_regenerate_invitation,
    create_trip,
    delete_or_close_trip,
    get_trip_details,
    list_trip_invitations,
    list_trip_members,
    list_user_trips,
    remove_trip_member,
    revoke_trip_invitation,
    update_trip_details,
    update_trip_member,
)
from app.services.analytics_service import get_trip_analytics_report

router = APIRouter(prefix="/trips", tags=["Trip Room Management"])


@router.post(
    "",
    response_model=TripResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Trip Room (creator automatically becomes Trip Leader)",
)
def create_trip_endpoint(
    payload: TripCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripResponse:
    return create_trip(db, current_user, payload)


@router.get(
    "",
    response_model=TripListResponse,
    status_code=status.HTTP_200_OK,
    summary="List trips the current authenticated user belongs to",
)
def list_trips_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripListResponse:
    return list_user_trips(db, current_user)


@router.get(
    "/{trip_id}",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve details for a specific Trip Room",
)
def get_trip_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripResponse:
    return get_trip_details(db, trip_id, current_user)


@router.get(
    "/{trip_id}/analytics",
    response_model=TripAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get planning session analytics and verifiable 100% budget ledger audit",
)
def get_trip_analytics_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripAnalyticsResponse:
    return get_trip_analytics_report(db, trip_id, current_user)


@router.patch(
    "/{trip_id}",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Update permitted Trip Room details (Trip Leader or Admin only)",
)
def update_trip_endpoint(
    trip_id: str,
    payload: TripUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripResponse:
    return update_trip_details(db, trip_id, current_user, payload)


@router.delete(
    "/{trip_id}",
    response_model=TripDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Close or delete a Trip Room (Trip Leader or Admin only)",
)
def delete_trip_endpoint(
    trip_id: str,
    mode: str = Query(
        default="delete",
        pattern="^(delete|close)$",
        description="Use 'close' to finalize and lock the trip, or 'delete' to remove it.",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripDeleteResponse:
    return delete_or_close_trip(db, trip_id, current_user, mode=mode)


@router.post(
    "/{trip_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or regenerate a Trip Room invitation (Trip Leader or Admin only)",
)
def create_invitation_endpoint(
    trip_id: str,
    payload: InvitationCreateRequest = InvitationCreateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    return create_or_regenerate_invitation(db, trip_id, current_user, payload)


@router.get(
    "/{trip_id}/invitations",
    response_model=InvitationListResponse,
    status_code=status.HTTP_200_OK,
    summary="View invitations for a Trip Room (sensitive tokens masked for non-leaders)",
)
def list_invitations_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationListResponse:
    return list_trip_invitations(db, trip_id, current_user)


@router.delete(
    "/{trip_id}/invitations/{invitation_id}",
    response_model=InvitationResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke a Trip Room invitation (Trip Leader or Admin only)",
)
def revoke_invitation_endpoint(
    trip_id: str,
    invitation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    return revoke_trip_invitation(db, trip_id, invitation_id, current_user)


@router.get(
    "/{trip_id}/members",
    response_model=MemberListResponse,
    status_code=status.HTTP_200_OK,
    summary="List participants in a Trip Room",
)
def list_members_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemberListResponse:
    return list_trip_members(db, trip_id, current_user)


@router.patch(
    "/{trip_id}/members/{user_id}",
    response_model=TripMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a participant's permitted role or settings (Trip Leader or Admin only)",
)
def update_member_endpoint(
    trip_id: str,
    user_id: str,
    payload: MemberUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripMemberResponse:
    return update_trip_member(db, trip_id, user_id, current_user, payload)


@router.delete(
    "/{trip_id}/members/{user_id}",
    response_model=MemberRemoveResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove a participant (Leader/Admin) or allow a non-leader member to leave",
)
def remove_member_endpoint(
    trip_id: str,
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemberRemoveResponse:
    return remove_trip_member(db, trip_id, user_id, current_user)
