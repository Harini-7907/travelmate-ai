from datetime import timedelta
from typing import Any, Dict, Tuple

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.security import UserRole, create_access_token


def _register_and_auth(
    client: TestClient,
    email: str,
    display_name: str,
    role: str = "planner",
) -> Tuple[str, str, Dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "displayName": display_name,
            "budgetCeiling": 600.0,
            "dietaryTags": ["vegetarian"],
        },
    )
    assert res.status_code == 201
    body = res.json()
    user_id = body["user"]["id"]
    if role != "planner":
        from tests.conftest import TestingSessionLocal
        with TestingSessionLocal() as db:
            from app.models.user import User
            db_u = db.get(User, user_id)
            if db_u is not None:
                db_u.role = role
                db.commit()
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPassword!2026"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["accessToken"]
    else:
        token = body["accessToken"]
    return user_id, token, {"Authorization": f"Bearer {token}"}


def _setup_trip_with_members(
    client: TestClient,
) -> Dict[str, Any]:
    admin_id, admin_token, admin_headers = _register_and_auth(
        client, "warroom_admin@travelmate.ai", "System Admin", "admin"
    )
    leader_id, leader_token, leader_headers = _register_and_auth(
        client, "warroom_leader@travelmate.ai", "Leader Sofia", "leader"
    )
    planner_id, planner_token, planner_headers = _register_and_auth(
        client, "warroom_planner@travelmate.ai", "Planner Marco", "planner"
    )
    viewer_id, viewer_token, viewer_headers = _register_and_auth(
        client, "warroom_viewer@travelmate.ai", "Viewer Elena", "viewer"
    )
    outsider_id, outsider_token, outsider_headers = _register_and_auth(
        client, "warroom_outsider@travelmate.ai", "Outsider Dan", "planner"
    )

    trip_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Lisbon Live War Room",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-10",
            "endDate": "2026-11-14",
            "totalBudget": 2000.0,
            "maxParticipants": 10,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["tripId"]

    # Planner joins with default planner code
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=planner_headers,
            json={"inviteCode": trip["inviteCode"]},
        ).status_code
        == 200
    )

    # Create viewer invitation and have Viewer join
    viewer_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "viewer"},
    ).json()
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=viewer_headers,
            json={"inviteCode": viewer_inv["code"]},
        ).status_code
        == 200
    )

    return {
        "trip_id": trip_id,
        "admin": (admin_id, admin_token, admin_headers),
        "leader": (leader_id, leader_token, leader_headers),
        "planner": (planner_id, planner_token, planner_headers),
        "viewer": (viewer_id, viewer_token, viewer_headers),
        "outsider": (outsider_id, outsider_token, outsider_headers),
    }


def test_venue_creation_restricted_to_admin_and_listing_unchanged(
    client: TestClient,
) -> None:
    """Verify only Admin can create venues, non-admins are rejected (403), and venue listing works."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    _, _, admin_headers = ctx["admin"]
    _, _, leader_headers = ctx["leader"]
    _, _, planner_headers = ctx["planner"]
    _, _, viewer_headers = ctx["viewer"]
    _, _, outsider_headers = ctx["outsider"]

    venue_payload = {
        "venueId": "v_admin_only_01",
        "destination": "Lisbon, Portugal",
        "name": "Time Out Market Lisboa",
        "category": "dinner",
        "pricePerPerson": 24.0,
        "hoursOpen": "10:00",
        "hoursClose": "23:00",
        "lat": 38.7071,
        "lng": -9.1459,
        "dietaryTags": ["vegetarian", "gluten-free"],
    }

    # 1. Unauthenticated request is rejected with 401
    unauth_res = client.post("/api/v1/venues", json=venue_payload)
    assert unauth_res.status_code == 401
    assert unauth_res.json()["error"]["code"] == "MISSING_TOKEN"

    # 2. Viewer, Planner, Trip Leader, and non-member Planner are all rejected with 403
    for role_headers in (viewer_headers, planner_headers, leader_headers, outsider_headers):
        forbidden_res = client.post(
            "/api/v1/venues", headers=role_headers, json=venue_payload
        )
        assert forbidden_res.status_code == 403
        assert forbidden_res.json()["error"]["code"] == "INSUFFICIENT_PERMISSIONS"

    # 3. Ordinary trip members cannot implicitly create venues when pinning board items
    nonexistent_venue_item = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=planner_headers,
        json={
            "venueId": "v_does_not_exist",
            "dayIndex": 1,
            "startTime": "12:00",
            "endTime": "13:30",
        },
    )
    assert nonexistent_venue_item.status_code == 404
    assert nonexistent_venue_item.json()["error"]["code"] == "VENUE_NOT_FOUND"

    # 4. Admin user successfully creates the venue record (201 Created)
    admin_res = client.post(
        "/api/v1/venues", headers=admin_headers, json=venue_payload
    )
    assert admin_res.status_code == 201
    created_venue = admin_res.json()
    assert created_venue["venueId"] == "v_admin_only_01"
    assert created_venue["name"] == "Time Out Market Lisboa"

    # 5. Venue listing (GET /api/v1/destinations/{destination}/venues) remains accessible
    list_public = client.get("/api/v1/destinations/Lisbon, Portugal/venues")
    assert list_public.status_code == 200
    assert len(list_public.json()["venues"]) == 1
    assert list_public.json()["venues"][0]["venueId"] == "v_admin_only_01"

    list_member = client.get(
        "/api/v1/destinations/Lisbon, Portugal/venues?near=38.7071,-9.1459&radiusKm=2",
        headers=viewer_headers,
    )
    assert list_member.status_code == 200
    assert len(list_member.json()["venues"]) == 1


def test_websocket_authentication_tickets_and_non_member_rejection(
    client: TestClient,
) -> None:
    """Verify WS ticket single-use auth, expired/missing token rejection, and non-member rejection."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    _, _, outsider_headers = ctx["outsider"]
    _, outsider_token, _ = ctx["outsider"]

    # 1. Missing token/ticket -> rejected with 4001
    with pytest.raises(WebSocketDisconnect) as exc_missing:
        with client.websocket_connect(f"/api/v1/ws/trips/{trip_id}"):
            pass
    assert exc_missing.value.code == 4001

    # 2. Expired JWT token -> rejected with 4001
    expired_jwt = create_access_token(
        subject=leader_id,
        email="warroom_leader@travelmate.ai",
        role=UserRole.LEADER,
        expires_delta=timedelta(minutes=-10),
    )
    with pytest.raises(WebSocketDisconnect) as exc_expired:
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={expired_jwt}"
        ):
            pass
    assert exc_expired.value.code == 4001

    # 3. Non-member attempting to request WS ticket or connect via WS -> rejected with 403 / 4003
    assert (
        client.post(
            f"/api/v1/trips/{trip_id}/ws-ticket", headers=outsider_headers
        ).status_code
        == 403
    )
    with pytest.raises(WebSocketDisconnect) as exc_forbidden:
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={outsider_token}"
        ):
            pass
    assert exc_forbidden.value.code == 4003

    # 4. Single-use ticket issued to Leader succeeds once and is rejected on reuse
    ticket_res = client.post(
        f"/api/v1/trips/{trip_id}/ws-ticket", headers=leader_headers
    )
    assert ticket_res.status_code == 201
    ticket = ticket_res.json()["ticket"]

    with client.websocket_connect(
        f"/api/v1/ws/trips/{trip_id}?ticket={ticket}"
    ) as ws:
        initial_sync = ws.receive_json()
        assert initial_sync["event"] == "trip.sync.state"
        assert initial_sync["tripId"] == trip_id

    # Reusing the consumed single-use ticket fails with 4001
    with pytest.raises(WebSocketDisconnect) as exc_reused:
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?ticket={ticket}"
        ):
            pass
    assert exc_reused.value.code == 4001


def test_realtime_presence_multi_session_and_leader_disconnect(
    client: TestClient,
) -> None:
    """Verify live presence updates, multi-tab session tracking, and Leader disconnect state."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    leader_id, leader_token, leader_headers = ctx["leader"]
    planner_id, planner_token, _ = ctx["planner"]

    with client.websocket_connect(
        f"/api/v1/ws/trips/{trip_id}?token={planner_token}"
    ) as ws_planner:
        sync1 = ws_planner.receive_json()
        assert sync1["event"] == "trip.sync.state"
        join1 = ws_planner.receive_json()
        assert join1["event"] == "trip.presence.update"
        assert join1["payload"]["userId"] == planner_id
        assert join1["payload"]["action"] == "joined"
        assert join1["payload"]["participantCount"] == 1
        # Verify private data (email, password_hash) is not exposed in presence
        for p in join1["payload"]["activeParticipants"]:
            assert "email" not in p
            assert "password_hash" not in p

        # Leader connects in Tab 1
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader_tab1:
            _ = ws_leader_tab1.receive_json()  # trip.sync.state
            _ = ws_leader_tab1.receive_json()  # trip.presence.update (leader joined)

            planner_sees_leader = ws_planner.receive_json()
            assert planner_sees_leader["event"] == "trip.presence.update"
            assert planner_sees_leader["payload"]["userId"] == leader_id
            assert planner_sees_leader["payload"]["action"] == "joined"
            assert planner_sees_leader["payload"]["participantCount"] == 2
            assert planner_sees_leader["payload"]["leaderOnline"] is True

            # Leader opens Tab 2 simultaneously
            with client.websocket_connect(
                f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
            ) as ws_leader_tab2:
                _ = ws_leader_tab2.receive_json()  # trip.sync.state

                # Check REST presence while Leader has 2 tabs open
                pres_two_tabs = client.get(
                    f"/api/v1/trips/{trip_id}/presence", headers=leader_headers
                ).json()
                assert pres_two_tabs["participantCount"] == 2
                assert pres_two_tabs["leaderOnline"] is True

            # Tab 2 closed, but Tab 1 is still open -> Leader must still be online!
            pres_one_tab = client.get(
                f"/api/v1/trips/{trip_id}/presence", headers=leader_headers
            ).json()
            assert pres_one_tab["participantCount"] == 2
            assert pres_one_tab["leaderOnline"] is True

        # Tab 1 closed -> Leader now has 0 active sessions and transitions offline
        disconnect_evt = ws_planner.receive_json()
        assert disconnect_evt["event"] == "trip.presence.update"
        assert disconnect_evt["payload"]["userId"] == leader_id
        assert disconnect_evt["payload"]["action"] == "disconnected"
        assert disconnect_evt["payload"]["leaderDisconnected"] is True
        assert disconnect_evt["payload"]["leaderOnline"] is False
        assert disconnect_evt["payload"]["participantCount"] == 1

        # Verify DB trip status transitioned to 'leader_disconnected'
        trip_state = client.get(
            f"/api/v1/trips/{trip_id}", headers=leader_headers
        ).json()
        assert trip_state["status"] == "leader_disconnected"

        # Leader reconnects -> emits 'reconnected' and restores trip status to 'live'
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader_reconn:
            _ = ws_leader_reconn.receive_json()  # sync
            _ = ws_leader_reconn.receive_json()  # presence
            reconn_evt = ws_planner.receive_json()
            assert reconn_evt["event"] == "trip.presence.update"
            assert reconn_evt["payload"]["userId"] == leader_id
            assert reconn_evt["payload"]["action"] == "reconnected"
            assert reconn_evt["payload"]["leaderOnline"] is True

            trip_restored = client.get(
                f"/api/v1/trips/{trip_id}", headers=leader_headers
            ).json()
            assert trip_restored["status"] == "live"


def test_collaborative_board_crud_broadcasts_and_concurrent_conflict_detection(
    client: TestClient,
) -> None:
    """Verify board create/edit/move/lock/delete, broadcasts, RBAC, and version conflicts."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    _, _, admin_headers = ctx["admin"]
    _, leader_token, leader_headers = ctx["leader"]
    _, planner_token, planner_headers = ctx["planner"]
    _, viewer_token, viewer_headers = ctx["viewer"]

    # Create a venue in the catalog first (Admin only)
    venue_res = client.post(
        "/api/v1/venues",
        headers=admin_headers,
        json={
            "venueId": "v_lisbon_tour",
            "destination": "Lisbon, Portugal",
            "name": "Alfama Walking Tour",
            "category": "tour",
            "pricePerPerson": 20.0,
            "hoursOpen": "09:00",
            "hoursClose": "19:00",
            "lat": 38.7139,
            "lng": -9.1334,
            "dietaryTags": ["vegetarian"],
        },
    )
    assert venue_res.status_code == 201
    venue_id = venue_res.json()["id"]

    # Viewer cannot create board items via REST (403)
    assert (
        client.post(
            f"/api/v1/trips/{trip_id}/items",
            headers=viewer_headers,
            json={
                "venueId": venue_id,
                "dayIndex": 1,
                "startTime": "10:00",
                "endTime": "12:00",
            },
        ).status_code
        == 403
    )

    with (
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader,
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={planner_token}"
        ) as ws_planner,
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={viewer_token}"
        ) as ws_viewer,
    ):
        # Drain initial sync & presence messages
        _ = ws_leader.receive_json()  # leader sync
        _ = ws_leader.receive_json()  # leader joined

        _ = ws_planner.receive_json()  # planner sync
        _ = ws_planner.receive_json()  # planner joined
        _ = ws_leader.receive_json()  # leader sees planner joined

        _ = ws_viewer.receive_json()  # viewer sync
        _ = ws_viewer.receive_json()  # viewer joined
        _ = ws_leader.receive_json()  # leader sees viewer joined
        _ = ws_planner.receive_json()  # planner sees viewer joined

        # 1. Viewer attempting to create an item over WebSocket is rejected with trip.error
        ws_viewer.send_json(
            {
                "event": "trip.board.item.create",
                "payload": {
                    "venueId": venue_id,
                    "dayIndex": 1,
                    "startTime": "10:00",
                    "endTime": "12:00",
                },
            }
        )
        viewer_err = ws_viewer.receive_json()
        assert viewer_err["event"] == "trip.error"
        assert viewer_err["payload"]["code"] == "INSUFFICIENT_ROOM_PERMISSIONS"

        # 2. Planner creates an item over WebSocket -> broadcast to all 3 clients
        ws_planner.send_json(
            {
                "event": "trip.board.item.create",
                "eventId": "req_create_1",
                "payload": {
                    "venueId": venue_id,
                    "dayIndex": 1,
                    "startTime": "10:00",
                    "endTime": "12:00",
                },
            }
        )
        created_leader = ws_leader.receive_json()
        created_planner = ws_planner.receive_json()
        created_viewer = ws_viewer.receive_json()

        assert created_leader["event"] == "trip.board.item.created"
        assert created_planner["event"] == "trip.board.item.created"
        assert created_viewer["event"] == "trip.board.item.created"

        item_id = created_leader["payload"]["itemId"]
        assert created_leader["payload"]["positionVersion"] == 1
        assert created_leader["payload"]["dayIndex"] == 1

        # 3. Concurrent Edit Test:
        # Both Planner and Leader saw positionVersion=1.
        # Planner moves item with expectedVersion=1 -> succeeds (version becomes 2).
        ws_planner.send_json(
            {
                "event": "trip.board.item.move",
                "payload": {
                    "itemId": item_id,
                    "expectedVersion": 1,
                    "dayIndex": 2,
                    "startTime": "14:00",
                    "endTime": "16:00",
                },
            }
        )
        moved_leader = ws_leader.receive_json()
        moved_planner = ws_planner.receive_json()
        moved_viewer = ws_viewer.receive_json()

        assert moved_leader["event"] == "trip.board.item.moved"
        assert moved_leader["payload"]["positionVersion"] == 2
        assert moved_leader["payload"]["dayIndex"] == 2
        assert moved_planner["payload"]["positionVersion"] == 2
        assert moved_viewer["payload"]["positionVersion"] == 2

        # Leader tries to move the same item using stale expectedVersion=1 -> receives trip.board.conflict!
        ws_leader.send_json(
            {
                "event": "trip.board.item.move",
                "payload": {
                    "itemId": item_id,
                    "expectedVersion": 1,
                    "dayIndex": 3,
                    "startTime": "16:00",
                    "endTime": "18:00",
                },
            }
        )
        conflict_evt = ws_leader.receive_json()
        assert conflict_evt["event"] == "trip.board.conflict"
        assert conflict_evt["payload"]["conflictType"] == "versionConflict"
        assert conflict_evt["payload"]["details"]["expectedVersion"] == 1
        assert conflict_evt["payload"]["details"]["currentVersion"] == 2
        assert (
            conflict_evt["payload"]["details"]["currentItem"]["dayIndex"] == 2
        )

        # Also verify stale version over REST returns 409 STALE_ITEM_VERSION
        stale_rest = client.patch(
            f"/api/v1/trips/{trip_id}/items/{item_id}/move",
            headers=planner_headers,
            json={
                "expectedVersion": 1,
                "dayIndex": 3,
                "startTime": "15:00",
                "endTime": "17:00",
            },
        )
        assert stale_rest.status_code == 409
        assert stale_rest.json()["error"]["code"] == "STALE_ITEM_VERSION"

        # 4. Lock & Unlock permissions: Planner cannot lock item (403); Leader locks item (version -> 3)
        assert (
            client.post(
                f"/api/v1/trips/{trip_id}/items/{item_id}/lock",
                headers=planner_headers,
                json={"locked": True},
            ).status_code
            == 403
        )
        lock_res = client.post(
            f"/api/v1/trips/{trip_id}/items/{item_id}/lock",
            headers=leader_headers,
            json={"locked": True, "expectedVersion": 2},
        )
        assert lock_res.status_code == 200
        assert lock_res.json()["lifecycleStage"] == "locked"
        assert lock_res.json()["positionVersion"] == 3

        _ = ws_leader.receive_json()  # trip.board.item.updated (locked)
        _ = ws_planner.receive_json()
        _ = ws_viewer.receive_json()

        # Planner cannot move or delete locked item (409 ITEM_LOCKED)
        assert (
            client.patch(
                f"/api/v1/trips/{trip_id}/items/{item_id}/move",
                headers=planner_headers,
                json={
                    "expectedVersion": 3,
                    "dayIndex": 1,
                    "startTime": "09:00",
                    "endTime": "11:00",
                },
            ).status_code
            == 409
        )
        assert (
            client.delete(
                f"/api/v1/trips/{trip_id}/items/{item_id}",
                headers=planner_headers,
            ).status_code
            == 409
        )

        # Leader unlocks item (version -> 4) and Planner deletes it
        unlock_res = client.post(
            f"/api/v1/trips/{trip_id}/items/{item_id}/lock",
            headers=leader_headers,
            json={"locked": False, "expectedVersion": 3},
        )
        assert unlock_res.status_code == 200
        assert unlock_res.json()["lifecycleStage"] == "drafting"
        _ = ws_leader.receive_json()
        _ = ws_planner.receive_json()
        _ = ws_viewer.receive_json()

        ws_planner.send_json(
            {
                "event": "trip.board.item.delete",
                "payload": {"itemId": item_id},
            }
        )
        del_evt = ws_leader.receive_json()
        assert del_evt["event"] == "trip.board.item.deleted"
        assert del_evt["payload"]["itemId"] == item_id

        # Confirm DB board is now empty
        board_after = client.get(
            f"/api/v1/trips/{trip_id}/items", headers=leader_headers
        ).json()
        assert board_after["total"] == 0


def test_realtime_group_chat_persistence_validation_mute_and_deduplication(
    client: TestClient,
) -> None:
    """Verify persistent chat messages, WS broadcasts, empty validation, mute restriction, and deduplication."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    _, leader_token, leader_headers = ctx["leader"]
    planner_id, planner_token, planner_headers = ctx["planner"]

    with (
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader,
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={planner_token}"
        ) as ws_planner,
    ):
        _ = ws_leader.receive_json()  # sync
        _ = ws_leader.receive_json()  # leader joined
        _ = ws_planner.receive_json()  # sync
        _ = ws_planner.receive_json()  # planner joined
        _ = ws_leader.receive_json()  # leader sees planner

        # 1. Empty / whitespace chat message is rejected
        ws_planner.send_json(
            {"event": "trip.chat.message", "payload": {"body": "   "}}
        )
        err_empty = ws_planner.receive_json()
        assert err_empty["event"] == "trip.error"
        assert err_empty["payload"]["code"] == "VALIDATION_ERROR"

        # 2. Valid chat message over WebSocket is persisted and broadcast to all members
        ws_planner.send_json(
            {
                "event": "trip.chat.message",
                "eventId": "msg_dedup_01",
                "payload": {"body": "Let's book the 5 PM sunset tram tour!"},
            }
        )
        chat_leader = ws_leader.receive_json()
        chat_planner = ws_planner.receive_json()

        assert chat_leader["event"] == "trip.chat.message"
        assert chat_leader["payload"]["body"] == "Let's book the 5 PM sunset tram tour!"
        assert chat_leader["payload"]["userId"] == planner_id
        assert chat_leader["payload"]["senderName"] == "Planner Marco"
        assert chat_planner["payload"]["messageId"] == chat_leader["payload"]["messageId"]

        # 3. Sending the same clientMessageId again does not create a duplicate
        dup_res = client.post(
            f"/api/v1/trips/{trip_id}/chat",
            headers=planner_headers,
            json={
                "body": "Let's book the 5 PM sunset tram tour!",
                "clientMessageId": "msg_dedup_01",
            },
        )
        assert dup_res.status_code == 201
        assert dup_res.json()["messageId"] == chat_leader["payload"]["messageId"]

        history = client.get(
            f"/api/v1/trips/{trip_id}/chat?limit=10&offset=0",
            headers=leader_headers,
        ).json()
        assert history["total"] == 1
        assert history["messages"][0]["body"] == "Let's book the 5 PM sunset tram tour!"

        # 4. Mute Planner -> muted user cannot send chat messages (403 USER_MUTED)
        client.patch(
            f"/api/v1/trips/{trip_id}/members/{planner_id}",
            headers=leader_headers,
            json={"isMuted": True},
        )
        muted_chat = client.post(
            f"/api/v1/trips/{trip_id}/chat",
            headers=planner_headers,
            json={"body": "Can anyone hear me?"},
        )
        assert muted_chat.status_code == 403
        assert muted_chat.json()["error"]["code"] == "USER_MUTED"


def test_contested_slot_voting_lifecycle_and_duplicate_prevention(
    client: TestClient,
) -> None:
    """Verify opening vote, casting votes, duplicate vote prevention, resolving vote, and locking."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    _, _, admin_headers = ctx["admin"]
    _, leader_token, leader_headers = ctx["leader"]
    _, planner_token, planner_headers = ctx["planner"]
    _, _, viewer_headers = ctx["viewer"]

    # Create two candidate dinner venues (Admin only)
    v1 = client.post(
        "/api/v1/venues",
        headers=admin_headers,
        json={
            "venueId": "v_dinner_1",
            "destination": "Lisbon, Portugal",
            "name": "Taberna da Rua",
            "category": "dinner",
            "pricePerPerson": 22.0,
        },
    ).json()
    v2 = client.post(
        "/api/v1/venues",
        headers=admin_headers,
        json={
            "venueId": "v_dinner_2",
            "destination": "Lisbon, Portugal",
            "name": "Jardim do Chiado",
            "category": "dinner",
            "pricePerPerson": 19.0,
        },
    ).json()

    # Create a drafting itinerary item pinned to v1
    item = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=planner_headers,
        json={
            "venueId": v1["id"],
            "dayIndex": 1,
            "startTime": "19:00",
            "endTime": "21:00",
        },
    ).json()
    item_id = item["itemId"]

    with (
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader,
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={planner_token}"
        ) as ws_planner,
    ):
        _ = ws_leader.receive_json()
        _ = ws_leader.receive_json()
        _ = ws_planner.receive_json()
        _ = ws_planner.receive_json()
        _ = ws_leader.receive_json()

        # 1. Planner cannot open a vote (403)
        assert (
            client.post(
                f"/api/v1/trips/{trip_id}/items/{item_id}/vote/open",
                headers=planner_headers,
                json={"candidateVenueIds": [v1["id"], v2["id"]]},
            ).status_code
            == 403
        )

        # 2. Leader opens contested-slot vote via WebSocket
        ws_leader.send_json(
            {
                "event": "trip.vote.open",
                "payload": {
                    "itemId": item_id,
                    "candidateVenueIds": [v1["id"], v2["id"]],
                    "durationSeconds": 600,
                },
            }
        )
        open_evt_leader = ws_leader.receive_json()
        open_evt_planner = ws_planner.receive_json()
        assert open_evt_leader["event"] == "trip.vote.open"
        assert open_evt_planner["event"] == "trip.vote.open"
        assert open_evt_leader["payload"]["lifecycleStage"] == "voting"
        assert set(open_evt_leader["payload"]["candidateVenueIds"]) == {
            v1["id"],
            v2["id"],
        }

        # 3. Viewer cannot cast a vote (403)
        assert (
            client.post(
                f"/api/v1/trips/{trip_id}/items/{item_id}/vote/cast",
                headers=viewer_headers,
                json={"choiceVenueId": v2["id"]},
            ).status_code
            == 403
        )

        # 4. Planner and Leader both vote for v2
        ws_planner.send_json(
            {
                "event": "trip.vote.cast",
                "payload": {"itemId": item_id, "choiceVenueId": v2["id"]},
            }
        )
        cast1_leader = ws_leader.receive_json()
        _ = ws_planner.receive_json()
        assert cast1_leader["event"] == "trip.vote.cast"
        assert cast1_leader["payload"]["tally"][v2["id"]] == 1

        # 5. Planner attempting to cast a duplicate second vote is rejected (409 DUPLICATE_VOTE)
        dup_vote = client.post(
            f"/api/v1/trips/{trip_id}/items/{item_id}/vote/cast",
            headers=planner_headers,
            json={"choiceVenueId": v1["id"]},
        )
        assert dup_vote.status_code == 409
        assert dup_vote.json()["error"]["code"] == "DUPLICATE_VOTE"

        # Leader also votes for v2
        ws_leader.send_json(
            {
                "event": "trip.vote.cast",
                "payload": {"itemId": item_id, "choiceVenueId": v2["id"]},
            }
        )
        cast2_leader = ws_leader.receive_json()
        _ = ws_planner.receive_json()
        assert cast2_leader["payload"]["tally"][v2["id"]] == 2
        assert cast2_leader["payload"]["totalVotes"] == 2

        # 6. Planner cannot resolve the vote (403)
        assert (
            client.post(
                f"/api/v1/trips/{trip_id}/items/{item_id}/vote/resolve",
                headers=planner_headers,
                json={},
            ).status_code
            == 403
        )

        # 7. Leader resolves the vote -> v2 wins and item transitions to 'locked'
        ws_leader.send_json(
            {"event": "trip.vote.resolve", "payload": {"itemId": item_id}}
        )
        resolved_leader = ws_leader.receive_json()
        resolved_planner = ws_planner.receive_json()
        assert resolved_leader["event"] == "trip.vote.resolved"
        assert resolved_planner["event"] == "trip.vote.resolved"
        assert resolved_leader["payload"]["winningVenueId"] == v2["id"]
        assert resolved_leader["payload"]["lifecycleStage"] == "locked"

        # 8. Casting a vote after resolution is rejected (409 VOTE_ALREADY_RESOLVED)
        after_res = client.post(
            f"/api/v1/trips/{trip_id}/items/{item_id}/vote/cast",
            headers=leader_headers,
            json={"choiceVenueId": v1["id"]},
        )
        assert after_res.status_code == 409
        assert after_res.json()["error"]["code"] == "VOTE_ALREADY_RESOLVED"


def test_reconnection_state_sync_and_missed_events_recovery(
    client: TestClient,
) -> None:
    """Verify reconnecting client recovers current board, chat history, and missed sequence events."""
    ctx = _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    _, _, admin_headers = ctx["admin"]
    _, leader_token, leader_headers = ctx["leader"]
    _, planner_token, _ = ctx["planner"]

    # Seed venue via Admin
    belem_venue = client.post(
        "/api/v1/venues",
        headers=admin_headers,
        json={
            "venueId": "v_belem_tower",
            "destination": "Lisbon, Portugal",
            "name": "Belem Tower Visit",
            "category": "tour",
            "pricePerPerson": 15.0,
        },
    ).json()

    # Planner connects, records currentSequence, then disconnects
    with client.websocket_connect(
        f"/api/v1/ws/trips/{trip_id}?token={planner_token}"
    ) as ws_planner_initial:
        initial_sync = ws_planner_initial.receive_json()
        _ = ws_planner_initial.receive_json()  # presence joined
        last_seen_seq = initial_sync["payload"]["currentSequence"]

    # While Planner is offline, Leader creates a board item and posts a chat message
    item_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": belem_venue["id"],
            "dayIndex": 1,
            "startTime": "11:00",
            "endTime": "13:00",
        },
    )
    assert item_res.status_code == 201

    chat_res = client.post(
        f"/api/v1/trips/{trip_id}/chat",
        headers=leader_headers,
        json={"body": "Added Belem Tower while you were offline!"},
    )
    assert chat_res.status_code == 201

    # Planner reconnects with ?lastSequence=<last_seen_seq>
    with client.websocket_connect(
        f"/api/v1/ws/trips/{trip_id}?token={planner_token}&lastSequence={last_seen_seq}"
    ) as ws_planner_reconnected:
        sync_frame = ws_planner_reconnected.receive_json()
        assert sync_frame["event"] == "trip.sync.state"
        sync_payload = sync_frame["payload"]

        assert len(sync_payload["board"]) == 1
        assert sync_payload["board"][0]["venueName"] == "Belem Tower Visit"
        assert len(sync_payload["recentChat"]) == 1
        assert (
            sync_payload["recentChat"][0]["body"]
            == "Added Belem Tower while you were offline!"
        )
        missed_names = [e["event"] for e in sync_payload["missedEvents"]]
        assert "trip.board.item.created" in missed_names
        assert "trip.chat.message" in missed_names

        # Also test unknown event handling and ping/pong over the reconnected socket
        _ = ws_planner_reconnected.receive_json()  # presence reconnected
        ws_planner_reconnected.send_json(
            {"event": "trip.sync.ping", "payload": {"clientSentAt": 1700000000000}}
        )
        pong = ws_planner_reconnected.receive_json()
        assert pong["event"] == "trip.sync.pong"
        assert pong["payload"]["clientSentAt"] == 1700000000000

        ws_planner_reconnected.send_json(
            {"event": "trip.unknown.action", "payload": {}}
        )
        unknown_err = ws_planner_reconnected.receive_json()
        assert unknown_err["event"] == "trip.error"
        assert unknown_err["payload"]["code"] == "UNKNOWN_EVENT_TYPE"
