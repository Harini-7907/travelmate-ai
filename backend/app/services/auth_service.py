from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import (
    AuthenticationException,
    ConflictException,
    NotFoundException,
)
from app.core.security import (
    UserRole,
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import AuthTokenResponse, UserRegisterRequest, UserResponse


def register_user(db: Session, payload: UserRegisterRequest) -> User:
    """Register a new user after checking for email uniqueness and hashing password.

    Public registration always creates a standard account with role 'planner'.
    Client-supplied roles cannot influence created user privileges.
    """
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise ConflictException(
            message=f"A user with email '{payload.email}' is already registered.",
            error_code="EMAIL_ALREADY_REGISTERED",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name.strip(),
        role=UserRole.PLANNER.value,
        budget_ceiling=payload.budget_ceiling,
        dietary_tags=list(payload.dietary_tags),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Validate user credentials and return the authenticated User instance."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        raise AuthenticationException(
            message="Invalid email or password.",
            error_code="INVALID_CREDENTIALS",
        )

    if not user.is_active:
        raise AuthenticationException(
            message="User account is inactive.",
            error_code="INACTIVE_USER",
        )

    return user


def build_token_response(user: User) -> AuthTokenResponse:
    """Issue a fresh access token and refresh token pair for a validated user."""
    access_token = create_access_token(
        subject=user.id,
        email=user.email,
        role=user.role,
    )
    refresh_token = create_refresh_token(
        subject=user.id,
        email=user.email,
        role=user.role,
    )
    return AuthTokenResponse(
        accessToken=access_token,
        refreshToken=refresh_token,
        tokenType="bearer",
        expiresIn=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


def refresh_access_token(db: Session, refresh_token: str) -> AuthTokenResponse:
    """Validate a refresh token and issue a new access/refresh token pair."""
    payload = decode_jwt_token(refresh_token, expected_type="refresh")
    user_id = str(payload.get("sub", ""))
    user = db.get(User, user_id)
    if user is None:
        raise AuthenticationException(
            message="User referenced by token no longer exists.",
            error_code="USER_NOT_FOUND",
        )
    if not user.is_active:
        raise AuthenticationException(
            message="User account is inactive.",
            error_code="INACTIVE_USER",
        )
    return build_token_response(user)


def update_user_role(db: Session, target_user_id: str, new_role: UserRole) -> User:
    """Update a user's system-wide RBAC role (Admin action)."""
    user = db.get(User, target_user_id)
    if user is None:
        raise NotFoundException(
            message=f"User '{target_user_id}' was not found.",
            error_code="USER_NOT_FOUND",
        )
    user.role = new_role.value
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
