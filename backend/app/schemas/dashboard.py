from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class InteractionCreateRequest(BaseModel):
    """Payload to log a user-venue affinity interaction (PRD Section 6.3 & 7.2.2)."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: Optional[str] = Field(default=None, alias="venueId", max_length=64)
    destination: Optional[str] = Field(default=None, max_length=160)
    category: Optional[str] = Field(default=None, max_length=64)
    liked: bool = Field(default=True)
    trip_id: Optional[str] = Field(default=None, alias="tripId", max_length=64)
    co_traveled_with: List[str] = Field(default_factory=list, alias="coTraveledWith")
    # Anti-spoofing field: if supplied by client, MUST match authenticated JWT user
    user_id: Optional[str] = Field(default=None, alias="userId", max_length=64)

    @field_validator("destination", "category")
    @classmethod
    def clean_text_fields(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None

    @field_validator("co_traveled_with")
    @classmethod
    def clean_co_traveled_with(cls, v: List[str]) -> List[str]:
        cleaned: List[str] = []
        seen = set()
        for item in v:
            if not isinstance(item, str):
                continue
            uid = item.strip()
            if uid and uid not in seen:
                seen.add(uid)
                cleaned.append(uid)
        return cleaned

    @model_validator(mode="after")
    def validate_venue_or_destination_category(self) -> "InteractionCreateRequest":
        if not self.venue_id and not (self.destination and self.category):
            raise ValueError(
                "Either venueId or both destination and category must be provided."
            )
        return self


class InteractionResponse(BaseModel):
    """Recorded interaction response schema."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    user_id: str = Field(..., alias="userId")
    trip_id: Optional[str] = Field(default=None, alias="tripId")
    venue_id: Optional[str] = Field(default=None, alias="venueId")
    destination: str
    category: str
    liked: bool
    co_traveled_with: List[str] = Field(default_factory=list, alias="coTraveledWith")
    created_at: datetime = Field(..., alias="createdAt")


class CategoryAffinitySchema(BaseModel):
    """Aggregated positive and negative interaction counts per category."""

    model_config = ConfigDict(populate_by_name=True)

    category: str
    positive_count: int = Field(..., alias="positiveCount")
    negative_count: int = Field(..., alias="negativeCount")
    net_score: int = Field(..., alias="netScore")


class TravelPreferenceProfileSchema(BaseModel):
    """Personal travel preference profile aggregated deterministically from user profile and interaction history."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str = Field(..., alias="userId")
    display_name: str = Field(..., alias="displayName")
    email: str
    role: str
    budget_ceiling: Decimal = Field(..., alias="budgetCeiling")
    currency: str = Field(default="EUR")
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    favored_categories: List[str] = Field(default_factory=list, alias="favoredCategories")
    disliked_categories: List[str] = Field(default_factory=list, alias="dislikedCategories")
    category_affinities: List[CategoryAffinitySchema] = Field(
        default_factory=list, alias="categoryAffinities"
    )
    total_interactions: int = Field(default=0, alias="totalInteractions")
    positive_interactions: int = Field(default=0, alias="positiveInteractions")
    negative_interactions: int = Field(default=0, alias="negativeInteractions")


class DashboardTripSchema(BaseModel):
    """Trip summary item formatted for the user dashboard."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    name: str
    destination: str
    start_date: Optional[date] = Field(default=None, alias="startDate")
    end_date: Optional[date] = Field(default=None, alias="endDate")
    status: str
    my_room_role: str = Field(..., alias="myRoomRole")
    is_leader: bool = Field(..., alias="isLeader")
    participant_count: int = Field(..., alias="participantCount")
    total_budget: Decimal = Field(..., alias="totalBudget")
    currency: str = Field(default="EUR")
    can_rejoin: bool = Field(default=False, alias="canRejoin")
    rejoin_ws_url: Optional[str] = Field(default=None, alias="rejoinWsUrl")
    invite_code: Optional[str] = Field(default=None, alias="inviteCode")
    created_at: datetime = Field(..., alias="createdAt")


class DashboardSummarySchema(BaseModel):
    """High-level metrics for the personal dashboard."""

    model_config = ConfigDict(populate_by_name=True)

    total_trips: int = Field(..., alias="totalTrips")
    active_trip_count: int = Field(..., alias="activeTripCount")
    past_trip_count: int = Field(..., alias="pastTripCount")
    finalized_trip_count: int = Field(..., alias="finalizedTripCount")


class UserDashboardResponse(BaseModel):
    """Complete home base user dashboard response (PRD Section 6.3)."""

    model_config = ConfigDict(populate_by_name=True)

    user: TravelPreferenceProfileSchema
    active_trips: List[DashboardTripSchema] = Field(
        default_factory=list, alias="activeTrips"
    )
    past_trips: List[DashboardTripSchema] = Field(
        default_factory=list, alias="pastTrips"
    )
    finalized_trips: List[DashboardTripSchema] = Field(
        default_factory=list, alias="finalizedTrips"
    )
    quick_rejoin_trips: List[DashboardTripSchema] = Field(
        default_factory=list, alias="quickRejoinTrips"
    )
    summary: DashboardSummarySchema
