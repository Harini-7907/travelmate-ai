from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import math
import time as time_module
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import verify_trip_room_access
from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, has_minimum_role, normalize_role
from app.models.collaboration import ChatMessage
from app.models.destination import Destination, Venue, VenueDietaryTag
from app.models.enums import LifecycleStage, MessageType, SplitType, TripStatus
from app.models.itinerary import ItemVote, ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.collaboration import (
    BoardListResponse,
    ChatHistoryResponse,
    ChatMessageCreateRequest,
    ChatMessageResponse,
    DestinationVenuesResponse,
    ItineraryItemCreateRequest,
    ItineraryItemLockRequest,
    ItineraryItemMoveRequest,
    ItineraryItemResponse,
    ItineraryItemUpdateRequest,
    PresenceParticipantSchema,
    PresenceStateResponse,
    RoomSyncResponse,
    VenueCreateRequest,
    VenueResponse,
    VoteCastRequest,
    VoteOpenRequest,
    VoteResolveRequest,
    VoteStateResponse,
)
from app.services.spatial_service import (
    build_point_expression,
    find_venues_within_radius,
    is_postgres_session,
)
from app.websocket.manager import ws_manager


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_time(t: time) -> str:
    return t.strftime("%H:%M")


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_earth_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_earth_km * c


# =============================================================================
# Venue Catalog Helpers
# =============================================================================
def serialize_venue(venue: Venue) -> VenueResponse:
    return VenueResponse(
        id=venue.id,
        venueId=venue.external_id or venue.id,
        destination=venue.destination,
        name=venue.name,
        category=venue.category,
        pricePerPerson=float(venue.price_per_person),
        dietaryTags=venue.dietary_tags,
        hours={
            "open": _format_time(venue.hours_open),
            "close": _format_time(venue.hours_close),
        },
        coordinates={"lat": venue.lat, "lng": venue.lng},
        rating=venue.rating,
        description=venue.description,
    )


def create_venue(
    db: Session,
    payload: VenueCreateRequest,
    current_user: User,
) -> VenueResponse:
    """Create and persist a destination Venue record (Admin only per PRD Section 6.3 & 10.1)."""
    if normalize_role(current_user.role) != UserRole.ADMIN:
        raise PermissionDeniedException(
            message="Only administrators with role 'admin' can create or upload venue records.",
            error_code="INSUFFICIENT_PERMISSIONS",
            details={
                "currentRole": current_user.role,
                "allowedRoles": [UserRole.ADMIN.value],
            },
        )

    if payload.external_id:
        existing = db.scalar(
            select(Venue).where(
                or_(
                    Venue.external_id == payload.external_id,
                    Venue.id == payload.external_id,
                )
            )
        )
        if existing is not None:
            raise ConflictException(
                message=f"Venue with ID '{payload.external_id}' already exists.",
                error_code="DUPLICATE_VENUE_ID",
            )

    dest = db.scalar(
        select(Destination).where(
            func.lower(Destination.name) == payload.destination.strip().lower()
        )
    )
    venue = Venue(
        external_id=payload.external_id,
        destination_id=dest.id if dest else None,
        destination=payload.destination.strip(),
        name=payload.name.strip(),
        category=payload.category.strip().lower(),
        price_per_person=payload.price_per_person,
        hours_open=payload.hours_open,
        hours_close=payload.hours_close,
        lat=payload.lat,
        lng=payload.lng,
        coordinates=(
            build_point_expression(payload.lng, payload.lat)
            if is_postgres_session(db)
            else None
        ),
        rating=payload.rating,
        description=payload.description.strip(),
    )
    venue.dietary_tag_rows = [
        VenueDietaryTag(tag=tag.strip().lower())
        for tag in dict.fromkeys(payload.dietary_tags)
        if tag.strip()
    ]
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return serialize_venue(venue)


def list_destination_venues(
    db: Session,
    destination: str,
    near: Optional[str] = None,
    radius_km: float = 2.0,
) -> DestinationVenuesResponse:
    """Return venues for a destination, optionally filtered by proximity (PRD Section 7.3.2).

    Uses PostGIS ST_DWithin on PostgreSQL and falls back to Haversine on SQLite.
    """
    if near:
        try:
            lat_str, lng_str = near.split(",", 1)
            anchor_lat = float(lat_str.strip())
            anchor_lng = float(lng_str.strip())
        except ValueError as exc:
            raise AppException(
                message="Invalid 'near' coordinate format. Expected 'lat,lng'.",
                error_code="INVALID_COORDINATES",
            ) from exc

        matches = find_venues_within_radius(
            db,
            latitude=anchor_lat,
            longitude=anchor_lng,
            radius_km=radius_km,
            destination=destination,
        )
        venues = [v for v, _ in matches]
    else:
        venues = db.scalars(
            select(Venue).where(
                func.lower(Venue.destination) == destination.strip().lower()
            )
        ).all()

    return DestinationVenuesResponse(
        destination=destination,
        venues=[serialize_venue(v) for v in venues],
    )


def _resolve_venue_for_item(
    db: Session,
    venue_id: str,
) -> Venue:
    """Resolve an existing catalog Venue by id or external_id; never create venues implicitly."""
    venue = db.scalar(
        select(Venue).where(
            or_(Venue.id == venue_id, Venue.external_id == venue_id)
        )
    )
    if venue is None:
        raise NotFoundException(
            message=f"Referenced venue '{venue_id}' was not found.",
            error_code="VENUE_NOT_FOUND",
        )
    return venue


# =============================================================================
# Collaborative Itinerary Board Operations
# =============================================================================
def serialize_itinerary_item(item: ItineraryItem) -> ItineraryItemResponse:
    venue = item.venue
    return ItineraryItemResponse(
        id=item.id,
        itemId=item.id,
        tripId=item.trip_id,
        venueId=venue.external_id or venue.id if venue else item.venue_id,
        venueName=venue.name if venue else "Activity",
        venueCategory=venue.category if venue else "activity",
        pricePerPerson=(
            float(item.custom_cost_override)
            if item.custom_cost_override is not None
            else (float(venue.price_per_person) if venue else 0.0)
        ),
        dayIndex=item.day_index,
        startTime=_format_time(item.start_time),
        endTime=_format_time(item.end_time),
        lifecycleStage=LifecycleStage(item.lifecycle_stage),
        positionVersion=item.position_version,
        splitType=SplitType(item.split_type),
        customCostOverride=(
            float(item.custom_cost_override)
            if item.custom_cost_override is not None
            else None
        ),
        pinnedByUserId=item.pinned_by_user_id,
        voteClosesAt=item.vote_closes_at,
        createdAt=item.created_at,
        updatedAt=item.updated_at,
    )


def _validate_day_index_for_trip(trip: Trip, day_index: int) -> None:
    trip_days = (trip.end_date - trip.start_date).days + 1
    if trip_days <= 0 or day_index < 0 or day_index >= trip_days:
        max_valid_day = max(0, trip_days - 1)
        raise AppException(
            message=(
                f"dayIndex {day_index} is outside the trip's valid day range "
                f"(0 to {max_valid_day})."
            ),
            error_code="INVALID_DAY_INDEX",
        )


def _ensure_trip_modifiable(trip: Trip) -> None:
    if trip.is_locked or trip.status == TripStatus.FINALIZED.value:
        raise ConflictException(
            message="Trip Room is locked or finalized and cannot be modified.",
            error_code="TRIP_CLOSED_OR_LOCKED",
        )


def _ensure_leader_connected_for_lock_actions(trip: Trip) -> None:
    if trip.status == TripStatus.LEADER_DISCONNECTED.value:
        raise ConflictException(
            message="Lock and finalize actions are frozen while the Trip Leader is disconnected.",
            error_code="LEADER_DISCONNECTED_FREEZE",
        )


def list_board_items(
    db: Session,
    trip_id: str,
    current_user: User,
) -> BoardListResponse:
    """List all itinerary items on a Trip Room's collaborative canvas."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    items = db.scalars(
        select(ItineraryItem)
        .where(ItineraryItem.trip_id == trip_id)
        .order_by(ItineraryItem.day_index.asc(), ItineraryItem.start_time.asc())
    ).all()
    serialized = [serialize_itinerary_item(it) for it in items]
    return BoardListResponse(tripId=trip_id, items=serialized, total=len(serialized))


def create_board_item(
    db: Session,
    trip_id: str,
    current_user: User,
    payload: ItineraryItemCreateRequest,
) -> Tuple[ItineraryItemResponse, bool]:
    """Create and persist a new itinerary item (Planner, Leader, or Admin).

    Returns (ItineraryItemResponse, is_duplicate_request).
    """
    verify_trip_room_access(db, trip_id, current_user, UserRole.PLANNER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)
    _validate_day_index_for_trip(trip, payload.day_index)

    if ws_manager.check_and_record_request(
        trip_id, current_user.id, payload.client_request_id
    ):
        existing = db.scalars(
            select(ItineraryItem)
            .where(
                ItineraryItem.trip_id == trip_id,
                ItineraryItem.pinned_by_user_id == current_user.id,
                ItineraryItem.day_index == payload.day_index,
                ItineraryItem.start_time == payload.start_time,
            )
            .order_by(ItineraryItem.created_at.desc())
        ).first()
        if existing is not None:
            return serialize_itinerary_item(existing), True

    venue = _resolve_venue_for_item(
        db=db,
        venue_id=payload.venue_id,
    )

    item = ItineraryItem(
        trip_id=trip_id,
        venue_id=venue.id,
        pinned_by_user_id=current_user.id,
        day_index=payload.day_index,
        start_time=payload.start_time,
        end_time=payload.end_time,
        lifecycle_stage=LifecycleStage.DRAFTING.value,
        position_version=1,
        split_type=payload.split_type.value,
        custom_cost_override=payload.custom_cost_override,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_itinerary_item(item), False


def update_board_item(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: ItineraryItemUpdateRequest,
) -> ItineraryItemResponse:
    """Update an itinerary item using optimistic concurrency version checking."""
    effective_role = verify_trip_room_access(db, trip_id, current_user, UserRole.PLANNER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage == LifecycleStage.VOTING.value:
        raise ConflictException(
            message="Itinerary item is locked in an active vote and cannot be edited.",
            error_code="ITEM_IN_VOTING",
            details={"currentItem": serialize_itinerary_item(item).model_dump(by_alias=True, mode="json")},
        )

    if item.lifecycle_stage == LifecycleStage.LOCKED.value:
        can_override = payload.override_lock and has_minimum_role(
            effective_role, UserRole.LEADER
        )
        if not can_override:
            raise ConflictException(
                message="Itinerary item is locked and cannot be edited without Leader override.",
                error_code="ITEM_LOCKED",
                details={"currentItem": serialize_itinerary_item(item).model_dump(by_alias=True, mode="json")},
            )

    if item.position_version != payload.expected_version:
        raise ConflictException(
            message=(
                f"Stale item version: expected {payload.expected_version}, "
                f"but current server version is {item.position_version}."
            ),
            error_code="STALE_ITEM_VERSION",
            details={
                "itemId": item.id,
                "expectedVersion": payload.expected_version,
                "currentVersion": item.position_version,
                "currentItem": serialize_itinerary_item(item).model_dump(
                    by_alias=True, mode="json"
                ),
            },
        )

    next_day = payload.day_index if payload.day_index is not None else item.day_index
    _validate_day_index_for_trip(trip, next_day)

    next_start = payload.start_time if payload.start_time is not None else item.start_time
    next_end = payload.end_time if payload.end_time is not None else item.end_time
    if next_end <= next_start:
        raise AppException(
            message="endTime must be after startTime.",
            error_code="INVALID_TIME_SLOT",
        )

    if payload.venue_id is not None:
        venue = _resolve_venue_for_item(
            db=db,
            venue_id=payload.venue_id,
        )
        item.venue_id = venue.id

    item.day_index = next_day
    item.start_time = next_start
    item.end_time = next_end
    if payload.split_type is not None:
        item.split_type = payload.split_type.value
    if payload.custom_cost_override is not None:
        item.custom_cost_override = payload.custom_cost_override

    item.position_version += 1
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_itinerary_item(item)


def move_board_item(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: ItineraryItemMoveRequest,
) -> ItineraryItemResponse:
    """Move an itinerary item to a new day or time slot with optimistic concurrency check."""
    update_payload = ItineraryItemUpdateRequest(
        expectedVersion=payload.expected_version,
        dayIndex=payload.day_index,
        startTime=payload.start_time,
        endTime=payload.end_time,
        overrideLock=payload.override_lock,
        clientRequestId=payload.client_request_id,
    )
    return update_board_item(db, trip_id, item_id, current_user, update_payload)


def delete_board_item(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    override_lock: bool = False,
) -> Dict[str, Any]:
    """Delete an itinerary item from the board (Planner, Leader, or Admin)."""
    effective_role = verify_trip_room_access(db, trip_id, current_user, UserRole.PLANNER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage == LifecycleStage.VOTING.value:
        raise ConflictException(
            message="Cannot delete an itinerary item while a contested-slot vote is active.",
            error_code="ITEM_IN_VOTING",
        )

    if item.lifecycle_stage == LifecycleStage.LOCKED.value:
        can_override = override_lock and has_minimum_role(
            effective_role, UserRole.LEADER
        )
        if not can_override:
            raise ConflictException(
                message="Cannot delete a locked itinerary item without Leader override.",
                error_code="ITEM_LOCKED",
            )

    deleted_snapshot = {
        "itemId": item.id,
        "tripId": item.trip_id,
        "dayIndex": item.day_index,
        "deletedByUserId": current_user.id,
    }
    db.delete(item)
    db.commit()
    return deleted_snapshot


def set_board_item_lock(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: ItineraryItemLockRequest,
) -> ItineraryItemResponse:
    """Lock or unlock an itinerary item (Trip Leader or System Admin only)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)
    _ensure_leader_connected_for_lock_actions(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage == LifecycleStage.VOTING.value:
        raise ConflictException(
            message="Resolve the active contested-slot vote before locking or unlocking.",
            error_code="ITEM_IN_VOTING",
        )

    if (
        payload.expected_version is not None
        and item.position_version != payload.expected_version
    ):
        raise ConflictException(
            message=(
                f"Stale item version: expected {payload.expected_version}, "
                f"but current server version is {item.position_version}."
            ),
            error_code="STALE_ITEM_VERSION",
            details={
                "itemId": item.id,
                "expectedVersion": payload.expected_version,
                "currentVersion": item.position_version,
            },
        )

    item.lifecycle_stage = (
        LifecycleStage.LOCKED.value
        if payload.locked
        else LifecycleStage.DRAFTING.value
    )
    item.position_version += 1
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_itinerary_item(item)


# =============================================================================
# Real-Time Group Chat Operations
# =============================================================================
def serialize_chat_message(
    msg: ChatMessage,
    sender_name: Optional[str] = None,
) -> ChatMessageResponse:
    resolved_name = sender_name
    if not resolved_name:
        if msg.user is not None:
            resolved_name = msg.user.display_name
        elif msg.metadata_json and "senderName" in msg.metadata_json:
            resolved_name = str(msg.metadata_json["senderName"])
        else:
            resolved_name = "System"

    return ChatMessageResponse(
        id=msg.id,
        messageId=msg.id,
        tripId=msg.trip_id,
        userId=msg.user_id,
        senderName=resolved_name,
        msgType=MessageType(msg.msg_type),
        body=msg.body,
        metadata=msg.metadata_json or {},
        ts=msg.ts,
        tsSeconds=int(msg.ts // 1000),
        timestamp=msg.created_at,
        createdAt=msg.created_at,
    )


def create_chat_message(
    db: Session,
    trip_id: str,
    current_user: User,
    payload: ChatMessageCreateRequest,
) -> Tuple[ChatMessageResponse, bool]:
    """Validate, deduplicate, and persist a group chat message for a Trip Room.

    Returns (ChatMessageResponse, is_duplicate).
    """
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    membership = db.scalar(
        select(TripMembership).where(
            TripMembership.trip_id == trip_id,
            TripMembership.user_id == current_user.id,
        )
    )
    if membership is not None and membership.is_muted:
        raise PermissionDeniedException(
            message="You are currently muted in this Trip Room and cannot send chat messages.",
            error_code="USER_MUTED",
        )

    if payload.client_message_id:
        recent_msgs = db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.trip_id == trip_id,
                ChatMessage.user_id == current_user.id,
            )
            .order_by(ChatMessage.created_at.desc())
            .limit(25)
        ).all()
        for existing in recent_msgs:
            meta = existing.metadata_json or {}
            if meta.get("clientMessageId") == payload.client_message_id:
                return serialize_chat_message(existing, current_user.display_name), True

    now_ms = int(time_module.time() * 1000)
    metadata: Dict[str, Any] = {
        "senderName": current_user.display_name,
        "reactions": payload.reactions or {},
    }
    if payload.client_message_id:
        metadata["clientMessageId"] = payload.client_message_id

    chat_msg = ChatMessage(
        trip_id=trip_id,
        user_id=current_user.id,
        msg_type=MessageType.CHAT.value,
        body=payload.body,
        metadata_json=metadata,
        ts=now_ms,
    )
    db.add(chat_msg)
    db.commit()
    db.refresh(chat_msg)

    return serialize_chat_message(chat_msg, current_user.display_name), False


def list_chat_messages(
    db: Session,
    trip_id: str,
    current_user: User,
    limit: int = 50,
    offset: int = 0,
) -> ChatHistoryResponse:
    """Return paginated group chat history for a Trip Room."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    total = int(
        db.scalar(
            select(func.count())
            .select_from(ChatMessage)
            .where(ChatMessage.trip_id == trip_id)
        )
        or 0
    )
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.trip_id == trip_id)
        .order_by(ChatMessage.ts.asc(), ChatMessage.created_at.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    return ChatHistoryResponse(
        tripId=trip_id,
        messages=[serialize_chat_message(m) for m in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


# =============================================================================
# Contested-Slot Voting Workflow
# =============================================================================
def _compute_vote_state(
    db: Session,
    item: ItineraryItem,
    winning_venue_id: Optional[str] = None,
) -> VoteStateResponse:
    votes = db.scalars(
        select(ItemVote).where(ItemVote.itinerary_item_id == item.id)
    ).all()

    candidate_ids = ws_manager.get_vote_candidates(
        item.trip_id, item.id, item.venue_id
    )
    tally: Dict[str, int] = {cid: 0 for cid in candidate_ids}
    voter_ids: List[str] = []

    for v in votes:
        choice = v.choice_venue_id or item.venue_id
        tally[choice] = tally.get(choice, 0) + 1
        voter_ids.append(v.user_id)

    resolved_winner = winning_venue_id
    if resolved_winner is None and item.lifecycle_stage == LifecycleStage.LOCKED.value:
        resolved_winner = item.venue_id

    return VoteStateResponse(
        tripId=item.trip_id,
        itemId=item.id,
        lifecycleStage=LifecycleStage(item.lifecycle_stage),
        candidateVenueIds=list(tally.keys()),
        tally=tally,
        totalVotes=len(votes),
        voterUserIds=voter_ids,
        winningVenueId=resolved_winner,
        closesAt=item.vote_closes_at,
        positionVersion=item.position_version,
    )


def get_item_vote_state(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
) -> VoteStateResponse:
    """Retrieve the current vote tally and state for an itinerary item."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )
    return _compute_vote_state(db, item)


def open_item_vote(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: VoteOpenRequest,
) -> VoteStateResponse:
    """Open a timed contested-slot vote on a drafting itinerary item (Leader/Admin only)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)
    _ensure_leader_connected_for_lock_actions(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage != LifecycleStage.DRAFTING.value:
        raise ConflictException(
            message=(
                f"Cannot open a vote on an item in stage '{item.lifecycle_stage}'. "
                "Only 'drafting' items can enter 'voting'."
            ),
            error_code="INVALID_VOTE_STATE_TRANSITION",
        )

    # Resolve and validate candidate venue IDs
    resolved_candidates: List[str] = [item.venue_id]
    for raw_cid in payload.candidate_venue_ids:
        venue = db.scalar(
            select(Venue).where(
                or_(Venue.id == raw_cid, Venue.external_id == raw_cid)
            )
        )
        if venue is None:
            raise NotFoundException(
                message=f"Candidate venue '{raw_cid}' was not found.",
                error_code="VENUE_NOT_FOUND",
            )
        if venue.id not in resolved_candidates:
            resolved_candidates.append(venue.id)

    # Clear any old votes before starting fresh vote cycle
    old_votes = db.scalars(
        select(ItemVote).where(ItemVote.itinerary_item_id == item.id)
    ).all()
    for ov in old_votes:
        db.delete(ov)

    closes_at = (
        _ensure_utc(payload.closes_at)
        if payload.closes_at is not None
        else _utc_now() + timedelta(seconds=payload.duration_seconds)
    )

    item.lifecycle_stage = LifecycleStage.VOTING.value
    item.vote_closes_at = closes_at
    item.position_version += 1
    db.add(item)
    db.commit()
    db.refresh(item)

    ws_manager.set_vote_candidates(trip_id, item.id, resolved_candidates)
    return _compute_vote_state(db, item)


def cast_item_vote(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: VoteCastRequest,
) -> VoteStateResponse:
    """Cast a participant's vote on an open contested slot (prevents duplicate votes)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.PLANNER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage == LifecycleStage.LOCKED.value:
        raise ConflictException(
            message="This contested-slot vote has already been resolved and locked.",
            error_code="VOTE_ALREADY_RESOLVED",
        )

    if item.lifecycle_stage != LifecycleStage.VOTING.value:
        raise ConflictException(
            message="No contested-slot vote is currently open for this itinerary item.",
            error_code="VOTE_NOT_OPEN",
        )

    if item.vote_closes_at is not None and _ensure_utc(item.vote_closes_at) <= _utc_now():
        raise ConflictException(
            message="The voting window for this itinerary item has closed.",
            error_code="VOTE_WINDOW_CLOSED",
        )

    existing_vote = db.scalar(
        select(ItemVote).where(
            ItemVote.itinerary_item_id == item.id,
            ItemVote.user_id == current_user.id,
        )
    )
    if existing_vote is not None:
        raise ConflictException(
            message="You have already cast a vote for this contested itinerary slot.",
            error_code="DUPLICATE_VOTE",
        )

    resolved_choice_id = item.venue_id
    if payload.choice_venue_id:
        venue = db.scalar(
            select(Venue).where(
                or_(
                    Venue.id == payload.choice_venue_id,
                    Venue.external_id == payload.choice_venue_id,
                )
            )
        )
        if venue is None:
            raise NotFoundException(
                message=f"Chosen venue '{payload.choice_venue_id}' was not found.",
                error_code="VENUE_NOT_FOUND",
            )
        candidates = ws_manager.get_vote_candidates(trip_id, item.id, item.venue_id)
        if venue.id not in candidates:
            raise AppException(
                message=f"Venue '{payload.choice_venue_id}' is not a candidate in this vote.",
                error_code="INVALID_VOTE_CANDIDATE",
            )
        resolved_choice_id = venue.id

    vote = ItemVote(
        itinerary_item_id=item.id,
        user_id=current_user.id,
        choice_venue_id=resolved_choice_id,
    )
    db.add(vote)
    db.commit()
    db.refresh(item)

    return _compute_vote_state(db, item)


def resolve_item_vote(
    db: Session,
    trip_id: str,
    item_id: str,
    current_user: User,
    payload: VoteResolveRequest,
) -> VoteStateResponse:
    """Close and resolve an open contested-slot vote, applying the winner and locking the item."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    _ensure_trip_modifiable(trip)
    _ensure_leader_connected_for_lock_actions(trip)

    item = db.scalar(
        select(ItineraryItem).where(
            ItineraryItem.id == item_id,
            ItineraryItem.trip_id == trip_id,
        )
    )
    if item is None:
        raise NotFoundException(
            message=f"Itinerary item '{item_id}' was not found in this Trip Room.",
            error_code="ITEM_NOT_FOUND",
        )

    if item.lifecycle_stage == LifecycleStage.LOCKED.value:
        raise ConflictException(
            message="This vote has already been resolved.",
            error_code="VOTE_ALREADY_RESOLVED",
        )

    if item.lifecycle_stage != LifecycleStage.VOTING.value:
        raise ConflictException(
            message="Cannot resolve a vote because the item is not in 'voting' stage.",
            error_code="VOTE_NOT_OPEN",
        )

    current_state = _compute_vote_state(db, item)
    tally = current_state.tally

    if payload.winning_venue_id:
        venue = db.scalar(
            select(Venue).where(
                or_(
                    Venue.id == payload.winning_venue_id,
                    Venue.external_id == payload.winning_venue_id,
                )
            )
        )
        if venue is None:
            raise NotFoundException(
                message=f"Winning venue '{payload.winning_venue_id}' was not found.",
                error_code="VENUE_NOT_FOUND",
            )
        winning_venue_id = venue.id
    elif tally:
        winning_venue_id = max(tally.items(), key=lambda kv: kv[1])[0]
    else:
        winning_venue_id = item.venue_id

    item.venue_id = winning_venue_id
    item.lifecycle_stage = LifecycleStage.LOCKED.value
    item.vote_closes_at = None
    item.position_version += 1

    db.add(item)
    db.commit()
    db.refresh(item)

    return _compute_vote_state(db, item, winning_venue_id=winning_venue_id)


# =============================================================================
# Reconnection & Full Room State Synchronization
# =============================================================================
def get_room_sync_state(
    db: Session,
    trip_id: str,
    current_user: User,
    last_sequence: Optional[int] = None,
    chat_limit: int = 50,
) -> RoomSyncResponse:
    """Build complete room state (board, recent chat, presence, and missed events) for reconnection."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    board_resp = list_board_items(db, trip_id, current_user)
    chat_resp = list_chat_messages(db, trip_id, current_user, limit=chat_limit, offset=0)
    presence_dict = ws_manager.get_presence_snapshot(
        trip_id, leader_user_id=trip.leader_user_id
    )
    presence_resp = PresenceStateResponse(
        tripId=trip_id,
        participantCount=presence_dict["participantCount"],
        leaderOnline=presence_dict["leaderOnline"],
        activeParticipants=[
            PresenceParticipantSchema(**p) for p in presence_dict["activeParticipants"]
        ],
    )
    missed = (
        ws_manager.get_events_since(trip_id, last_sequence)
        if last_sequence is not None
        else []
    )

    return RoomSyncResponse(
        tripId=trip_id,
        currentSequence=ws_manager.current_sequence(trip_id),
        board=board_resp.items,
        recentChat=chat_resp.messages,
        presence=presence_resp,
        missedEvents=missed,
        syncedAt=_utc_now(),
    )
