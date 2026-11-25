from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import UserRole

ALLOWED_DIETARY_TAGS = {
    "vegetarian",
    "vegan",
    "halal",
    "gluten-free",
    "kosher",
    "nut-free",
    "dairy-free",
}


class UserRegisterRequest(BaseModel):
    """Request schema for user registration (POST /api/v1/auth/register)."""

    model_config = ConfigDict(populate_by_name=True)

    email: str = Field(..., min_length=5, max_length=255, examples=["leader@travelmate.ai"])
    password: str = Field(..., min_length=8, max_length=128, examples=["StrongPass!2026"])
    display_name: str = Field(
        ...,
        alias="displayName",
        min_length=2,
        max_length=120,
        examples=["Sofia Martins"],
    )
    role: Optional[str] = Field(default=None, examples=["planner"])
    budget_ceiling: Decimal = Field(
        default=Decimal("500.00"),
        alias="budgetCeiling",
        ge=Decimal("0.00"),
        examples=[500.00],
    )
    dietary_tags: List[str] = Field(
        default_factory=list,
        alias="dietaryTags",
        examples=[["vegetarian"]],
    )

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address format.")
        local_part, domain_part = cleaned.split("@", 1)
        if not local_part or not domain_part:
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("dietary_tags")
    @classmethod
    def validate_dietary_tags(cls, tags: List[str]) -> List[str]:
        normalized: List[str] = []
        for tag in tags:
            clean_tag = tag.strip().lower()
            if clean_tag not in ALLOWED_DIETARY_TAGS:
                raise ValueError(
                    f"Unsupported dietary tag '{tag}'. Allowed: {sorted(ALLOWED_DIETARY_TAGS)}"
                )
            if clean_tag not in normalized:
                normalized.append(clean_tag)
        return normalized

    @field_validator("role")
    @classmethod
    def validate_public_registration_role(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned in {UserRole.ADMIN.value, UserRole.LEADER.value}:
            raise ValueError(
                f"Public registration cannot assign privileged role '{value}'. "
                "Self-assignment of administrative or leader privileges is strictly forbidden."
            )
        if cleaned not in {UserRole.PLANNER.value}:
            raise ValueError(
                f"Invalid registration role '{value}'. Public registration only creates standard '{UserRole.PLANNER.value}' accounts."
            )
        return cleaned


class UserLoginRequest(BaseModel):
    """Request schema for user login (POST /api/v1/auth/login)."""

    email: str = Field(..., examples=["leader@travelmate.ai"])
    password: str = Field(..., min_length=1, examples=["StrongPass!2026"])

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class TokenRefreshRequest(BaseModel):
    """Request schema for refreshing an access token (POST /api/v1/auth/refresh)."""

    model_config = ConfigDict(populate_by_name=True)

    refresh_token: str = Field(..., alias="refreshToken", min_length=10)


class RoleUpdateRequest(BaseModel):
    """Admin request schema for updating a user's RBAC role."""

    role: UserRole


class UserResponse(BaseModel):
    """Public user profile representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    email: str
    display_name: str = Field(..., alias="displayName")
    role: UserRole
    budget_ceiling: float = Field(..., alias="budgetCeiling")
    dietary_tags: List[str] = Field(..., alias="dietaryTags")
    is_active: bool = Field(..., alias="isActive")
    created_at: datetime = Field(..., alias="createdAt")


class AuthTokenResponse(BaseModel):
    """JWT authentication response containing access/refresh tokens and user profile."""

    model_config = ConfigDict(populate_by_name=True)

    access_token: str = Field(..., alias="accessToken")
    refresh_token: str = Field(..., alias="refreshToken")
    token_type: str = Field(default="bearer", alias="tokenType")
    expires_in: int = Field(..., alias="expiresIn")
    user: UserResponse


class RolePermissionsResponse(BaseModel):
    """Response detailing a user's active RBAC role and server-enforced permissions."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str = Field(..., alias="userId")
    email: str
    role: UserRole
    permissions: Dict[str, bool]
