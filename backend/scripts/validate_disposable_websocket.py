"""
TRAVELMATE AI — Milestone 8.3.5 Real-Time WebSocket Collaboration Validation

Validates multi-client real-time WebSocket collaboration, ticket authentication,
live presence transitions, event propagation, conflict handling, and REST state sync
against the isolated disposable database (backend/.test_runtime/milestone_8_3.sqlite3).

Guarantees 100% isolation from the protected development database (backend/travelmate_dev.db).
"""

import asyncio
from datetime import date, datetime, time, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import uuid
from typing import Dict, Any, List, Optional

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, event, text, select, func
from sqlalchemy.orm import Session
from starlette.websockets import WebSocket, WebSocketDisconnect

import app.models  # noqa: F401 - Register all models
from app.api.v1.concierge import get_active_concierge_synthesizer
from app.core.exceptions import (
    AppException,
    AuthenticationException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, hash_password
from app.models.destination import Destination, Venue
from app.models.enums import LifecycleStage, SplitType, TripStatus
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.services.collaboration_service import (
    create_board_item,
    get_room_sync_state,
    list_board_items,
)
from app.websocket.gateway import (
    trip_war_room_websocket,
    _authenticate_websocket,
    WS_CLOSE_UNAUTHENTICATED,
    WS_CLOSE_FORBIDDEN,
    WS_CLOSE_NOT_FOUND,
)
from app.websocket.manager import ws_manager


class TestWebSocketClient:
    """Simulates an ASGI WebSocket client connecting to the real WebSocket gateway."""

    def __init__(self, query_string: bytes = b"", headers: Optional[List[tuple]] = None):
        self.in_queue: asyncio.Queue = asyncio.Queue()
        self.out_queue: asyncio.Queue = asyncio.Queue()
        # Pre-populate connect message as expected by ASGI specification
        self.in_queue.put_nowait({"type": "websocket.connect"})
        self.closed = False
        self.close_code: Optional[int] = None
        self.close_reason: Optional[str] = None

        scope = {
            "type": "websocket",
            "query_string": query_string,
            "headers": headers or [],
        }

        async def receive() -> Dict[str, Any]:
            msg = await self.in_queue.get()
            if msg.get("type") == "websocket.disconnect":
                raise WebSocketDisconnect(code=msg.get("code", 1000))
            return msg

        async def send(message: Dict[str, Any]) -> None:
            if message.get("type") == "websocket.close":
                self.closed = True
                self.close_code = message.get("code")
                self.close_reason = message.get("reason")
            await self.out_queue.put(message)

        self.ws = WebSocket(scope, receive=receive, send=send)

    async def send_to_server(self, data: Dict[str, Any]) -> None:
        """Client transmits an event frame to the server."""
        await self.in_queue.put({
            "type": "websocket.receive",
            "text": json.dumps(data),
        })

    async def receive_from_server(self, timeout: float = 3.0) -> Dict[str, Any]:
        """Client awaits a message envelope from the server."""
        while True:
            msg = await asyncio.wait_for(self.out_queue.get(), timeout=timeout)
            if msg.get("type") == "websocket.accept":
                continue
            if msg.get("type") == "websocket.send":
                raw_text = msg.get("text")
                if raw_text:
                    return json.loads(raw_text)
                return msg
            if msg.get("type") == "websocket.close":
                raise WebSocketDisconnect(code=msg.get("code", 1000))
            return msg

    async def disconnect_client(self, code: int = 1000) -> None:
        """Simulate client closing connection."""
        await self.in_queue.put({"type": "websocket.disconnect", "code": code})


async def run_milestone_8_3_5_validation() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.5 REAL-TIME WS COLLABORATION")
    print("=================================================================\n")

    # 1. Resolve and verify absolute paths
    protected_db_path = (backend_dir / "travelmate_dev.db").resolve()
    test_runtime_dir = (backend_dir / ".test_runtime").resolve()
    disposable_db_path = (test_runtime_dir / "milestone_8_3.sqlite3").resolve()

    print(f"Protected Development Database: {protected_db_path}")
    print(f"Disposable Test Database:        {disposable_db_path}\n")

    # 2. Hard safety guards
    print("--- 1. Safety Guard Verification ---")
    protected_str = str(protected_db_path).lower()
    disposable_str = str(disposable_db_path).lower()

    if protected_str == disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path equals protected development database path!")

    if "travelmate_dev.db" in disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path contains 'travelmate_dev.db'!")

    if not disposable_str.startswith(str(test_runtime_dir).lower()):
        raise RuntimeError("FATAL SAFETY ERROR: Target path is outside .test_runtime directory!")

    if not disposable_db_path.exists():
        raise RuntimeError(f"FATAL: Disposable database does not exist at {disposable_db_path}!")

    print("✔ Hard safety guards passed: target is strictly inside .test_runtime.\n")

    # 3. Record protected database state BEFORE operations
    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns
    print(f"Protected DB size before:  {size_before:,} bytes")
    print(f"Protected DB mtime before: {mtime_before} ns\n")

    # 4. Connect to disposable database with PRAGMA foreign_keys=ON
    print("--- 2. Preflight Schema & Venue Inspection ---")
    disposable_url = f"sqlite:///{disposable_db_path.as_posix()}"
    engine = create_engine(
        disposable_url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    with Session(bind=engine) as session:
        dest = session.scalar(select(Destination).where(Destination.name == "Lisbon, Portugal"))
        assert dest is not None, "Lisbon destination not found in disposable database!"
        destination_id = dest.id
        venue_count = session.scalar(select(func.count(Venue.id)))
        assert venue_count == 20, f"Expected 20 venues, found {venue_count}"
        user_count = session.scalar(select(func.count(User.id)))
        trip_count = session.scalar(select(func.count(Trip.id)))
        item_count = session.scalar(select(func.count(ItineraryItem.id)))
        assert user_count == 0, f"Expected 0 users, found {user_count}"
        assert trip_count == 0, f"Expected 0 trips, found {trip_count}"
        assert item_count == 0, f"Expected 0 items, found {item_count}"
        print(f"✔ Preflight confirmed: 1 destination, 20 venues, 0 users, 0 trips, 0 items.\n")

    # 5. Provision test identities and trip in disposable DB
    print("--- 3. Provisioning Test Identities & Trip in Disposable DB ---")
    test_user_ids: List[str] = []
    test_trip_id: str = ""

    with Session(bind=engine) as session:
        leader = User(
            id=str(uuid.uuid4()),
            email="ws_leader_835@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Leader Sofia",
            role=UserRole.LEADER.value,
            budget_ceiling=Decimal("2000.00"),
        )
        planner_a = User(
            id=str(uuid.uuid4()),
            email="ws_planner_a_835@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Planner Marco",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("1500.00"),
        )
        planner_b = User(
            id=str(uuid.uuid4()),
            email="ws_planner_b_835@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Planner Ana",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("1500.00"),
        )
        viewer = User(
            id=str(uuid.uuid4()),
            email="ws_viewer_835@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Viewer Elena",
            role=UserRole.VIEWER.value,
            budget_ceiling=Decimal("1000.00"),
        )
        outsider = User(
            id=str(uuid.uuid4()),
            email="ws_outsider_835@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Outsider Dan",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("1000.00"),
        )
        session.add_all([leader, planner_a, planner_b, viewer, outsider])
        session.commit()
        test_user_ids = [leader.id, planner_a.id, planner_b.id, viewer.id, outsider.id]

        trip = Trip(
            id=str(uuid.uuid4()),
            name="Milestone 8.3.5 Lisbon Collaboration Trip",
            destination="Lisbon, Portugal",
            destination_id=destination_id,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 5),
            total_budget=Decimal("3000.00"),
            leader_user_id=leader.id,
            status=TripStatus.DRAFTING.value,
        )
        session.add(trip)
        session.commit()
        test_trip_id = trip.id

        # Add memberships
        session.add_all([
            TripMembership(trip_id=trip.id, user_id=planner_a.id, room_role=UserRole.PLANNER.value),
            TripMembership(trip_id=trip.id, user_id=planner_b.id, room_role=UserRole.PLANNER.value),
            TripMembership(trip_id=trip.id, user_id=viewer.id, room_role=UserRole.VIEWER.value),
        ])
        session.commit()
        print(f"✔ Provisioned 5 test users & 1 trip '{trip.name}' with Leader, Planner A, Planner B, Viewer, Outsider.\n")

    # 6. WebSocket Ticket Authentication & Validation Tests
    print("--- 4. WebSocket Ticket Authentication & Validation ---")
    ws_manager.reset_state()

    with Session(bind=engine) as session:
        # 4.1 Issue ticket for Planner A
        ticket_a, ttl = ws_manager.issue_ticket(test_user_ids[1], test_trip_id)
        assert ticket_a.startswith("wst_")
        assert ttl == 60
        print(f"✔ Issued WS ticket for Planner A: {ticket_a[:12]}... (TTL={ttl}s)")

        # 4.2 Consume ticket once
        user, role, t = _authenticate_websocket(
            TestWebSocketClient(f"ticket={ticket_a}".encode()).ws,
            test_trip_id,
            session,
        )
        assert user.id == test_user_ids[1]
        assert role == UserRole.PLANNER
        assert t.id == test_trip_id
        print("✔ Authenticated socket using single-use WS ticket.")

        # 4.3 Attempt reuse of consumed ticket -> WS_TICKET_ALREADY_USED
        ticket_reused = False
        try:
            _authenticate_websocket(
                TestWebSocketClient(f"ticket={ticket_a}".encode()).ws,
                test_trip_id,
                session,
            )
        except AuthenticationException as ae:
            ticket_reused = True
            assert ae.error_code == "WS_TICKET_ALREADY_USED"
            print(f"✔ Ticket reuse rejected: {ae.error_code} - '{ae.message}'")
        assert ticket_reused

        # 4.4 Non-existent ticket -> INVALID_WS_TICKET
        invalid_ticket_rejected = False
        try:
            _authenticate_websocket(
                TestWebSocketClient(b"ticket=wst_fake_nonexistent").ws,
                test_trip_id,
                session,
            )
        except AuthenticationException as ae:
            invalid_ticket_rejected = True
            assert ae.error_code == "INVALID_WS_TICKET"
            print(f"✔ Non-existent ticket rejected: {ae.error_code} - '{ae.message}'")
        assert invalid_ticket_rejected

        # 4.5 Ticket for wrong trip -> WS_TICKET_TRIP_MISMATCH
        ticket_wrong_trip, _ = ws_manager.issue_ticket(test_user_ids[1], str(uuid.uuid4()))
        wrong_trip_rejected = False
        try:
            _authenticate_websocket(
                TestWebSocketClient(f"ticket={ticket_wrong_trip}".encode()).ws,
                test_trip_id,
                session,
            )
        except AuthenticationException as ae:
            wrong_trip_rejected = True
            assert ae.error_code == "WS_TICKET_TRIP_MISMATCH"
            print(f"✔ Wrong trip ticket rejected: {ae.error_code} - '{ae.message}'")
        assert wrong_trip_rejected

        # 4.6 Non-member ticket authentication -> NOT_TRIP_PARTICIPANT
        ticket_outsider, _ = ws_manager.issue_ticket(test_user_ids[4], test_trip_id)
        outsider_rejected = False
        try:
            _authenticate_websocket(
                TestWebSocketClient(f"ticket={ticket_outsider}".encode()).ws,
                test_trip_id,
                session,
            )
        except PermissionDeniedException as pde:
            outsider_rejected = True
            assert pde.error_code == "NOT_TRIP_PARTICIPANT"
            print(f"✔ Non-member ticket connection rejected: {pde.error_code} - '{pde.message}'")
        assert outsider_rejected
        print()

    # 7. Two-Client Real-Time Connection & Live Presence Test
    print("--- 5. Two-Client Real-Time Connection & Live Presence Test ---")
    ws_manager.reset_state()

    # Dedicated sessions for each socket connection
    session_a = Session(bind=engine)
    session_b = Session(bind=engine)

    try:
        # Issue tickets for Planner A and Planner B
        ticket_client_a, _ = ws_manager.issue_ticket(test_user_ids[1], test_trip_id)
        ticket_client_b, _ = ws_manager.issue_ticket(test_user_ids[2], test_trip_id)

        client_a = TestWebSocketClient(f"ticket={ticket_client_a}".encode())
        client_b = TestWebSocketClient(f"ticket={ticket_client_b}".encode())

        # Start Client A connection task
        task_a = asyncio.create_task(
            trip_war_room_websocket(client_a.ws, test_trip_id, session_a)
        )
        # Client A receives initial sync and presence
        sync_a = await client_a.receive_from_server()
        assert sync_a["event"] == "trip.sync.state"
        assert sync_a["tripId"] == test_trip_id
        print(f"✔ Client A connected -> received '{sync_a['event']}' (sequence={sync_a['sequence']})")

        join_a = await client_a.receive_from_server()
        assert join_a["event"] == "trip.presence.update"
        assert join_a["payload"]["action"] == "joined"
        assert join_a["payload"]["userId"] == test_user_ids[1]
        assert join_a["payload"]["participantCount"] == 1
        print(f"✔ Client A received '{join_a['event']}' (action='joined', count=1)")

        # Start Client B connection task
        task_b = asyncio.create_task(
            trip_war_room_websocket(client_b.ws, test_trip_id, session_b)
        )
        # Client B receives initial sync and presence
        sync_b = await client_b.receive_from_server()
        assert sync_b["event"] == "trip.sync.state"
        join_b = await client_b.receive_from_server()
        assert join_b["event"] == "trip.presence.update"
        assert join_b["payload"]["action"] == "joined"
        assert join_b["payload"]["userId"] == test_user_ids[2]
        assert join_b["payload"]["participantCount"] == 2
        print(f"✔ Client B connected -> received '{sync_b['event']}' & '{join_b['event']}' (count=2)")

        # Client A receives presence broadcast about Client B joining
        a_sees_b = await client_a.receive_from_server()
        assert a_sees_b["event"] == "trip.presence.update"
        assert a_sees_b["payload"]["userId"] == test_user_ids[2]
        assert a_sees_b["payload"]["action"] == "joined"
        assert a_sees_b["payload"]["participantCount"] == 2
        print(f"✔ Client A received live presence update: Client B joined (active count=2).")

        # 5.1 Disconnection of Client B
        await client_b.disconnect_client()
        await asyncio.sleep(0.05)  # Yield to gateway finally block

        # Client A receives presence broadcast that Client B disconnected
        a_sees_b_left = await client_a.receive_from_server()
        assert a_sees_b_left["event"] == "trip.presence.update"
        assert a_sees_b_left["payload"]["userId"] == test_user_ids[2]
        assert a_sees_b_left["payload"]["action"] == "disconnected"
        assert a_sees_b_left["payload"]["isOnline"] is False
        assert a_sees_b_left["payload"]["participantCount"] == 1
        print(f"✔ Client B disconnected -> Client A received presence update (isOnline=False, count=1).")

        # 5.2 Reconnection of Client B
        session_b2 = Session(bind=engine)
        ticket_b2, _ = ws_manager.issue_ticket(test_user_ids[2], test_trip_id)
        client_b2 = TestWebSocketClient(f"ticket={ticket_b2}".encode())
        task_b2 = asyncio.create_task(
            trip_war_room_websocket(client_b2.ws, test_trip_id, session_b2)
        )

        _ = await client_b2.receive_from_server()  # sync
        reconn_b = await client_b2.receive_from_server()  # presence
        assert reconn_b["event"] == "trip.presence.update"
        assert reconn_b["payload"]["action"] == "reconnected"
        assert reconn_b["payload"]["participantCount"] == 2

        a_sees_b_reconn = await client_a.receive_from_server()
        assert a_sees_b_reconn["event"] == "trip.presence.update"
        assert a_sees_b_reconn["payload"]["userId"] == test_user_ids[2]
        assert a_sees_b_reconn["payload"]["action"] == "reconnected"
        assert a_sees_b_reconn["payload"]["participantCount"] == 2
        print(f"✔ Client B reconnected -> both clients received presence update (action='reconnected', count=2, zero stale duplicates).\n")

        # 8. Collaborative Event Propagation
        print("--- 6. Collaborative Real-Time Event Propagation ---")
        # Step 1: Client A creates itinerary item via WS frame
        await client_a.send_to_server({
            "event": "trip.board.item.create",
            "eventId": "req_ws_create_1",
            "payload": {
                "venueId": "v_3391",
                "dayIndex": 0,
                "startTime": "11:30",
                "endTime": "13:30",
                "customCostOverride": 22.0,
            },
        })

        # Client A receives broadcast
        a_created = await client_a.receive_from_server()
        assert a_created["event"] == "trip.board.item.created"
        created_item_id = a_created["payload"]["id"]
        assert a_created["payload"]["venueId"] == "v_3391"
        assert a_created["payload"]["positionVersion"] == 1

        # Client B receives broadcast in real-time
        b_created = await client_b2.receive_from_server()
        assert b_created["event"] == "trip.board.item.created"
        assert b_created["payload"]["id"] == created_item_id
        assert b_created["payload"]["positionVersion"] == 1
        print(f"✔ CREATE: Client A sent 'trip.board.item.create' -> Client B received 'trip.board.item.created' (item={created_item_id}, version=1)")

        # Verify DB persistence
        with Session(bind=engine) as s:
            it = s.get(ItineraryItem, created_item_id)
            assert it is not None
            assert it.day_index == 0
            assert it.position_version == 1
        print("✔ CREATE DB CHECK: Item verified persisted in SQLite itinerary_items table.")

        # Step 2: Client A updates item
        await client_a.send_to_server({
            "event": "trip.board.item.update",
            "eventId": "req_ws_update_1",
            "payload": {
                "itemId": created_item_id,
                "expectedVersion": 1,
                "startTime": "12:00",
                "endTime": "14:00",
                "customCostOverride": 25.0,
            },
        })

        _ = await client_a.receive_from_server()  # A receives broadcast
        b_updated = await client_b2.receive_from_server()
        assert b_updated["event"] == "trip.board.item.updated"
        assert b_updated["payload"]["id"] == created_item_id
        assert b_updated["payload"]["positionVersion"] == 2
        assert b_updated["payload"]["startTime"] == "12:00"
        print(f"✔ UPDATE: Client A sent 'trip.board.item.update' -> Client B received 'trip.board.item.updated' (version=2)")

        with Session(bind=engine) as s:
            it = s.get(ItineraryItem, created_item_id)
            assert it.position_version == 2
            assert it.start_time == time(12, 0)
        print("✔ UPDATE DB CHECK: Database row confirmed at position_version=2, startTime=12:00.")

        # Step 3: Client A moves item
        await client_a.send_to_server({
            "event": "trip.board.item.move",
            "eventId": "req_ws_move_1",
            "payload": {
                "itemId": created_item_id,
                "expectedVersion": 2,
                "dayIndex": 1,
                "startTime": "18:00",
                "endTime": "20:00",
            },
        })

        _ = await client_a.receive_from_server()  # A receives broadcast
        b_moved = await client_b2.receive_from_server()
        assert b_moved["event"] == "trip.board.item.moved"
        assert b_moved["payload"]["id"] == created_item_id
        assert b_moved["payload"]["positionVersion"] == 3
        assert b_moved["payload"]["dayIndex"] == 1
        print(f"✔ MOVE: Client A sent 'trip.board.item.move' -> Client B received 'trip.board.item.moved' (dayIndex=1, version=3)")

        with Session(bind=engine) as s:
            it = s.get(ItineraryItem, created_item_id)
            assert it.day_index == 1
            assert it.position_version == 3
        print("✔ MOVE DB CHECK: Database row confirmed at day_index=1, position_version=3.")

        # Step 4: Client A deletes item
        await client_a.send_to_server({
            "event": "trip.board.item.delete",
            "eventId": "req_ws_del_1",
            "payload": {
                "itemId": created_item_id,
            },
        })

        _ = await client_a.receive_from_server()  # A receives broadcast
        b_deleted = await client_b2.receive_from_server()
        assert b_deleted["event"] == "trip.board.item.deleted"
        assert b_deleted["payload"]["itemId"] == created_item_id
        print(f"✔ DELETE: Client A sent 'trip.board.item.delete' -> Client B received 'trip.board.item.deleted'")

        with Session(bind=engine) as s:
            assert s.get(ItineraryItem, created_item_id) is None
        print("✔ DELETE DB CHECK: Database row confirmed deleted from SQLite itinerary_items table.\n")

        # 9. Conflict & Reconnection State Sync Tests
        print("--- 7. Conflict & Reconnection State Sync Tests ---")
        # 7.1 Stale Version Conflict
        # Create a new item
        await client_a.send_to_server({
            "event": "trip.board.item.create",
            "payload": {
                "venueId": "v_3392",
                "dayIndex": 0,
                "startTime": "10:00",
                "endTime": "11:30",
            },
        })
        a_new = await client_a.receive_from_server()
        _ = await client_b2.receive_from_server()
        conflict_item_id = a_new["payload"]["id"]

        # Client A updates item to version 2
        await client_a.send_to_server({
            "event": "trip.board.item.update",
            "payload": {
                "itemId": conflict_item_id,
                "expectedVersion": 1,
                "startTime": "10:15",
                "endTime": "11:30",
            },
        })
        _ = await client_a.receive_from_server()
        _ = await client_b2.receive_from_server()

        # Client B now sends update with STALE expectedVersion=1
        await client_b2.send_to_server({
            "event": "trip.board.item.update",
            "payload": {
                "itemId": conflict_item_id,
                "expectedVersion": 1,
                "startTime": "10:30",
                "endTime": "11:30",
            },
        })

        # Client B receives personal trip.board.conflict event
        b_conflict = await client_b2.receive_from_server()
        assert b_conflict["event"] == "trip.board.conflict"
        assert b_conflict["payload"]["conflictType"] == "versionConflict"
        assert b_conflict["payload"]["code"] == "STALE_ITEM_VERSION"
        print(f"✔ STALE VERSION CONFLICT: Client B received personal '{b_conflict['event']}' (code={b_conflict['payload']['code']}).")

        # Verify DB was NOT overwritten
        with Session(bind=engine) as s:
            it = s.get(ItineraryItem, conflict_item_id)
            assert it.position_version == 2
            assert it.start_time == time(10, 15)
        print("✔ CONFLICT DB CHECK: Persisted record remained uncorrupted at version 2 (startTime=10:15).")

        # 7.2 REST Synchronization after Reconnect (Missed Events Recovery)
        # Disconnect Client B2
        await client_b2.disconnect_client()
        _ = await client_a.receive_from_server()  # Client A sees B disconnected

        # While B is offline, Client A creates item 3
        last_seq_seen_by_b = ws_manager.current_sequence(test_trip_id)
        await client_a.send_to_server({
            "event": "trip.board.item.create",
            "payload": {
                "venueId": "v_3393",
                "dayIndex": 2,
                "startTime": "13:00",
                "endTime": "14:30",
            },
        })
        _ = await client_a.receive_from_server()  # A receives created

        # Client B syncs via REST get_room_sync_state with lastSequence
        with Session(bind=engine) as s:
            b_user = s.get(User, test_user_ids[2])
            sync_recovery = get_room_sync_state(s, test_trip_id, b_user, last_sequence=last_seq_seen_by_b)
            assert sync_recovery.trip_id == test_trip_id
            assert len(sync_recovery.missed_events) >= 1
            # Check missed event contains the creation
            creation_events = [
                e for e in sync_recovery.missed_events
                if e.get("event") == "trip.board.item.created"
            ]
            assert len(creation_events) == 1
            print(f"✔ REST STATE SYNC: Offline client retrieved {len(sync_recovery.missed_events)} missed events after sequence {last_seq_seen_by_b}.")

        # 7.3 Viewer WebSocket Write Restrictions
        session_v = Session(bind=engine)
        ticket_v, _ = ws_manager.issue_ticket(test_user_ids[3], test_trip_id)
        client_v = TestWebSocketClient(f"ticket={ticket_v}".encode())
        task_v = asyncio.create_task(
            trip_war_room_websocket(client_v.ws, test_trip_id, session_v)
        )
        _ = await client_v.receive_from_server()  # sync
        _ = await client_v.receive_from_server()  # presence
        _ = await client_a.receive_from_server()  # A sees viewer

        # Viewer attempts create over WebSocket -> rejected with trip.error
        await client_v.send_to_server({
            "event": "trip.board.item.create",
            "payload": {
                "venueId": "v_3394",
                "dayIndex": 0,
                "startTime": "09:00",
                "endTime": "10:00",
            },
        })
        v_err = await client_v.receive_from_server()
        assert v_err["event"] == "trip.error"
        assert v_err["payload"]["code"] == "INSUFFICIENT_ROOM_PERMISSIONS"
        print(f"✔ VIEWER RESTRICTION: Viewer write over WebSocket rejected with '{v_err['event']}' ({v_err['payload']['code']}).")

        # 7.4 Ping / Pong Latency Check
        await client_a.send_to_server({
            "event": "trip.sync.ping",
            "payload": {"clientSentAt": 1234567890},
        })
        pong = await client_a.receive_from_server()
        assert pong["event"] == "trip.sync.pong"
        assert pong["payload"]["clientSentAt"] == 1234567890
        print(f"✔ PING/PONG: Latency probe round-trip verified ('{pong['event']}').\n")

    finally:
        # Close all client connections
        await client_a.disconnect_client()
        if 'client_v' in locals():
            await client_v.disconnect_client()
        await asyncio.sleep(0.05)
        ws_manager.reset_state()
        session_a.close()
        session_b.close()
        if 'session_b2' in locals():
            session_b2.close()
        if 'session_v' in locals():
            session_v.close()

    # 10. Cleanup Test Records in Disposable Database
    print("--- 8. Cleanup of Test-Only Records ---")
    with Session(bind=engine) as session:
        t = session.get(Trip, test_trip_id)
        if t is not None:
            session.delete(t)
            session.commit()
            print(f"✔ Deleted test trip '{test_trip_id}' (cascaded to all test itinerary items and memberships).")

        for uid in test_user_ids:
            u = session.get(User, uid)
            if u is not None:
                session.delete(u)
        session.commit()
        print(f"✔ Deleted 5 test users from disposable DB.")

        post_dest = session.scalar(select(func.count(Destination.id)))
        post_venues = session.scalar(select(func.count(Venue.id)))
        post_users = session.scalar(select(func.count(User.id)))
        post_trips = session.scalar(select(func.count(Trip.id)))
        post_items = session.scalar(select(func.count(ItineraryItem.id)))

        assert post_dest == 1
        assert post_venues == 20
        assert post_users == 0
        assert post_trips == 0
        assert post_items == 0
        print(f"✔ Post-cleanup disposable DB verified: 1 destination, 20 venues, 0 users, 0 trips, 0 items.\n")

    # 11. Protected Development Database Integrity Check
    print("--- 9. Protected Development Database Integrity Check ---")
    stat_after = protected_db_path.stat()
    size_after = stat_after.st_size
    mtime_after = stat_after.st_mtime_ns

    print(f"Protected DB size after:   {size_after:,} bytes")
    print(f"Protected DB mtime after:  {mtime_after} ns")

    if size_before != size_after:
        raise RuntimeError(
            f"CRITICAL BREACH: Protected DB size changed from {size_before} to {size_after} bytes!"
        )

    if mtime_before != mtime_after:
        raise RuntimeError(
            f"CRITICAL BREACH: Protected DB mtime changed from {mtime_before} to {mtime_after}!"
        )

    print("✔ Protected development database size and timestamp are EXACTLY unchanged (0 bytes modified).\n")

    print("=================================================================")
    print("MILESTONE 8.3.5 COMPLETED SUCCESSFULLY")
    print("=================================================================")

    return {
        "status": "PASS",
        "disposable_db_path": str(disposable_db_path),
        "protected_db_path": str(protected_db_path),
        "venues_preserved": 20,
        "two_clients_connected": 2,
        "presence_transitions": "PASS",
        "event_propagation_create": "PASS",
        "event_propagation_update": "PASS",
        "event_propagation_move": "PASS",
        "event_propagation_delete": "PASS",
        "stale_version_conflict": "PASS",
        "rest_state_sync_recovery": "PASS",
        "viewer_restrictions": "PASS",
        "non_member_rejection": "PASS",
        "cleanup_complete": "PASS",
        "protected_db_unmodified": True,
    }


if __name__ == "__main__":
    asyncio.run(run_milestone_8_3_5_validation())
