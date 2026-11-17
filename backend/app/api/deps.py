from collections.abc import Callable
from typing import Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AuthenticationException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import (
    UserRole,
    decode_jwt_token,
    has_any_role,
    has_minimum_role,
    normalize_role,
)
from app.database.session import get_db
from app.models.trip import Trip, TripMembership
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency that validates the Bearer JWT token and loads the current User."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationException(
            message="Not authenticated. Bearer token is required.",
            error_code="MISSING_TOKEN",
        )

    if credentials.scheme.lower() != "bearer":
        raise AuthenticationException(
            message="Invalid authentication scheme. Expected 'Bearer'.",
            error_code="INVALID_AUTH_SCHEME",
        )

    payload = decode_jwt_token(credentials.credentials, expected_type="access")
    user_id = str(payload.get("sub", ""))
    if not user_id:
        raise AuthenticationException(
            message="Token payload is missing subject claim.",
            error_code="INVALID_TOKEN",
        )

    user = db.get(User, user_id)
    if user is None:
        raise AuthenticationException(
            message="User associated with token was not found.",
            error_code="USER_NOT_FOUND",
        )

    if not user.is_active:
        raise AuthenticationException(
            message="User account is inactive.",
            error_code="INACTIVE_USER",
        )

    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency factory enforcing that the authenticated user has one of allowed_roles."""

    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if not has_any_role(current_user.role, allowed_roles):
            allowed_names = [r.value for r in allowed_roles]
            raise PermissionDeniedException(
                message=(
                    f"Role '{current_user.role}' is not authorized. "
                    f"Required one of: {allowed_names}."
                ),
                error_code="INSUFFICIENT_PERMISSIONS",
                details={
                    "currentRole": current_user.role,
                    "allowedRoles": allowed_names,
                },
            )
        return current_user

    return _role_checker


def require_min_role(minimum_role: UserRole) -> Callable[[User], User]:
    """Dependency factory enforcing hierarchical RBAC (viewer < planner < leader < admin)."""

    def _min_role_checker(current_user: User = Depends(get_current_user)) -> User:
        if not has_minimum_role(current_user.role, minimum_role):
            raise PermissionDeniedException(
                message=(
                    f"Role '{current_user.role}' does not meet minimum required role "
                    f"'{minimum_role.value}'."
                ),
                error_code="INSUFFICIENT_PERMISSIONS",
                details={
                    "currentRole": current_user.role,
                    "minimumRole": minimum_role.value,
                },
            )
        return current_user

    return _min_role_checker


def verify_trip_room_access(
    db: Session,
    trip_id: str,
    user: User,
    minimum_room_role: UserRole = UserRole.VIEWER,
) -> UserRole:
    """Verify a user's effective role inside a specific Trip Room (Admin, Leader, or Membership)."""
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip room '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    # System Admins have full administrative access
    if normalize_role(user.role) == UserRole.ADMIN:
        return UserRole.ADMIN

    # Trip owner is always the Trip Leader
    if trip.leader_user_id == user.id:
        effective_role = UserRole.LEADER
    else:
        membership = db.scalar(
            select(TripMembership).where(
                TripMembership.trip_id == trip_id,
                TripMembership.user_id == user.id,
            )
        )
        if membership is None:
            raise PermissionDeniedException(
                message="You are not a participant of this Trip Room.",
                error_code="NOT_TRIP_PARTICIPANT",
            )
        effective_role = normalize_role(membership.room_role)

    if not has_minimum_role(effective_role, minimum_room_role):
        raise PermissionDeniedException(
            message=(
                f"Room role '{effective_role.value}' does not meet required room role "
                f"'{minimum_room_role.value}'."
            ),
            error_code="INSUFFICIENT_ROOM_PERMISSIONS",
            details={
                "effectiveRoomRole": effective_role.value,
                "requiredRoomRole": minimum_room_role.value,
            },
        )

    return effective_role
