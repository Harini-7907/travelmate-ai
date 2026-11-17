from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from enum import Enum
import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional
import uuid

import jwt

from app.core.config import settings
from app.core.exceptions import AuthenticationException

PBKDF2_ALGORITHM = "sha256"
PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16


class UserRole(str, Enum):
    """Four-tier RBAC model per PRD Section 3, 4.1, and 10.1."""

    VIEWER = "viewer"
    PLANNER = "planner"
    LEADER = "leader"
    ADMIN = "admin"


ROLE_HIERARCHY: Dict[UserRole, int] = {
    UserRole.VIEWER: 1,
    UserRole.PLANNER: 2,
    UserRole.LEADER: 3,
    UserRole.ADMIN: 4,
}


def normalize_role(role: str | UserRole) -> UserRole:
    """Convert a string or UserRole into a validated UserRole enum."""
    if isinstance(role, UserRole):
        return role
    try:
        return UserRole(role.lower().strip())
    except ValueError as exc:
        raise ValueError(f"Invalid role '{role}'. Expected one of {[r.value for r in UserRole]}.") from exc


def has_minimum_role(user_role: str | UserRole, minimum_role: UserRole) -> bool:
    """Return True if user_role meets or exceeds minimum_role in the 4-tier hierarchy."""
    normalized = normalize_role(user_role)
    return ROLE_HIERARCHY[normalized] >= ROLE_HIERARCHY[minimum_role]


def has_any_role(user_role: str | UserRole, allowed_roles: Sequence[UserRole]) -> bool:
    """Return True if user_role is in allowed_roles."""
    normalized = normalize_role(user_role)
    return normalized in allowed_roles


def get_role_permissions(user_role: str | UserRole) -> Dict[str, bool]:
    """Compute explicit capability flags for a given RBAC role per PRD Section 6 & 10.1."""
    role = normalize_role(user_role)
    return {
        "can_view_board": has_minimum_role(role, UserRole.VIEWER),
        "can_ask_concierge": has_minimum_role(role, UserRole.VIEWER),
        "can_pin_or_move_items": has_minimum_role(role, UserRole.PLANNER),
        "can_cast_vote": has_minimum_role(role, UserRole.PLANNER),
        "can_open_vote": has_minimum_role(role, UserRole.LEADER),
        "can_lock_or_override_items": has_minimum_role(role, UserRole.LEADER),
        "can_moderate_room": has_minimum_role(role, UserRole.LEADER),
        "can_manage_venue_datasets": has_minimum_role(role, UserRole.ADMIN),
        "can_manage_user_roles": has_minimum_role(role, UserRole.ADMIN),
    }


def hash_password(plain_password: str) -> str:
    """Hash a password using OWASP-recommended PBKDF2-HMAC-SHA256 with random salt."""
    if not plain_password:
        raise ValueError("Password must not be empty.")
    salt = secrets.token_hex(SALT_BYTES)
    derived = hashlib.pbkdf2_hmac(
        PBKDF2_ALGORITHM,
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_{PBKDF2_ALGORITHM}${PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash in constant time."""
    if not plain_password or not password_hash:
        return False
    try:
        scheme, iterations_str, salt, expected_hex = password_hash.split("$", 3)
        if not scheme.startswith("pbkdf2_"):
            return False
        algorithm = scheme.replace("pbkdf2_", "", 1)
        iterations = int(iterations_str)
        candidate_hex = hashlib.pbkdf2_hmac(
            algorithm,
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return hmac.compare_digest(candidate_hex, expected_hex)
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str,
    email: str,
    role: str | UserRole,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Issue a short-lived JWT access token (<= 1 hour per PRD Section 10.1)."""
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    expire = now + delta
    normalized_role = normalize_role(role).value
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "email": email,
        "role": normalized_role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    subject: str,
    email: str,
    role: str | UserRole,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Issue a JWT refresh token for obtaining new access tokens."""
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )
    expire = now + delta
    normalized_role = normalize_role(role).value
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "email": email,
        "role": normalized_role,
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_jwt_token(token: str, expected_type: str = "access") -> Dict[str, Any]:
    """Decode and validate a JWT token, raising AuthenticationException on failure."""
    if not token or not token.strip():
        raise AuthenticationException(
            message="Authentication token is missing.",
            error_code="MISSING_TOKEN",
        )
    try:
        payload: Dict[str, Any] = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationException(
            message="Authentication token has expired.",
            error_code="TOKEN_EXPIRED",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationException(
            message="Authentication token is invalid or malformed.",
            error_code="INVALID_TOKEN",
        ) from exc

    token_type = payload.get("type")
    if expected_type and token_type != expected_type:
        raise AuthenticationException(
            message=f"Expected '{expected_type}' token but received '{token_type}'.",
            error_code="INVALID_TOKEN_TYPE",
        )

    return payload
