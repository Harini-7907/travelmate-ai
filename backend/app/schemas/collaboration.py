from datetime import datetime, time
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import UserRole
from app.models.enums import LifecycleStage, MessageType, SplitType
from app.schemas.auth import ALLOWED_DIETARY_TAGS


class WsTicketResponse(BaseModel):
    """Short-lived, single-use WebSocket authentication ticket response."""

    model_config = ConfigDict(populate_by_name=True)

    ticket: str
    trip_id: str = Field(..., alias="tripId")
    expires_in: int = Field(..., alias="expiresIn")
    ws_url: str = Field(..., alias="wsUrl")


class PresenceParticipantSchema(BaseModel):
    """Public participant presence state (excludes email, password_hash, and private fields)."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str = Field(..., alias="userId")
    display_name: str = Field(..., alias="displayName")
    room_role: UserRole = Field(..., alias="roomRole")
    is_online: bool = Field(default=True, alias="isOnline")
    connection_count: int = Field(default=1, alias="connectionCount")


class PresenceStateResponse(BaseModel):
    """Current live presence roster for a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    participant_count: int = Field(..., alias="participantCount")
    leader_online: bool = Field(..., alias="leaderOnline")
    active_participants: List[PresenceParticipantSchema] = Field(
        ..., alias="activeParticipants"
    )


class VenueCreateRequest(BaseModel):
    """Request schema for creating a destination venue record (Admin only per PRD Section 6.3 & 10.1)."""

    model_config = ConfigDict(populate_by_name=True)

    external_id: Optional[str] = Field(default=None, alias="venueId", max_length=64)
    destination: str = Field(..., min_length=2, max_length=160)
    name: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="activity", min_length=2, max_length=64)
    price_per_person: Decimal = Field(
        default=Decimal("25.00"), alias="pricePerPerson", gt=Decimal("0.00")
    )
    hours_open: time = Field(default=time(9, 0), alias="hoursOpen")
    hours_close: time = Field(default=time(22, 0), alias="hoursClose")
    lat: float = Field(default=38.7139, ge=-90.0, le=90.0)
    lng: float = Field(default=-9.1394, ge=-180.0, le=180.0)
    rating: float = Field(default=4.5, ge=0.0, le=5.0)
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    description: str = Field(default="", max_length=2000)

    @field_validator("dietary_tags")
    @classmethod
    def validate_venue_dietary_tags(cls, tags: List[str]) -> List[str]:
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

    @model_validator(mode="after")
    def validate_operating_window(self) -> "VenueCreateRequest":
        if self.hours_close <= self.hours_open:
            raise ValueError("hoursClose must be after hoursOpen.")
        return self


class VenueResponse(BaseModel):
    """Public venue metadata response matching PRD Section 7.3.2."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    venue_id: str = Field(..., alias="venueId")
    destination: str
    name: str
    category: str
    price_per_person: float = Field(..., alias="pricePerPerson")
    dietary_tags: List[str] = Field(..., alias="dietaryTags")
    hours: Dict[str, str]
    coordinates: Dict[str, float]
    rating: float
    description: str


class DestinationVenuesResponse(BaseModel):
    """Response for GET /api/v1/destinations/{destination}/venues."""

    model_config = ConfigDict(populate_by_name=True)

    destination: str
    venues: List[VenueResponse]


class ItineraryItemCreateRequest(BaseModel):
    """Request schema for adding an itinerary item referencing an existing catalog venue."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId", min_length=1)
    day_index: int = Field(..., alias="dayIndex", ge=0, le=365)
    start_time: time = Field(..., alias="startTime")
    end_time: time = Field(..., alias="endTime")
    split_type: SplitType = Field(default=SplitType.EVEN, alias="splitType")
    custom_cost_override: Optional[Decimal] = Field(
        default=None, alias="customCostOverride", ge=Decimal("0.00")
    )
    notes: Optional[str] = Field(default=None, max_length=1000)
    client_request_id: Optional[str] = Field(default=None, alias="clientRequestId")

    @field_validator("venue_id")
    @classmethod
    def validate_venue_id_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("venueId must not be empty.")
        return cleaned

    @model_validator(mode="after")
    def validate_time_slot(self) -> "ItineraryItemCreateRequest":
        if self.end_time <= self.start_time:
            raise ValueError("endTime must be after startTime.")
        return self


class ItineraryItemUpdateRequest(BaseModel):
    """Request schema for editing an existing itinerary item with optimistic concurrency."""

    model_config = ConfigDict(populate_by_name=True)

    expected_version: int = Field(..., alias="expectedVersion", ge=1)
    venue_id: Optional[str] = Field(default=None, alias="venueId")
    day_index: Optional[int] = Field(default=None, alias="dayIndex", ge=0, le=365)
    start_time: Optional[time] = Field(default=None, alias="startTime")
    end_time: Optional[time] = Field(default=None, alias="endTime")
    split_type: Optional[SplitType] = Field(default=None, alias="splitType")
    custom_cost_override: Optional[Decimal] = Field(
        default=None, alias="customCostOverride", ge=Decimal("0.00")
    )
    override_lock: bool = Field(default=False, alias="overrideLock")
    client_request_id: Optional[str] = Field(default=None, alias="clientRequestId")

    @model_validator(mode="before")
    @classmethod
    def accept_position_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            for key in ("positionVersion", "position_version", "version", "revision"):
                if (
                    key in values
                    and "expectedVersion" not in values
                    and "expected_version" not in values
                ):
                    return {**values, "expectedVersion": values[key]}
        return values


class ItineraryItemMoveRequest(BaseModel):
    """Request schema for moving an itinerary item to a new day or time slot."""

    model_config = ConfigDict(populate_by_name=True)

    expected_version: int = Field(..., alias="expectedVersion", ge=1)
    day_index: int = Field(..., alias="dayIndex", ge=0, le=365)
    start_time: time = Field(..., alias="startTime")
    end_time: time = Field(..., alias="endTime")
    override_lock: bool = Field(default=False, alias="overrideLock")
    client_request_id: Optional[str] = Field(default=None, alias="clientRequestId")

    @model_validator(mode="before")
    @classmethod
    def accept_position_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            for key in ("positionVersion", "position_version", "version", "revision"):
                if (
                    key in values
                    and "expectedVersion" not in values
                    and "expected_version" not in values
                ):
                    return {**values, "expectedVersion": values[key]}
        return values

    @model_validator(mode="after")
    def validate_time_window(self) -> "ItineraryItemMoveRequest":
        if self.end_time <= self.start_time:
            raise ValueError("endTime must be after startTime.")
        return self


class ItineraryItemLockRequest(BaseModel):
    """Request schema for locking or unlocking an itinerary item (Leader/Admin only)."""

    model_config = ConfigDict(populate_by_name=True)

    locked: bool = Field(default=True)
    expected_version: Optional[int] = Field(default=None, alias="expectedVersion", ge=1)


class ItineraryItemResponse(BaseModel):
    """Serialized itinerary item state on the collaborative trip board."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    item_id: str = Field(..., alias="itemId")
    trip_id: str = Field(..., alias="tripId")
    venue_id: str = Field(..., alias="venueId")
    venue_name: str = Field(..., alias="venueName")
    venue_category: str = Field(..., alias="venueCategory")
    price_per_person: float = Field(..., alias="pricePerPerson")
    day_index: int = Field(..., alias="dayIndex")
    start_time: str = Field(..., alias="startTime")
    end_time: str = Field(..., alias="endTime")
    lifecycle_stage: LifecycleStage = Field(..., alias="lifecycleStage")
    position_version: int = Field(..., alias="positionVersion")
    split_type: SplitType = Field(..., alias="splitType")
    custom_cost_override: Optional[float] = Field(
        default=None, alias="customCostOverride"
    )
    pinned_by_user_id: Optional[str] = Field(default=None, alias="pinnedByUserId")
    vote_closes_at: Optional[datetime] = Field(default=None, alias="voteClosesAt")
    created_at: datetime = Field(..., alias="createdAt")
    updated_at: datetime = Field(..., alias="updatedAt")


class BoardListResponse(BaseModel):
    """Collection of itinerary items on a Trip Room's board."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    items: List[ItineraryItemResponse]
    total: int


class ChatMessageCreateRequest(BaseModel):
    """Request schema for sending a persistent group chat message."""

    model_config = ConfigDict(populate_by_name=True)

    body: str = Field(..., min_length=1, max_length=2000)
    client_message_id: Optional[str] = Field(
        default=None, alias="clientMessageId", max_length=64
    )
    reactions: Dict[str, int] = Field(default_factory=dict)

    @field_validator("body")
    @classmethod
    def validate_non_empty_body(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Chat message body cannot be empty or whitespace only.")
        if len(cleaned) > 2000:
            raise ValueError("Chat message body cannot exceed 2000 characters.")
        return cleaned


class ChatMessageResponse(BaseModel):
    """Serialized persistent group chat message."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    message_id: str = Field(..., alias="messageId")
    trip_id: str = Field(..., alias="tripId")
    user_id: Optional[str] = Field(default=None, alias="userId")
    sender_name: str = Field(..., alias="senderName")
    msg_type: MessageType = Field(..., alias="msgType")
    body: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    ts: int
    ts_seconds: int = Field(..., alias="tsSeconds")
    timestamp: datetime
    created_at: datetime = Field(..., alias="createdAt")


class ChatHistoryResponse(BaseModel):
    """Paginated chat history response for a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    messages: List[ChatMessageResponse]
    total: int
    limit: int
    offset: int


class VoteOpenRequest(BaseModel):
    """Request schema for opening a contested-slot vote (Leader/Admin only)."""

    model_config = ConfigDict(populate_by_name=True)

    candidate_venue_ids: List[str] = Field(
        default_factory=list, alias="candidateVenueIds"
    )
    duration_seconds: int = Field(
        default=300, alias="durationSeconds", ge=10, le=86400
    )
    closes_at: Optional[datetime] = Field(default=None, alias="closesAt")


class VoteCastRequest(BaseModel):
    """Request schema for casting a participant's vote on a contested slot."""

    model_config = ConfigDict(populate_by_name=True)

    choice_venue_id: Optional[str] = Field(default=None, alias="choiceVenueId")


class VoteResolveRequest(BaseModel):
    """Request schema for closing and resolving a contested-slot vote (Leader/Admin only)."""

    model_config = ConfigDict(populate_by_name=True)

    winning_venue_id: Optional[str] = Field(default=None, alias="winningVenueId")


class VoteStateResponse(BaseModel):
    """Current or resolved vote tally state for a contested itinerary slot."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    item_id: str = Field(..., alias="itemId")
    lifecycle_stage: LifecycleStage = Field(..., alias="lifecycleStage")
    candidate_venue_ids: List[str] = Field(..., alias="candidateVenueIds")
    tally: Dict[str, int]
    total_votes: int = Field(..., alias="totalVotes")
    voter_user_ids: List[str] = Field(..., alias="voterUserIds")
    winning_venue_id: Optional[str] = Field(default=None, alias="winningVenueId")
    closes_at: Optional[datetime] = Field(default=None, alias="closesAt")
    position_version: int = Field(..., alias="positionVersion")


class WebSocketEventEnvelope(BaseModel):
    """Consistent WebSocket event protocol envelope (PRD Section 7.3.4 & Phase 4 Section 7)."""

    model_config = ConfigDict(populate_by_name=True)

    event: str
    event_id: str = Field(..., alias="eventId")
    sequence: int
    trip_id: str = Field(..., alias="tripId")
    payload: Dict[str, Any]
    timestamp: str
    ts: int


class RoomSyncResponse(BaseModel):
    """Full room synchronization snapshot for newly joined or reconnecting clients."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    current_sequence: int = Field(..., alias="currentSequence")
    board: List[ItineraryItemResponse]
    recent_chat: List[ChatMessageResponse] = Field(..., alias="recentChat")
    presence: PresenceStateResponse
    missed_events: List[Dict[str, Any]] = Field(
        default_factory=list, alias="missedEvents"
    )
    synced_at: datetime = Field(..., alias="syncedAt")
