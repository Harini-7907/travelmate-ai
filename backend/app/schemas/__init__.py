"""Pydantic v2 Schemas Package."""

from app.schemas.auth import (
    AuthTokenResponse,
    RolePermissionsResponse,
    RoleUpdateRequest,
    TokenRefreshRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.health import HealthResponse
from app.schemas.trip import (
    InvitationCreateRequest,
    InvitationJoinRequest,
    InvitationListResponse,
    InvitationResponse,
    JoinTripResponse,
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

__all__ = [
    "HealthResponse",
    "UserRegisterRequest",
    "UserLoginRequest",
    "TokenRefreshRequest",
    "RoleUpdateRequest",
    "UserResponse",
    "AuthTokenResponse",
    "RolePermissionsResponse",
    "TripCreateRequest",
    "TripUpdateRequest",
    "TripResponse",
    "TripListResponse",
    "TripDeleteResponse",
    "TripMemberResponse",
    "InvitationCreateRequest",
    "InvitationJoinRequest",
    "InvitationResponse",
    "InvitationListResponse",
    "JoinTripResponse",
    "MemberUpdateRequest",
    "MemberListResponse",
    "MemberRemoveResponse",
]
