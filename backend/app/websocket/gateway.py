import asyncio
import logging
import time
from typing import Any, Dict, Optional, Set, Tuple

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai_engine.concierge.llm_provider import BaseConciergeSynthesizer
from app.ai_engine.concierge.service import (
    ask_trip_concierge,
    build_ai_suggestion_ws_payload,
)
from app.ai_engine.conflict_detection import (
    broadcast_conflict_deltas,
    evaluate_and_sync_trip_conflicts,
)
from app.api.deps import verify_trip_room_access
from app.api.v1.concierge import get_active_concierge_synthesizer
from app.core.exceptions import (
    AppException,
    AuthenticationException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, decode_jwt_token
from app.database.session import get_db
from app.models.enums import TripStatus
from app.models.trip import Trip
from app.models.user import User
from app.schemas.collaboration import (
    ChatMessageCreateRequest,
    ItineraryItemCreateRequest,
    ItineraryItemLockRequest,
    ItineraryItemMoveRequest,
    ItineraryItemUpdateRequest,
    VoteCastRequest,
    VoteOpenRequest,
    VoteResolveRequest,
)
from app.schemas.concierge import AIConciergeAskRequest
from app.services.collaboration_service import (
    cast_item_vote,
    create_board_item,
    create_chat_message,
    delete_board_item,
    get_room_sync_state,
    move_board_item,
    open_item_vote,
    resolve_item_vote,
    set_board_item_lock,
    update_board_item,
)
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)
ws_router = APIRouter(tags=["WebSocket Sync Gateway"])

# Standard custom WebSocket close codes
WS_CLOSE_UNAUTHENTICATED = 4001
WS_CLOSE_FORBIDDEN = 4003
WS_CLOSE_NOT_FOUND = 4004


def _authenticate_websocket(
    websocket: WebSocket,
    trip_id: str,
    db: Session,
) -> Tuple[User, UserRole, Trip]:
    """Authenticate a WebSocket handshake via single-use ticket, Bearer header, or token query."""
    ticket = websocket.query_params.get("ticket")
    raw_token = websocket.query_params.get("token")

    auth_header = websocket.headers.get("authorization") or websocket.headers.get(
        "Authorization"
    )
    if not raw_token and auth_header:
        parts = auth_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            raw_token = parts[1].strip()

    user_id: Optional[str] = None
    if ticket:
        user_id = ws_manager.consume_ticket(ticket, expected_trip_id=trip_id)
    elif raw_token:
        payload = decode_jwt_token(raw_token, expected_type="access")
        user_id = str(payload.get("sub", ""))
    else:
        raise AuthenticationException(
            message="WebSocket authentication required (provide ticket or Bearer token).",
            error_code="MISSING_TOKEN",
        )

    if not user_id:
        raise AuthenticationException(
            message="Invalid authentication subject.",
            error_code="INVALID_TOKEN",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationException(
            message="Authenticated user was not found or is inactive.",
            error_code="USER_NOT_FOUND",
        )

    effective_role = verify_trip_room_access(db, trip_id, user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip room '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    return user, effective_role, trip


async def _execute_ws_ai_ask(
    *,
    websocket: WebSocket,
    trip_id: str,
    user: User,
    db: Session,
    request_payload: AIConciergeAskRequest,
    synthesizer: BaseConciergeSynthesizer,
    dedup_request_id: Optional[str],
) -> None:
    """Run grounded AI Concierge synthesis asynchronously without blocking other room events.

    Guarantees:
    - Uses authenticated socket identity (`user`) and `trip_id` exclusively.
    - Commits `ChatMessage(msg_type="ai_answer")` BEFORE broadcasting `trip.ai.suggestion`.
    - Never broadcasts partial/fabricated suggestions on failure.
    - Emits safe `trip.error` without leaking stack traces or disconnecting the socket.
    """
    try:
        ai_response = await ask_trip_concierge(
            db=db,
            trip_id=trip_id,
            current_user=user,
            request=request_payload,
            synthesizer=synthesizer,
            persist_message=True,
        )
        # Broadcast ONLY after successful database persistence inside ask_trip_concierge()
        if ai_response.message_id is None:
            raise AppException(
                message="AI Concierge answer was not persisted.",
                error_code="AI_PERSISTENCE_FAILED",
                status_code=500,
            )
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.ai.suggestion",
            payload=build_ai_suggestion_ws_payload(
                ai_response,
                asked_by_user_id=user.id,
                asked_by_display_name=user.display_name,
                question=request_payload.question,
            ),
        )
    except asyncio.CancelledError:
        ws_manager.unrecord_request(trip_id, user.id, dedup_request_id)
        raise
    except AppException as exc:
        db.rollback()
        ws_manager.unrecord_request(trip_id, user.id, dedup_request_id)
        try:
            await ws_manager.send_personal_event(
                websocket,
                trip_id,
                "trip.error",
                {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )
        except (WebSocketDisconnect, RuntimeError):
            pass
    except Exception:
        db.rollback()
        ws_manager.unrecord_request(trip_id, user.id, dedup_request_id)
        logger.exception(
            "Unexpected error executing WebSocket trip.ai.ask for trip_id=%s", trip_id
        )
        try:
            await ws_manager.send_personal_event(
                websocket,
                trip_id,
                "trip.error",
                {
                    "code": "AI_CONCIERGE_ERROR",
                    "message": "Unable to complete AI Concierge request.",
                },
            )
        except (WebSocketDisconnect, RuntimeError):
            pass


async def _handle_incoming_ws_event(
    websocket: WebSocket,
    trip_id: str,
    user: User,
    db: Session,
    message: Dict[str, Any],
    synthesizer: Optional[BaseConciergeSynthesizer] = None,
    pending_tasks: Optional[Set[asyncio.Task[Any]]] = None,
) -> None:
    """Validate, execute, commit, and broadcast an incoming WebSocket event frame."""
    if not isinstance(message, dict):
        await ws_manager.send_personal_event(
            websocket,
            trip_id,
            "trip.error",
            {"code": "INVALID_EVENT_FORMAT", "message": "Event frame must be a JSON object."},
        )
        return

    event_name = str(message.get("event", "")).strip()
    payload = message.get("payload")
    client_event_id = message.get("eventId") or (
        payload.get("clientRequestId") if isinstance(payload, dict) else None
    )

    if not event_name:
        await ws_manager.send_personal_event(
            websocket,
            trip_id,
            "trip.error",
            {"code": "MISSING_EVENT_NAME", "message": "Field 'event' is required."},
        )
        return

    if not isinstance(payload, dict):
        await ws_manager.send_personal_event(
            websocket,
            trip_id,
            "trip.error",
            {"code": "INVALID_PAYLOAD", "message": "Field 'payload' must be a JSON object."},
        )
        return

    # 1. Ping / Pong Latency Measurement (PRD Section 7.3.4)
    if event_name == "trip.sync.ping":
        await ws_manager.send_personal_event(
            websocket,
            trip_id,
            "trip.sync.pong",
            {
                "clientSentAt": payload.get("clientSentAt"),
                "serverReceivedAt": int(time.time() * 1000),
            },
        )
        return

    # 2. Reconnection / Missed-Events Sync Request
    if event_name == "trip.sync.request":
        last_seq = int(payload.get("lastSequence", 0) or 0)
        sync_resp = get_room_sync_state(db, trip_id, user, last_sequence=last_seq)
        await ws_manager.send_personal_event(
            websocket,
            trip_id,
            "trip.sync.state",
            sync_resp.model_dump(by_alias=True, mode="json"),
        )
        return

    # 3. Presence Activity Heartbeat
    if event_name in ("trip.presence.active", "trip.presence.ping"):
        trip = db.get(Trip, trip_id)
        leader_id = trip.leader_user_id if trip else ""
        snap = ws_manager.get_presence_snapshot(trip_id, leader_user_id=leader_id)
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.presence.update",
            payload={
                "participantId": user.id,
                "userId": user.id,
                "displayName": user.display_name,
                "action": "active",
                **snap,
            },
        )
        return

    # 4. Collaborative Board Item Creation
    if event_name in ("trip.board.item.create", "trip.board.create"):
        req = ItineraryItemCreateRequest.model_validate(
            {**payload, "clientRequestId": client_event_id}
        )
        item_resp, is_dup = create_board_item(db, trip_id, user, req)
        if not is_dup:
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
        return

    # 5. Collaborative Board Item Edit / Update
    if event_name in ("trip.board.item.update", "trip.board.update"):
        item_id = str(payload.get("itemId") or payload.get("id") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required in payload.",
                error_code="MISSING_ITEM_ID",
            )
        req_upd = ItineraryItemUpdateRequest.model_validate(payload)
        item_resp = update_board_item(db, trip_id, item_id, user, req_upd)
        out_event = (
            "trip.board.update"
            if event_name == "trip.board.update"
            else "trip.board.item.updated"
        )
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name=out_event,
            payload={
                "action": "updated",
                **item_resp.model_dump(by_alias=True, mode="json"),
            },
        )
        conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
        await broadcast_conflict_deltas(conflict_sync)
        return

    # 6. Collaborative Board Item Move
    if event_name in ("trip.board.item.move", "trip.board.move"):
        item_id = str(payload.get("itemId") or payload.get("id") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required in payload.",
                error_code="MISSING_ITEM_ID",
            )
        req_move = ItineraryItemMoveRequest.model_validate(payload)
        item_resp = move_board_item(db, trip_id, item_id, user, req_move)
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
        return

    # 7. Collaborative Board Item Delete
    if event_name in ("trip.board.item.delete", "trip.board.delete"):
        item_id = str(payload.get("itemId") or payload.get("id") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required in payload.",
                error_code="MISSING_ITEM_ID",
            )
        override_lock = bool(payload.get("overrideLock", False))
        deleted_info = delete_board_item(
            db, trip_id, item_id, user, override_lock=override_lock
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
        return

    # 8. Collaborative Board Item Lock / Unlock
    if event_name in ("trip.board.item.lock", "trip.board.item.unlock"):
        item_id = str(payload.get("itemId") or payload.get("id") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required in payload.",
                error_code="MISSING_ITEM_ID",
            )
        locked = (
            payload.get("locked", True)
            if event_name == "trip.board.item.lock"
            else False
        )
        req_lock = ItineraryItemLockRequest(
            locked=bool(locked),
            expectedVersion=payload.get("expectedVersion"),
        )
        item_resp = set_board_item_lock(db, trip_id, item_id, user, req_lock)
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.board.item.updated",
            payload={
                "action": "locked" if req_lock.locked else "unlocked",
                **item_resp.model_dump(by_alias=True, mode="json"),
            },
        )
        conflict_sync = evaluate_and_sync_trip_conflicts(db, trip_id)
        await broadcast_conflict_deltas(conflict_sync)
        return

    # 9. Real-Time Group Chat Message
    if event_name in ("trip.chat.message", "trip.chat.send"):
        req_chat = ChatMessageCreateRequest.model_validate(
            {
                **payload,
                "clientMessageId": payload.get("clientMessageId") or client_event_id,
            }
        )
        chat_resp, is_dup = create_chat_message(db, trip_id, user, req_chat)
        if not is_dup:
            await ws_manager.broadcast_to_room(
                trip_id=trip_id,
                event_name="trip.chat.message",
                payload=chat_resp.model_dump(by_alias=True, mode="json"),
            )
        return

    # 10. Contested-Slot Voting Events
    if event_name == "trip.vote.open":
        item_id = str(payload.get("itemId") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required to open a vote.",
                error_code="MISSING_ITEM_ID",
            )
        req_open = VoteOpenRequest.model_validate(payload)
        vote_state = open_item_vote(db, trip_id, item_id, user, req_open)
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.vote.open",
            payload=vote_state.model_dump(by_alias=True, mode="json"),
        )
        return

    if event_name == "trip.vote.cast":
        item_id = str(payload.get("itemId") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required to cast a vote.",
                error_code="MISSING_ITEM_ID",
            )
        req_cast = VoteCastRequest.model_validate(payload)
        vote_state = cast_item_vote(db, trip_id, item_id, user, req_cast)
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.vote.cast",
            payload={
                "userId": user.id,
                "choiceVenueId": req_cast.choice_venue_id
                or vote_state.candidate_venue_ids[0],
                **vote_state.model_dump(by_alias=True, mode="json"),
            },
        )
        return

    if event_name in ("trip.vote.resolve", "trip.vote.close"):
        item_id = str(payload.get("itemId") or "")
        if not item_id:
            raise AppException(
                message="Field 'itemId' is required to resolve a vote.",
                error_code="MISSING_ITEM_ID",
            )
        req_resolve = VoteResolveRequest.model_validate(payload)
        vote_state = resolve_item_vote(db, trip_id, item_id, user, req_resolve)
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.vote.resolved",
            payload=vote_state.model_dump(by_alias=True, mode="json"),
        )
        return

    # 11. Grounded AI Concierge Real-Time Ask -> Broadcast Suggestion (PRD Section 7.3.4)
    if event_name == "trip.ai.ask":
        req_ai = AIConciergeAskRequest.model_validate(payload)

        # Reject payload attempts to spoof authenticated user or trip identity immediately
        if req_ai.user_id is not None and req_ai.user_id.strip() != user.id:
            raise PermissionDeniedException(
                message="Event payload 'userId' does not match the authenticated socket user.",
                error_code="USER_IDENTITY_MISMATCH",
            )
        if req_ai.trip_id is not None and req_ai.trip_id.strip() != trip_id:
            raise PermissionDeniedException(
                message="Event payload 'tripId' does not match the connected trip room.",
                error_code="TRIP_IDENTITY_MISMATCH",
            )

        dedup_id = str(client_event_id).strip() if client_event_id else None
        if dedup_id and ws_manager.check_and_record_request(trip_id, user.id, dedup_id):
            return

        active_synth = synthesizer or get_active_concierge_synthesizer()
        task = asyncio.create_task(
            _execute_ws_ai_ask(
                websocket=websocket,
                trip_id=trip_id,
                user=user,
                db=db,
                request_payload=req_ai,
                synthesizer=active_synth,
                dedup_request_id=dedup_id,
            )
        )
        if pending_tasks is not None:
            pending_tasks.add(task)
            task.add_done_callback(pending_tasks.discard)
        return

    # Unknown event type
    await ws_manager.send_personal_event(
        websocket,
        trip_id,
        "trip.error",
        {
            "code": "UNKNOWN_EVENT_TYPE",
            "message": f"Unsupported WebSocket event '{event_name}'.",
            "event": event_name,
        },
    )


@ws_router.websocket("/ws/trips/{trip_id}")
async def trip_war_room_websocket(
    websocket: WebSocket,
    trip_id: str,
    db: Session = Depends(get_db),
    synthesizer: BaseConciergeSynthesizer = Depends(get_active_concierge_synthesizer),
) -> None:
    """Real-time collaborative Trip War Room WebSocket endpoint."""
    try:
        user, effective_role, trip = _authenticate_websocket(websocket, trip_id, db)
    except AuthenticationException as exc:
        await websocket.close(code=WS_CLOSE_UNAUTHENTICATED, reason=exc.error_code)
        return
    except PermissionDeniedException as exc:
        await websocket.close(code=WS_CLOSE_FORBIDDEN, reason=exc.error_code)
        return
    except NotFoundException as exc:
        await websocket.close(code=WS_CLOSE_NOT_FOUND, reason=exc.error_code)
        return

    is_leader = trip.leader_user_id == user.id
    if is_leader and trip.status == TripStatus.LEADER_DISCONNECTED.value:
        trip.status = TripStatus.LIVE.value
        db.add(trip)
        db.commit()

    presence_action, user_conn_count, _ = await ws_manager.connect(
        trip_id=trip_id,
        websocket=websocket,
        user_id=user.id,
        display_name=user.display_name,
        room_role=effective_role,
        is_leader=is_leader,
        accept_socket=True,
    )

    # 1. Send initial room synchronization state to the newly connected socket
    last_seq_param = websocket.query_params.get("lastSequence")
    last_seq: Optional[int] = None
    if last_seq_param is not None:
        try:
            last_seq = max(0, int(last_seq_param))
        except ValueError:
            last_seq = None

    sync_state = get_room_sync_state(db, trip_id, user, last_sequence=last_seq)
    await ws_manager.send_personal_event(
        websocket,
        trip_id,
        "trip.sync.state",
        sync_state.model_dump(by_alias=True, mode="json"),
    )

    # 2. Broadcast presence change to the room (only when user transitions online or reconnects)
    snap = ws_manager.get_presence_snapshot(trip_id, leader_user_id=trip.leader_user_id)
    if presence_action in ("joined", "reconnected"):
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.presence.update",
            payload={
                "participantId": user.id,
                "userId": user.id,
                "displayName": user.display_name,
                "roomRole": effective_role.value,
                "action": presence_action,
                "isOnline": True,
                "connectionCount": user_conn_count,
                **snap,
            },
        )

    # 3. Main event loop
    pending_tasks: Set[asyncio.Task[Any]] = set()
    try:
        while True:
            try:
                raw_message = await websocket.receive_json()
            except ValueError:
                await ws_manager.send_personal_event(
                    websocket,
                    trip_id,
                    "trip.error",
                    {
                        "code": "INVALID_JSON",
                        "message": "WebSocket frame must be valid JSON.",
                    },
                )
                continue

            try:
                await _handle_incoming_ws_event(
                    websocket=websocket,
                    trip_id=trip_id,
                    user=user,
                    db=db,
                    message=raw_message,
                    synthesizer=synthesizer,
                    pending_tasks=pending_tasks,
                )
            except ValidationError as exc:
                db.rollback()
                await ws_manager.send_personal_event(
                    websocket,
                    trip_id,
                    "trip.error",
                    {
                        "code": "VALIDATION_ERROR",
                        "message": "Invalid event payload.",
                        "details": [
                            {
                                "loc": list(e.get("loc", ())),
                                "msg": str(e.get("msg", "")),
                            }
                            for e in exc.errors()
                        ],
                    },
                )
            except ConflictException as exc:
                db.rollback()
                if exc.error_code in ("STALE_ITEM_VERSION", "ITEM_LOCKED", "ITEM_IN_VOTING"):
                    await ws_manager.send_personal_event(
                        websocket,
                        trip_id,
                        "trip.board.conflict",
                        {
                            "conflictType": "versionConflict"
                            if exc.error_code == "STALE_ITEM_VERSION"
                            else exc.error_code,
                            "code": exc.error_code,
                            "message": exc.message,
                            "details": exc.details,
                        },
                    )
                else:
                    await ws_manager.send_personal_event(
                        websocket,
                        trip_id,
                        "trip.error",
                        {
                            "code": exc.error_code,
                            "message": exc.message,
                            "details": exc.details,
                        },
                    )
            except AppException as exc:
                db.rollback()
                await ws_manager.send_personal_event(
                    websocket,
                    trip_id,
                    "trip.error",
                    {
                        "code": exc.error_code,
                        "message": exc.message,
                        "details": exc.details,
                    },
                )
            except Exception:
                db.rollback()
                logger.exception(
                    "Unexpected error processing WebSocket event for trip_id=%s", trip_id
                )
                await ws_manager.send_personal_event(
                    websocket,
                    trip_id,
                    "trip.error",
                    {
                        "code": "INTERNAL_SERVER_ERROR",
                        "message": "An unexpected error occurred while processing the event.",
                    },
                )
    except WebSocketDisconnect:
        pass
    finally:
        if pending_tasks:
            for task in list(pending_tasks):
                task.cancel()
            await asyncio.gather(*list(pending_tasks), return_exceptions=True)
            pending_tasks.clear()
        went_offline, remaining_conns, _ = ws_manager.disconnect(
            trip_id, websocket, user_id=user.id
        )
        if went_offline:
            current_trip = db.get(Trip, trip_id)
            leader_id = current_trip.leader_user_id if current_trip else trip.leader_user_id
            if (
                current_trip is not None
                and user.id == leader_id
                and current_trip.status != TripStatus.FINALIZED.value
            ):
                current_trip.status = TripStatus.LEADER_DISCONNECTED.value
                db.add(current_trip)
                db.commit()

            snap_after = ws_manager.get_presence_snapshot(trip_id, leader_user_id=leader_id)
            await ws_manager.broadcast_to_room(
                trip_id=trip_id,
                event_name="trip.presence.update",
                payload={
                    "participantId": user.id,
                    "userId": user.id,
                    "displayName": user.display_name,
                    "roomRole": effective_role.value,
                    "action": "disconnected",
                    "leaderDisconnected": (user.id == leader_id),
                    "isOnline": False,
                    "connectionCount": remaining_conns,
                    **snap_after,
                },
            )
