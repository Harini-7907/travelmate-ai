from datetime import datetime, timedelta, timezone
from typing import Tuple

from fastapi.testclient import TestClient


def _create_user_and_headers(
    client: TestClient,
    email: str,
    display_name: str = "Test Traveler",
    role: str = "planner",
) -> Tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPass!2026",
            "displayName": display_name,
            "budgetCeiling": 600.0,
            "dietaryTags": ["vegetarian"],
        },
    )
    assert res.status_code == 201
    data = res.json()
    user_id = data["user"]["id"]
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
            json={"email": email, "password": "StrongPass!2026"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["accessToken"]
    else:
        token = data["accessToken"]
    return user_id, {"Authorization": f"Bearer {token}"}


def _create_trip(
    client: TestClient,
    headers: dict[str, str],
    name: str = "Lisbon Autumn War Room",
    destination: str = "Lisbon, Portugal",
    start_date: str = "2026-11-10",
    end_date: str = "2026-11-14",
    total_budget: float = 1200.0,
    max_participants: int = 8,
):
    return client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": name,
            "destination": destination,
            "startDate": start_date,
            "endDate": end_date,
            "totalBudget": total_budget,
            "maxParticipants": max_participants,
        },
    )


def test_trip_creation_retrieval_and_creator_becomes_leader(client: TestClient) -> None:
    """Verify creating a trip assigns creator as Leader, generates inviteCode, and retrieves cleanly."""
    creator_id, creator_headers = _create_user_and_headers(
        client, "creator@travelmate.ai", "Creator Host"
    )

    create_res = _create_trip(client, creator_headers)
    assert create_res.status_code == 201
    trip = create_res.json()

    assert trip["tripId"] == trip["id"]
    assert trip["name"] == "Lisbon Autumn War Room"
    assert trip["destination"] == "Lisbon, Portugal"
    assert trip["startDate"] == "2026-11-10"
    assert trip["endDate"] == "2026-11-14"
    assert trip["totalBudget"] == 1200.0
    assert trip["maxParticipants"] == 8
    assert trip["participantCount"] == 1
    assert trip["leaderUserId"] == creator_id
    assert trip["myRoomRole"] == "leader"
    assert trip["status"] == "drafting"
    assert trip["inviteCode"].startswith("AB-")

    # Retrieve single trip
    get_res = client.get(f"/api/v1/trips/{trip['tripId']}", headers=creator_headers)
    assert get_res.status_code == 200
    assert get_res.json()["tripId"] == trip["tripId"]

    # Retrieve user's trip list
    list_res = client.get("/api/v1/trips", headers=creator_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["trips"][0]["tripId"] == trip["tripId"]


def test_trip_creation_validation_errors(client: TestClient) -> None:
    """Verify invalid dates, negative budget, and invalid participant counts return 422."""
    _, headers = _create_user_and_headers(client, "validator@travelmate.ai")

    # endDate before startDate
    bad_dates = _create_trip(
        client, headers, start_date="2026-11-15", end_date="2026-11-10"
    )
    assert bad_dates.status_code == 422

    # Non-positive budget
    bad_budget = _create_trip(client, headers, total_budget=0)
    assert bad_budget.status_code == 422

    # Participant limit > 50
    bad_capacity = _create_trip(client, headers, max_participants=51)
    assert bad_capacity.status_code == 422


def test_users_access_only_trips_they_belong_to(client: TestClient) -> None:
    """Verify users only see trips they belong to and cannot access other users' private trips."""
    _, alice_headers = _create_user_and_headers(client, "alice@travelmate.ai")
    _, bob_headers = _create_user_and_headers(client, "bob@travelmate.ai")

    alice_trip = _create_trip(client, alice_headers, name="Alice Private Trip").json()
    bob_trip = _create_trip(client, bob_headers, name="Bob Private Trip").json()

    # Alice's list contains only Alice's trip
    alice_list = client.get("/api/v1/trips", headers=alice_headers).json()
    assert alice_list["total"] == 1
    assert alice_list["trips"][0]["tripId"] == alice_trip["tripId"]

    # Bob attempting to view, update, or delete Alice's trip is rejected with 403
    assert (
        client.get(f"/api/v1/trips/{alice_trip['tripId']}", headers=bob_headers).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/trips/{alice_trip['tripId']}",
            headers=bob_headers,
            json={"name": "Hijacked Name"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/trips/{alice_trip['tripId']}", headers=bob_headers
        ).status_code
        == 403
    )

    # Non-existent trip returns 404
    assert (
        client.get(
            f"/api/v1/trips/non-existent-id-000", headers=bob_headers
        ).status_code
        == 404
    )
    assert bob_trip["tripId"] != alice_trip["tripId"]


def test_trip_updates_closure_and_deletion(client: TestClient) -> None:
    """Verify Trip Leader can update, close/finalize, and delete a trip while non-leaders are blocked."""
    _, leader_headers = _create_user_and_headers(client, "host_upd@travelmate.ai")
    _, planner_headers = _create_user_and_headers(client, "planner_upd@travelmate.ai")

    trip = _create_trip(client, leader_headers, max_participants=5).json()
    trip_id = trip["tripId"]

    # Planner joins
    join_res = client.post(
        "/api/v1/invitations/join",
        headers=planner_headers,
        json={"inviteCode": trip["inviteCode"]},
    )
    assert join_res.status_code == 200

    # Planner cannot update trip details (403)
    planner_patch = client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=planner_headers,
        json={"name": "Planner Edit"},
    )
    assert planner_patch.status_code == 403

    # Leader updates trip details
    leader_patch = client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=leader_headers,
        json={
            "name": "Updated Lisbon War Room",
            "totalBudget": 1800.0,
            "status": "live",
        },
    )
    assert leader_patch.status_code == 200
    assert leader_patch.json()["name"] == "Updated Lisbon War Room"
    assert leader_patch.json()["totalBudget"] == 1800.0
    assert leader_patch.json()["status"] == "live"

    # Leader cannot shrink maxParticipants below current member count (2)
    shrink_res = client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=leader_headers,
        json={"maxParticipants": 1},
    )
    assert shrink_res.status_code == 409
    assert shrink_res.json()["error"]["code"] == "CAPACITY_BELOW_CURRENT_MEMBERS"

    # Planner cannot delete/close trip (403)
    assert (
        client.delete(f"/api/v1/trips/{trip_id}", headers=planner_headers).status_code
        == 403
    )

    # Leader closes trip (mode=close)
    close_res = client.delete(
        f"/api/v1/trips/{trip_id}?mode=close", headers=leader_headers
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"

    closed_trip = client.get(f"/api/v1/trips/{trip_id}", headers=leader_headers).json()
    assert closed_trip["status"] == "finalized"
    assert closed_trip["isLocked"] is True

    # Leader deletes trip (mode=delete)
    del_res = client.delete(f"/api/v1/trips/{trip_id}", headers=leader_headers)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"
    assert (
        client.get(f"/api/v1/trips/{trip_id}", headers=leader_headers).status_code
        == 404
    )


def test_invitation_lifecycle_uniqueness_expiry_and_revocation(
    client: TestClient,
) -> None:
    """Verify invitation generation, uniqueness, masking, expiry, and revocation."""
    _, leader_headers = _create_user_and_headers(client, "inv_leader@travelmate.ai")
    _, viewer_headers = _create_user_and_headers(client, "inv_viewer@travelmate.ai")
    _, late_headers = _create_user_and_headers(client, "inv_late@travelmate.ai")

    trip = _create_trip(client, leader_headers).json()
    trip_id = trip["tripId"]

    # Leader creates a viewer-role invitation
    viewer_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "viewer", "expiresInHours": 24},
    )
    assert viewer_inv.status_code == 201
    viewer_code = viewer_inv.json()["code"]
    assert viewer_code != trip["inviteCode"]

    # Viewer joins using viewer_code
    join_viewer = client.post(
        "/api/v1/invitations/join",
        headers=viewer_headers,
        json={"inviteCode": viewer_code},
    )
    assert join_viewer.status_code == 200
    assert join_viewer.json()["membership"]["roomRole"] == "viewer"

    # Viewer cannot create or revoke invitations (403)
    assert (
        client.post(
            f"/api/v1/trips/{trip_id}/invitations",
            headers=viewer_headers,
            json={"assignedRole": "planner"},
        ).status_code
        == 403
    )

    # Viewer listing invitations sees masked codes and no raw activeInviteCode
    viewer_inv_list = client.get(
        f"/api/v1/trips/{trip_id}/invitations", headers=viewer_headers
    )
    assert viewer_inv_list.status_code == 200
    assert viewer_inv_list.json()["activeInviteCode"] is None
    assert all("****" in inv["code"] for inv in viewer_inv_list.json()["invitations"])

    # Leader attempting to create an invitation with 'leader' or 'admin' role is blocked (403)
    escalate_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "leader"},
    )
    assert escalate_inv.status_code == 403
    assert escalate_inv.json()["error"]["code"] == "ROLE_ESCALATION_FORBIDDEN"

    # Leader creates an already-expired invitation and verifies joining fails
    past_time = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    expired_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "planner", "expiresAt": past_time},
    ).json()

    join_expired = client.post(
        "/api/v1/invitations/join",
        headers=late_headers,
        json={"inviteCode": expired_inv["code"]},
    )
    assert join_expired.status_code == 400
    assert join_expired.json()["error"]["code"] == "INVITATION_EXPIRED"

    # Leader creates a fresh invitation and revokes it; joining with revoked code fails
    revocable_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "planner"},
    ).json()

    revoke_res = client.delete(
        f"/api/v1/trips/{trip_id}/invitations/{revocable_inv['id']}",
        headers=leader_headers,
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["status"] == "revoked"

    join_revoked = client.post(
        "/api/v1/invitations/join",
        headers=late_headers,
        json={"inviteCode": revocable_inv["code"]},
    )
    assert join_revoked.status_code == 400
    assert join_revoked.json()["error"]["code"] == "INVITATION_REVOKED"

    # Invalid/non-existent invitation code returns 404
    join_invalid = client.post(
        "/api/v1/invitations/join",
        headers=late_headers,
        json={"inviteCode": "AB-ZZZZ-NOT-REAL"},
    )
    assert join_invalid.status_code == 404
    assert join_invalid.json()["error"]["code"] == "INVALID_INVITATION_CODE"


def test_duplicate_membership_and_participant_limit_enforced(
    client: TestClient,
) -> None:
    """Verify duplicate joins and joins exceeding maxParticipants are rejected with 409."""
    _, leader_headers = _create_user_and_headers(client, "cap_leader@travelmate.ai")
    _, p1_headers = _create_user_and_headers(client, "cap_p1@travelmate.ai")
    _, p2_headers = _create_user_and_headers(client, "cap_p2@travelmate.ai")

    # Max participants = 2 (Leader + 1 member)
    trip = _create_trip(client, leader_headers, max_participants=2).json()
    code = trip["inviteCode"]

    # Leader trying to join own trip is rejected (409)
    leader_rejoin = client.post(
        "/api/v1/invitations/join",
        headers=leader_headers,
        json={"inviteCode": code},
    )
    assert leader_rejoin.status_code == 409
    assert leader_rejoin.json()["error"]["code"] == "DUPLICATE_TRIP_MEMBERSHIP"

    # P1 joins (2/2 capacity reached)
    p1_join = client.post(
        "/api/v1/invitations/join",
        headers=p1_headers,
        json={"inviteCode": code},
    )
    assert p1_join.status_code == 200
    assert p1_join.json()["trip"]["participantCount"] == 2

    # P1 trying to join a second time is rejected (409)
    p1_dup = client.post(
        "/api/v1/invitations/join",
        headers=p1_headers,
        json={"inviteCode": code},
    )
    assert p1_dup.status_code == 409
    assert p1_dup.json()["error"]["code"] == "DUPLICATE_TRIP_MEMBERSHIP"

    # P2 trying to join when room is full (2/2) is rejected (409)
    p2_full = client.post(
        "/api/v1/invitations/join",
        headers=p2_headers,
        json={"inviteCode": code},
    )
    assert p2_full.status_code == 409
    assert p2_full.json()["error"]["code"] == "PARTICIPANT_LIMIT_REACHED"


def test_participant_management_role_escalation_and_leader_protection(
    client: TestClient,
) -> None:
    """Verify member listing, role updates, escalation prevention, leader protection, and transfer."""
    leader_id, leader_headers = _create_user_and_headers(
        client, "pm_leader@travelmate.ai", "Leader Host"
    )
    p1_id, p1_headers = _create_user_and_headers(
        client, "pm_p1@travelmate.ai", "Planner One"
    )
    p2_id, p2_headers = _create_user_and_headers(
        client, "pm_p2@travelmate.ai", "Planner Two"
    )

    trip = _create_trip(client, leader_headers, max_participants=6).json()
    trip_id = trip["tripId"]
    code = trip["inviteCode"]

    # Both P1 and P2 join
    assert (
        client.post(
            "/api/v1/invitations/join", headers=p1_headers, json={"inviteCode": code}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/invitations/join", headers=p2_headers, json={"inviteCode": code}
        ).status_code
        == 200
    )

    # List members
    members_res = client.get(f"/api/v1/trips/{trip_id}/members", headers=p1_headers)
    assert members_res.status_code == 200
    assert members_res.json()["participantCount"] == 3

    # Non-leader (P1) cannot change P2's role or kick P2 (403)
    assert (
        client.patch(
            f"/api/v1/trips/{trip_id}/members/{p2_id}",
            headers=p1_headers,
            json={"roomRole": "viewer"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/trips/{trip_id}/members/{p2_id}",
            headers=p1_headers,
        ).status_code
        == 403
    )

    # Leader cannot escalate a member to 'admin' (403 ROLE_ESCALATION_FORBIDDEN)
    admin_esc = client.patch(
        f"/api/v1/trips/{trip_id}/members/{p1_id}",
        headers=leader_headers,
        json={"roomRole": "admin"},
    )
    assert admin_esc.status_code == 403
    assert admin_esc.json()["error"]["code"] == "ROLE_ESCALATION_FORBIDDEN"

    # Leader cannot assign 'leader' without transferLeadership=true (403)
    no_transfer_flag = client.patch(
        f"/api/v1/trips/{trip_id}/members/{p1_id}",
        headers=leader_headers,
        json={"roomRole": "leader", "transferLeadership": False},
    )
    assert no_transfer_flag.status_code == 403
    assert no_transfer_flag.json()["error"]["code"] == "LEADERSHIP_TRANSFER_REQUIRED"

    # Leader cannot demote themselves directly (409 LEADER_PROTECTION)
    self_demote = client.patch(
        f"/api/v1/trips/{trip_id}/members/{leader_id}",
        headers=leader_headers,
        json={"roomRole": "planner"},
    )
    assert self_demote.status_code == 409
    assert self_demote.json()["error"]["code"] == "LEADER_PROTECTION"

    # Leader cannot leave/remove themselves without transferring leadership (409)
    leader_leave = client.delete(
        f"/api/v1/trips/{trip_id}/members/{leader_id}",
        headers=leader_headers,
    )
    assert leader_leave.status_code == 409
    assert leader_leave.json()["error"]["code"] == "LEADER_CANNOT_BE_REMOVED"

    # Leader updates P2 to viewer and mutes P2
    upd_p2 = client.patch(
        f"/api/v1/trips/{trip_id}/members/{p2_id}",
        headers=leader_headers,
        json={"roomRole": "viewer", "isMuted": True, "weightShare": 1.25},
    )
    assert upd_p2.status_code == 200
    assert upd_p2.json()["roomRole"] == "viewer"
    assert upd_p2.json()["isMuted"] is True
    assert upd_p2.json()["weightShare"] == 1.25

    # P2 leaves their own trip safely
    p2_leave = client.delete(
        f"/api/v1/trips/{trip_id}/members/{p2_id}",
        headers=p2_headers,
    )
    assert p2_leave.status_code == 200
    assert p2_leave.json()["action"] == "left"
    assert p2_leave.json()["details"]["remainingParticipantCount"] == 2

    # Leader transfers leadership to P1 (transferLeadership=true)
    transfer_res = client.patch(
        f"/api/v1/trips/{trip_id}/members/{p1_id}",
        headers=leader_headers,
        json={"roomRole": "leader", "transferLeadership": True},
    )
    assert transfer_res.status_code == 200
    assert transfer_res.json()["isLeader"] is True
    assert transfer_res.json()["roomRole"] == "leader"

    # Now P1 is Leader, and original leader (now planner) can be removed by P1
    remove_old_leader = client.delete(
        f"/api/v1/trips/{trip_id}/members/{leader_id}",
        headers=p1_headers,
    )
    assert remove_old_leader.status_code == 200
    assert remove_old_leader.json()["action"] == "removed"
    assert remove_old_leader.json()["details"]["remainingParticipantCount"] == 1
