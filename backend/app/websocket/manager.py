from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import secrets
import time
from typing import Any, Deque, Dict, List, Optional, Set, Tuple
import uuid

from fastapi import WebSocket

from app.core.exceptions import AuthenticationException
from app.core.security import UserRole


@dataclass
class WsTicketRecord:
    ticket: str
    user_id: str
    trip_id: str
    expires_at: datetime
    consumed: bool = False


@dataclass
class ParticipantMeta:
    user_id: str
    display_name: str
    room_role: UserRole
    is_leader: bool


class ConnectionManager:
    """Room-keyed WebSocket connection, presence, ticket, and event-sequence manager."""

    MAX_EVENT_HISTORY = 500
    TICKET_TTL_SECONDS = 60

    def __init__(self) -> None:
        # trip_id -> user_id -> set of active WebSocket connections
        self._room_connections: Dict[str, Dict[str, Set[WebSocket]]] = {}
        # trip_id -> user_id -> ParticipantMeta
        self._room_participants: Dict[str, Dict[str, ParticipantMeta]] = {}
        # trip_id -> set of user_ids that have previously connected (for joined vs reconnected)
        self._seen_users: Dict[str, Set[str]] = {}
        # trip_id -> monotonic event sequence counter
        self._room_sequences: Dict[str, int] = {}
        # trip_id -> bounded deque of committed event envelopes
        self._event_history: Dict[str, Deque[Dict[str, Any]]] = {}
        # trip_id -> set of processed (user_id, client_request_id) pairs
        self._processed_requests: Dict[str, Set[Tuple[str, str]]] = {}
        # ticket_str -> WsTicketRecord
        self._tickets: Dict[str, WsTicketRecord] = {}
        # (trip_id, item_id) -> list of candidate venue IDs for active votes
        self._vote_candidates: Dict[Tuple[str, str], List[str]] = {}

    def reset_state(self) -> None:
        """Clear in-memory state (used between isolated automated tests)."""
        self._room_connections.clear()
        self._room_participants.clear()
        self._seen_users.clear()
        self._room_sequences.clear()
        self._event_history.clear()
        self._processed_requests.clear()
        self._tickets.clear()
        self._vote_candidates.clear()

    # -------------------------------------------------------------------------
    # Single-Use Short-Lived WebSocket Tickets
    # -------------------------------------------------------------------------
    def issue_ticket(
        self,
        user_id: str,
        trip_id: str,
        ttl_seconds: int = TICKET_TTL_SECONDS,
    ) -> Tuple[str, int]:
        """Issue a cryptographically random, short-lived, single-use WebSocket ticket."""
        self._cleanup_expired_tickets()
        token = f"wst_{secrets.token_urlsafe(24)}"
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        self._tickets[token] = WsTicketRecord(
            ticket=token,
            user_id=user_id,
            trip_id=trip_id,
            expires_at=expires_at,
            consumed=False,
        )
        return token, ttl_seconds

    def consume_ticket(self, ticket: str, expected_trip_id: str) -> str:
        """Validate and consume a single-use WebSocket ticket; return authenticated user_id."""
        record = self._tickets.get(ticket)
        if record is None:
            raise AuthenticationException(
                message="Invalid WebSocket ticket.",
                error_code="INVALID_WS_TICKET",
            )
        if record.consumed:
            raise AuthenticationException(
                message="WebSocket ticket has already been used.",
                error_code="WS_TICKET_ALREADY_USED",
            )
        if datetime.now(timezone.utc) > record.expires_at:
            del self._tickets[ticket]
            raise AuthenticationException(
                message="WebSocket ticket has expired.",
                error_code="WS_TICKET_EXPIRED",
            )
        if record.trip_id != expected_trip_id:
            raise AuthenticationException(
                message="WebSocket ticket does not match the requested Trip Room.",
                error_code="WS_TICKET_TRIP_MISMATCH",
            )
        record.consumed = True
        return record.user_id

    def _cleanup_expired_tickets(self) -> None:
        now = datetime.now(timezone.utc)
        expired = [
            key
            for key, rec in self._tickets.items()
            if rec.consumed or rec.expires_at < now
        ]
        for key in expired:
            self._tickets.pop(key, None)

    # -------------------------------------------------------------------------
    # Multi-Session Presence & Connection Tracking
    # -------------------------------------------------------------------------
    async def connect(
        self,
        trip_id: str,
        websocket: WebSocket,
        user_id: str = "anonymous",
        display_name: str = "Traveler",
        room_role: UserRole = UserRole.PLANNER,
        is_leader: bool = False,
        accept_socket: bool = True,
    ) -> Tuple[str, int, int]:
        """Register a socket for (trip_id, user_id).

        Returns (presence_action, user_connection_count, active_participant_count).
        presence_action is 'joined', 'reconnected', or 'additional_session'.
        """
        if accept_socket:
            await websocket.accept()

        room_conns = self._room_connections.setdefault(trip_id, {})
        room_meta = self._room_participants.setdefault(trip_id, {})
        seen = self._seen_users.setdefault(trip_id, set())

        user_sockets = room_conns.setdefault(user_id, set())
        was_already_online = len(user_sockets) > 0
        was_previously_seen = user_id in seen

        user_sockets.add(websocket)
        seen.add(user_id)
        room_meta[user_id] = ParticipantMeta(
            user_id=user_id,
            display_name=display_name,
            room_role=room_role,
            is_leader=is_leader,
        )

        if was_already_online:
            action = "additional_session"
        elif was_previously_seen:
            action = "reconnected"
        else:
            action = "joined"

        return action, len(user_sockets), self.get_online_user_count(trip_id)

    def disconnect(
        self,
        trip_id: str,
        websocket: WebSocket,
        user_id: Optional[str] = None,
    ) -> Tuple[bool, int, int]:
        """Remove a socket from (trip_id, user_id).

        Returns (user_went_offline, remaining_user_sockets, active_participant_count).
        Does NOT mark the user offline if another active connection for that user remains.
        """
        room_conns = self._room_connections.get(trip_id)
        if not room_conns:
            return False, 0, 0

        resolved_user_id = user_id
        if resolved_user_id is None:
            for uid, sockets in list(room_conns.items()):
                if websocket in sockets:
                    resolved_user_id = uid
                    break

        if resolved_user_id is None or resolved_user_id not in room_conns:
            return False, 0, self.get_online_user_count(trip_id)

        user_sockets = room_conns[resolved_user_id]
        user_sockets.discard(websocket)
        remaining_for_user = len(user_sockets)

        user_went_offline = False
        if remaining_for_user == 0:
            del room_conns[resolved_user_id]
            user_went_offline = True

        if not room_conns:
            self._room_connections.pop(trip_id, None)

        return user_went_offline, remaining_for_user, self.get_online_user_count(trip_id)

    def get_online_user_count(self, trip_id: str) -> int:
        room_conns = self._room_connections.get(trip_id, {})
        return sum(1 for sockets in room_conns.values() if len(sockets) > 0)

    def is_leader_online(self, trip_id: str, leader_user_id: str) -> bool:
        room_conns = self._room_connections.get(trip_id, {})
        return len(room_conns.get(leader_user_id, set())) > 0

    def get_presence_snapshot(
        self, trip_id: str, leader_user_id: str = ""
    ) -> Dict[str, Any]:
        """Build a privacy-safe live presence snapshot for a Trip Room."""
        room_conns = self._room_connections.get(trip_id, {})
        room_meta = self._room_participants.get(trip_id, {})
        active_list: List[Dict[str, Any]] = []

        for uid, sockets in room_conns.items():
            if not sockets:
                continue
            meta = room_meta.get(uid)
            active_list.append(
                {
                    "userId": uid,
                    "displayName": meta.display_name if meta else "Traveler",
                    "roomRole": meta.room_role.value if meta else UserRole.PLANNER.value,
                    "isOnline": True,
                    "connectionCount": len(sockets),
                }
            )

        leader_online = (
            len(room_conns.get(leader_user_id, set())) > 0 if leader_user_id else False
        )
        return {
            "tripId": trip_id,
            "participantCount": len(active_list),
            "leaderOnline": leader_online,
            "activeParticipants": active_list,
        }

    # -------------------------------------------------------------------------
    # Event Sequencing, Deduplication & Broadcasts
    # -------------------------------------------------------------------------
    def current_sequence(self, trip_id: str) -> int:
        return self._room_sequences.get(trip_id, 0)

    def _next_sequence(self, trip_id: str) -> int:
        nxt = self._room_sequences.get(trip_id, 0) + 1
        self._room_sequences[trip_id] = nxt
        return nxt

    def build_envelope(
        self,
        trip_id: str,
        event_name: str,
        payload: Dict[str, Any],
        record_history: bool = True,
    ) -> Dict[str, Any]:
        """Construct a standard WebSocket event envelope and optionally append to room history."""
        now_utc = datetime.now(timezone.utc)
        seq = (
            self._next_sequence(trip_id)
            if record_history
            else self.current_sequence(trip_id)
        )
        envelope: Dict[str, Any] = {
            "event": event_name,
            "eventId": f"evt_{uuid.uuid4().hex[:16]}",
            "sequence": seq,
            "tripId": trip_id,
            "payload": payload,
            "timestamp": now_utc.isoformat(),
            "ts": int(time.time() * 1000),
        }
        if record_history:
            history = self._event_history.setdefault(
                trip_id, deque(maxlen=self.MAX_EVENT_HISTORY)
            )
            history.append(envelope)
        return envelope

    def get_events_since(self, trip_id: str, last_sequence: int) -> List[Dict[str, Any]]:
        """Return all committed room events with sequence > last_sequence."""
        history = self._event_history.get(trip_id)
        if not history:
            return []
        return [evt for evt in history if int(evt.get("sequence", 0)) > last_sequence]

    def check_and_record_request(
        self,
        trip_id: str,
        user_id: str,
        request_id: Optional[str],
    ) -> bool:
        """Return True if (user_id, request_id) was already processed in this room."""
        if not request_id:
            return False
        seen = self._processed_requests.setdefault(trip_id, set())
        key = (user_id, request_id)
        if key in seen:
            return True
        seen.add(key)
        return False

    def unrecord_request(
        self,
        trip_id: str,
        user_id: str,
        request_id: Optional[str],
    ) -> None:
        """Remove a recorded request_id if processing failed before commit so safe retries can proceed."""
        if not request_id:
            return
        seen = self._processed_requests.get(trip_id)
        if seen is not None:
            seen.discard((user_id, request_id))

    def set_vote_candidates(
        self, trip_id: str, item_id: str, candidate_ids: List[str]
    ) -> None:
        self._vote_candidates[(trip_id, item_id)] = list(candidate_ids)

    def get_vote_candidates(
        self, trip_id: str, item_id: str, default_venue_id: str
    ) -> List[str]:
        candidates = self._vote_candidates.get((trip_id, item_id))
        if candidates:
            return list(candidates)
        return [default_venue_id]

    async def send_personal_event(
        self,
        websocket: WebSocket,
        trip_id: str,
        event_name: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Send a non-history personal event (sync snapshot, pong, or conflict/error) to one socket."""
        envelope = self.build_envelope(
            trip_id=trip_id,
            event_name=event_name,
            payload=payload,
            record_history=False,
        )
        await websocket.send_json(envelope)
        return envelope

    async def broadcast_to_room(
        self,
        trip_id: str,
        event_name: str,
        payload: Dict[str, Any],
        record_history: bool = True,
    ) -> Dict[str, Any]:
        """Broadcast a committed event envelope to all connected sockets in a Trip Room."""
        envelope = self.build_envelope(
            trip_id=trip_id,
            event_name=event_name,
            payload=payload,
            record_history=record_history,
        )
        room_conns = self._room_connections.get(trip_id, {})
        stale_pairs: List[Tuple[str, WebSocket]] = []

        for uid, sockets in list(room_conns.items()):
            for ws in list(sockets):
                try:
                    await ws.send_json(envelope)
                except Exception:
                    stale_pairs.append((uid, ws))

        for uid, ws in stale_pairs:
            self.disconnect(trip_id, ws, user_id=uid)

        return envelope


ws_manager = ConnectionManager()
