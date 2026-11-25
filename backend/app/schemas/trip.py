from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import UserRole
from app.models.enums import InvitationStatus, TripStatus


class TripCreateRequest(BaseModel):
    """Request schema for creating a new Trip Room (POST /api/v1/trips)."""

    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=160,
        examples=["Lisbon Autumn War Room"],
    )
    destination: str = Field(
        ...,
        min_length=2,
        max_length=160,
        examples=["Lisbon, Portugal"],
    )
    start_date: date = Field(..., alias="startDate", examples=["2026-11-10"])
    end_date: date = Field(..., alias="endDate", examples=["2026-11-14"])
    total_budget: Decimal = Field(
        ...,
        alias="totalBudget",
        gt=Decimal("0.00"),
        examples=[1200.00],
    )
    max_participants: int = Field(
        default=8,
        alias="maxParticipants",
        ge=1,
        le=50,
        examples=[8],
    )

    @model_validator(mode="before")
    @classmethod
    def accept_trip_name_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            if "tripName" in values and "name" not in values:
                values = {**values, "name": values["tripName"]}
            elif "trip_name" in values and "name" not in values:
                values = {**values, "name": values["trip_name"]}
        return values

    @field_validator("destination")
    @classmethod
    def validate_destination(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Destination must be at least 2 characters long.")
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Trip name must be at least 2 characters long.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates_and_default_name(self) -> "TripCreateRequest":
        if self.end_date < self.start_date:
            raise ValueError("endDate must be on or after startDate.")
        if not self.name:
            self.name = f"{self.destination} Trip"
        return self


class TripUpdateRequest(BaseModel):
    """Request schema for updating permitted Trip Room details (PATCH /api/v1/trips/{trip_id})."""

    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    destination: Optional[str] = Field(default=None, min_length=2, max_length=160)
    start_date: Optional[date] = Field(default=None, alias="startDate")
    end_date: Optional[date] = Field(default=None, alias="endDate")
    total_budget: Optional[Decimal] = Field(
        default=None, alias="totalBudget", gt=Decimal("0.00")
    )
    max_participants: Optional[int] = Field(
        default=None, alias="maxParticipants", ge=1, le=50
    )
    status: Optional[TripStatus] = Field(default=None)
    is_locked: Optional[bool] = Field(default=None, alias="isLocked")

    @model_validator(mode="before")
    @classmethod
    def accept_trip_name_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            if "tripName" in values and "name" not in values:
                values = {**values, "name": values["tripName"]}
            elif "trip_name" in values and "name" not in values:
                values = {**values, "name": values["trip_name"]}
        return values

    @field_validator("name", "destination")
    @classmethod
    def strip_strings(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Field must be at least 2 characters long.")
        return cleaned

    @model_validator(mode="after")
    def validate_date_order_if_both_present(self) -> "TripUpdateRequest":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("endDate must be on or after startDate.")
        return self


class TripMemberResponse(BaseModel):
    """Participant representation within a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    user_id: str = Field(..., alias="userId")
    email: str
    display_name: str = Field(..., alias="displayName")
    room_role: UserRole = Field(..., alias="roomRole")
    personal_budget_ceiling: Optional[float] = Field(
        default=None, alias="personalBudgetCeiling"
    )
    weight_share: float = Field(..., alias="weightShare")
    is_muted: bool = Field(..., alias="isMuted")
    is_leader: bool = Field(..., alias="isLeader")
    joined_at: datetime = Field(..., alias="joinedAt")


class TripResponse(BaseModel):
    """Full Trip Room response schema matching PRD Section 7.3.1 plus rich room metadata."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    trip_id: str = Field(..., alias="tripId")
    name: str
    destination: str
    start_date: date = Field(..., alias="startDate")
    end_date: date = Field(..., alias="endDate")
    total_budget: float = Field(..., alias="totalBudget")
    max_participants: int = Field(..., alias="maxParticipants")
    participant_count: int = Field(..., alias="participantCount")
    invite_code: Optional[str] = Field(default=None, alias="inviteCode")
    status: TripStatus
    is_locked: bool = Field(..., alias="isLocked")
    leader_user_id: str = Field(..., alias="leaderUserId")
    my_room_role: Optional[UserRole] = Field(default=None, alias="myRoomRole")
    finalized_at: Optional[datetime] = Field(default=None, alias="finalizedAt")
    created_at: datetime = Field(..., alias="createdAt")
    updated_at: datetime = Field(..., alias="updatedAt")


class TripListResponse(BaseModel):
    """Paginated/collection response for trips the current user belongs to."""

    model_config = ConfigDict(populate_by_name=True)

    trips: List[TripResponse]
    total: int


class TripDeleteResponse(BaseModel):
    """Confirmation response when closing or deleting a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    status: str
    message: str


class InvitationCreateRequest(BaseModel):
    """Request schema for creating or regenerating a Trip Room invitation."""

    model_config = ConfigDict(populate_by_name=True)

    assigned_role: str = Field(default=UserRole.PLANNER.value, alias="assignedRole")
    invitee_email: Optional[str] = Field(default=None, alias="inviteeEmail")
    expires_in_hours: Optional[int] = Field(
        default=168, alias="expiresInHours", ge=1, le=720
    )
    expires_at: Optional[datetime] = Field(default=None, alias="expiresAt")
    regenerate: bool = Field(default=False)

    @field_validator("invitee_email")
    @classmethod
    def validate_optional_email(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid inviteeEmail format.")
        return cleaned


class InvitationJoinRequest(BaseModel):
    """Request schema for joining a Trip Room using an invitation code."""

    model_config = ConfigDict(populate_by_name=True)

    invite_code: str = Field(..., alias="inviteCode", min_length=3, max_length=64)

    @model_validator(mode="before")
    @classmethod
    def accept_code_aliases(cls, values: Any) -> Any:
        if isinstance(values, dict):
            for key in ("code", "invitationCode", "invitation_code", "token"):
                if key in values and "inviteCode" not in values and "invite_code" not in values:
                    return {**values, "inviteCode": values[key]}
        return values

    @field_validator("invite_code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Invitation code must not be empty.")
        return cleaned


class InvitationResponse(BaseModel):
    """Trip Room invitation representation with sensitive-field masking support."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    trip_id: str = Field(..., alias="tripId")
    code: Optional[str] = Field(default=None, description="Masked for non-leader viewers")
    assigned_role: UserRole = Field(..., alias="assignedRole")
    status: InvitationStatus
    invitee_email: Optional[str] = Field(default=None, alias="inviteeEmail")
    invited_by_user_id: str = Field(..., alias="invitedByUserId")
    expires_at: Optional[datetime] = Field(default=None, alias="expiresAt")
    created_at: datetime = Field(..., alias="createdAt")


class InvitationListResponse(BaseModel):
    """List of invitations for a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    active_invite_code: Optional[str] = Field(default=None, alias="activeInviteCode")
    invitations: List[InvitationResponse]


class JoinTripResponse(BaseModel):
    """Response returned when a user successfully joins a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    membership: TripMemberResponse
    trip: TripResponse


class MemberUpdateRequest(BaseModel):
    """Request schema for updating a participant's role or room settings."""

    model_config = ConfigDict(populate_by_name=True)

    room_role: Optional[str] = Field(default=None, alias="roomRole")
    transfer_leadership: bool = Field(default=False, alias="transferLeadership")
    personal_budget_ceiling: Optional[Decimal] = Field(
        default=None, alias="personalBudgetCeiling", ge=Decimal("0.00")
    )
    weight_share: Optional[Decimal] = Field(
        default=None, alias="weightShare", gt=Decimal("0.00")
    )
    is_muted: Optional[bool] = Field(default=None, alias="isMuted")


class MemberListResponse(BaseModel):
    """Response listing all participants in a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    leader_user_id: str = Field(..., alias="leaderUserId")
    participant_count: int = Field(..., alias="participantCount")
    max_participants: int = Field(..., alias="maxParticipants")
    members: List[TripMemberResponse]


class MemberRemoveResponse(BaseModel):
    """Confirmation response when removing a participant or leaving a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    removed_user_id: str = Field(..., alias="removedUserId")
    action: str
    details: Dict[str, Any] = Field(default_factory=dict)
