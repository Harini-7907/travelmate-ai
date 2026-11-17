from typing import Dict

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_min_role, require_roles
from app.core.security import UserRole, get_role_permissions, normalize_role
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    RolePermissionsResponse,
    RoleUpdateRequest,
    TokenRefreshRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    build_token_response,
    refresh_access_token,
    register_user,
    update_user_role,
)

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user and issue JWT tokens",
)
def register_endpoint(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    user = register_user(db, payload)
    return build_token_response(user)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user credentials and issue JWT tokens",
)
def login_endpoint(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    user = authenticate_user(db, payload.email, payload.password)
    return build_token_response(user)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Exchange a valid refresh token for a new access token",
)
def refresh_token_endpoint(
    payload: TokenRefreshRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    return refresh_access_token(db, payload.refresh_token)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user profile",
)
def get_me_endpoint(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.get(
    "/permissions",
    response_model=RolePermissionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user's RBAC role and server-enforced permission matrix",
)
def get_permissions_endpoint(
    current_user: User = Depends(require_min_role(UserRole.VIEWER)),
) -> RolePermissionsResponse:
    role = normalize_role(current_user.role)
    return RolePermissionsResponse(
        userId=current_user.id,
        email=current_user.email,
        role=role,
        permissions=get_role_permissions(role),
    )


@router.get(
    "/roles/planner-access",
    status_code=status.HTTP_200_OK,
    summary="Verify Planner-tier RBAC permission (Planner, Leader, Admin)",
)
def verify_planner_access(
    current_user: User = Depends(require_min_role(UserRole.PLANNER)),
) -> Dict[str, str]:
    return {
        "status": "authorized",
        "requiredTier": UserRole.PLANNER.value,
        "activeRole": current_user.role,
    }


@router.get(
    "/roles/leader-access",
    status_code=status.HTTP_200_OK,
    summary="Verify Trip Leader-tier RBAC permission (Leader, Admin)",
)
def verify_leader_access(
    current_user: User = Depends(require_min_role(UserRole.LEADER)),
) -> Dict[str, str]:
    return {
        "status": "authorized",
        "requiredTier": UserRole.LEADER.value,
        "activeRole": current_user.role,
    }


@router.get(
    "/roles/admin-access",
    status_code=status.HTTP_200_OK,
    summary="Verify Admin-only RBAC permission",
)
def verify_admin_access(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, str]:
    return {
        "status": "authorized",
        "requiredTier": UserRole.ADMIN.value,
        "activeRole": current_user.role,
    }


@router.patch(
    "/users/{user_id}/role",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a user's RBAC role (Admin only)",
)
def update_user_role_endpoint(
    user_id: str,
    payload: RoleUpdateRequest,
    _admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> UserResponse:
    updated_user = update_user_role(db, user_id, payload.role)
    return UserResponse.model_validate(updated_user)
