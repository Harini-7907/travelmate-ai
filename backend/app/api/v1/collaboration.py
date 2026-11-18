from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.ai_engine.conflict_detection import (
    TripConflictsResponse,
    broadcast_conflict_deltas,
    evaluate_and_sync_trip_conflicts,
    get_trip_conflicts_report,
)
from app.api.deps import get_current_user, require_roles, verify_trip_room_access
from app.core.security import UserRole
from app.database.session import get_db
from app.models.trip import Trip
from app.models.user import User
from app.services.budget_service import (
    CustomBudgetSplitInput,
    TripBudgetSummaryResponse,
    calculate_trip_budget_summary,
    record_budget_allocation,
)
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
    WsTicketResponse,
)
from app.services.collaboration_service import (
    cast_item_vote,
    create_board_item,
    create_chat_message,
    create_venue,
    delete_board_item,
    get_item_vote_state,
    get_room_sync_state,
    list_board_items,
    list_chat_messages,
    list_destination_venues,
    move_board_item,
    open_item_vote,
    resolve_item_vote,
    set_board_item_lock,
    update_board_item,
)
from app.websocket.manager import ws_manager

router = APIRouter(tags=["Real-Time Collaboration, Board, Chat & Voting"])


# =============================================================================
# WebSocket Ticket, Presence & Reconnection State Sync
# =============================================================================
@router.post(
    "/trips/{trip_id}/ws-ticket",
    response_model=WsTicketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Issue a short-lived, single-use WebSocket authentication ticket",
)
def issue_ws_ticket_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WsTicketResponse:
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    ticket, ttl = ws_manager.issue_ticket(user_id=current_user.id, trip_id=trip_id)
    return WsTicketResponse(
        ticket=ticket,
        tripId=trip_id,
        expiresIn=ttl,
        wsUrl=f"/api/v1/ws/trips/{trip_id}?ticket={ticket}",
    )


@router.get(
    "/trips/{trip_id}/presence",
    response_model=PresenceStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Get live participant presence roster for a Trip Room",
)
def get_trip_presence_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PresenceStateResponse:
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    snap = ws_manager.get_presence_snapshot(trip_id, leader_user_id=trip.leader_user_id)
    return PresenceStateResponse(
        tripId=trip_id,
        participantCount=snap["participantCount"],
        leaderOnline=snap["leaderOnline"],
        activeParticipants=[
            PresenceParticipantSchema(**p) for p in snap["activeParticipants"]
        ],
    )


@router.get(
    "/trips/{trip_id}/sync",
    response_model=RoomSyncResponse,
    status_code=status.HTTP_200_OK,
    summary="Synchronize current board state, recent chat, presence, and missed events since sequence",
)
def sync_trip_room_endpoint(
    trip_id: str,
    last_sequence: Optional[int] = Query(default=None, alias="lastSequence", ge=0),
    chat_limit: int = Query(default=50, alias="chatLimit", ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoomSyncResponse:
    return get_room_sync_state(
        db=db,
        trip_id=trip_id,
        current_user=current_user,
        last_sequence=last_sequence,
        chat_limit=chat_limit,
    )


# =============================================================================
# Venue Catalog Endpoints
# =============================================================================
@router.post(
    "/venues",
    response_model=VenueResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a destination venue record (Admin only)",
)
def create_venue_endpoint(
    payload: VenueCreateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> VenueResponse:
    return create_venue(db, payload, admin_user)


@router.get(
    "/destinations/{destination}/venues",
    response_model=DestinationVenuesResponse,
    status_code=status.HTTP_200_OK,
    summary="List venues for a destination with optional spatial proximity filter (PRD 7.3.2)",
)
def list_destination_venues_endpoint(
    destination: str,
    near: Optional[str] = Query(default=None, description="Anchor lat,lng coordinates"),
    radius_km: float = Query(default=2.0, alias="radiusKm", gt=0.0, le=100.0),
    db: Session = Depends(get_db),
) -> DestinationVenuesResponse:
    return list_destination_venues(
        db=db, destination=destination, near=near, radius_km=radius_km
    )


# =============================================================================
# Collaborative Itinerary Board Endpoints
# =============================================================================
@router.get(
    "/trips/{trip_id}/items",
    response_model=BoardListResponse,
    status_code=status.HTTP_200_OK,
    summary="View the current itinerary board for a Trip Room",
)
def list_board_items_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BoardListResponse:
    return list_board_items(db, trip_id, current_user)


@router.post(
    "/trips/{trip_id}/items",
    response_model=ItineraryItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an itinerary item to the board and broadcast to connected participants",
)
async def create_board_item_endpoint(
    trip_id: str,
    payload: ItineraryItemCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ItineraryItemResponse:
    item_resp, is_duplicate = create_board_item(db, trip_id, current_user, payload)
    if not is_duplicate:
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.board.item.created",
            payload={
                "action": "created",
                **item_resp.model_dump(by_alias=True, mode="json"),
            },
        )
        conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
        await broadcast_conflict_deltas(conflict_sync)
    return item_resp


@router.patch(
    "/trips/{trip_id}/items/{item_id}",
    response_model=ItineraryItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Edit an itinerary item with optimistic concurrency version verification",
)
async def update_board_item_endpoint(
    trip_id: str,
    item_id: str,
    payload: ItineraryItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ItineraryItemResponse:
    item_resp = update_board_item(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.board.item.updated",
        payload={
            "action": "updated",
            **item_resp.model_dump(by_alias=True, mode="json"),
        },
    )
    conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
    await broadcast_conflict_deltas(conflict_sync)
    return item_resp


@router.patch(
    "/trips/{trip_id}/items/{item_id}/move",
    response_model=ItineraryItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Move an itinerary item between days or time slots with version check",
)
async def move_board_item_endpoint(
    trip_id: str,
    item_id: str,
    payload: ItineraryItemMoveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ItineraryItemResponse:
    item_resp = move_board_item(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.board.item.moved",
        payload={
            "action": "moved",
            **item_resp.model_dump(by_alias=True, mode="json"),
        },
    )
    conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
    await broadcast_conflict_deltas(conflict_sync)
    return item_resp


@router.delete(
    "/trips/{trip_id}/items/{item_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete an itinerary item from the board",
)
async def delete_board_item_endpoint(
    trip_id: str,
    item_id: str,
    override_lock: bool = Query(default=False, alias="overrideLock"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    deleted_info = delete_board_item(
        db, trip_id, item_id, current_user, override_lock=override_lock
    )
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.board.item.deleted",
        payload={
            "action": "deleted",
            **deleted_info,
        },
    )
    conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
    await broadcast_conflict_deltas(conflict_sync)
    return {"status": "deleted", "itemId": item_id, "tripId": trip_id}


@router.post(
    "/trips/{trip_id}/items/{item_id}/lock",
    response_model=ItineraryItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Lock or unlock an itinerary item (Trip Leader or Admin only)",
)
async def lock_board_item_endpoint(
    trip_id: str,
    item_id: str,
    payload: ItineraryItemLockRequest = ItineraryItemLockRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ItineraryItemResponse:
    item_resp = set_board_item_lock(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.board.item.updated",
        payload={
            "action": "locked" if payload.locked else "unlocked",
            **item_resp.model_dump(by_alias=True, mode="json"),
        },
    )
    conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
    await broadcast_conflict_deltas(conflict_sync)
    return item_resp


# =============================================================================
# Deterministic Budget Reconciliation & Proactive Conflict Endpoints
# =============================================================================
@router.get(
    "/trips/{trip_id}/budget",
    response_model=TripBudgetSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get 100%-accurate Decimal budget splits, running totals, and personal/group headroom",
)
def get_trip_budget_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripBudgetSummaryResponse:
    return calculate_trip_budget_summary(db, trip_id, current_user=current_user)


@router.post(
    "/trips/{trip_id}/budget/records",
    response_model=TripBudgetSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record an explicit even, weighted, or custom budget allocation (Planner+)",
)
async def create_budget_record_endpoint(
    trip_id: str,
    payload: CustomBudgetSplitInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripBudgetSummaryResponse:
    record_budget_allocation(db, trip_id, current_user, payload)
    conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
    await broadcast_conflict_deltas(conflict_sync)
    return calculate_trip_budget_summary(db, trip_id, current_user=current_user)


@router.get(
    "/trips/{trip_id}/conflicts",
    response_model=TripConflictsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get active schedule overlaps, budget breaches, and resolved conflict history",
)
def get_trip_conflicts_endpoint(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripConflictsResponse:
    return get_trip_conflicts_report(db, trip_id, current_user)


# =============================================================================
# Real-Time Group Chat Endpoints
# =============================================================================
@router.get(
    "/trips/{trip_id}/chat",
    response_model=ChatHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve paginated group chat history for a Trip Room",
)
def list_chat_messages_endpoint(
    trip_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatHistoryResponse:
    return list_chat_messages(db, trip_id, current_user, limit=limit, offset=offset)


@router.post(
    "/trips/{trip_id}/chat",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send and persist a group chat message, broadcasting to room participants",
)
async def create_chat_message_endpoint(
    trip_id: str,
    payload: ChatMessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMessageResponse:
    msg_resp, is_duplicate = create_chat_message(db, trip_id, current_user, payload)
    if not is_duplicate:
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.chat.message",
            payload=msg_resp.model_dump(by_alias=True, mode="json"),
        )
    return msg_resp


# =============================================================================
# Contested-Slot Voting Endpoints
# =============================================================================
@router.get(
    "/trips/{trip_id}/items/{item_id}/vote",
    response_model=VoteStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current or resolved vote state for an itinerary item",
)
def get_vote_state_endpoint(
    trip_id: str,
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoteStateResponse:
    return get_item_vote_state(db, trip_id, item_id, current_user)


@router.post(
    "/trips/{trip_id}/items/{item_id}/vote/open",
    response_model=VoteStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Open a contested-slot vote on an itinerary item (Trip Leader or Admin only)",
)
async def open_vote_endpoint(
    trip_id: str,
    item_id: str,
    payload: VoteOpenRequest = VoteOpenRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoteStateResponse:
    vote_state = open_item_vote(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.vote.open",
        payload=vote_state.model_dump(by_alias=True, mode="json"),
    )
    return vote_state


@router.post(
    "/trips/{trip_id}/items/{item_id}/vote/cast",
    response_model=VoteStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Cast a participant vote on a contested itinerary slot",
)
async def cast_vote_endpoint(
    trip_id: str,
    item_id: str,
    payload: VoteCastRequest = VoteCastRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoteStateResponse:
    vote_state = cast_item_vote(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.vote.cast",
        payload={
            "userId": current_user.id,
            "choiceVenueId": payload.choice_venue_id or vote_state.candidate_venue_ids[0],
            **vote_state.model_dump(by_alias=True, mode="json"),
        },
    )
    return vote_state


@router.post(
    "/trips/{trip_id}/items/{item_id}/vote/resolve",
    response_model=VoteStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Close and resolve a contested-slot vote (Trip Leader or Admin only)",
)
async def resolve_vote_endpoint(
    trip_id: str,
    item_id: str,
    payload: VoteResolveRequest = VoteResolveRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoteStateResponse:
    vote_state = resolve_item_vote(db, trip_id, item_id, current_user, payload)
    await ws_manager.broadcast_to_room(
        trip_id=trip_id,
        event_name="trip.vote.resolved",
        payload=vote_state.model_dump(by_alias=True, mode="json"),
    )
    return vote_state
