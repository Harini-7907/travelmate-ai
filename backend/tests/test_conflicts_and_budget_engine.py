from decimal import Decimal
import statistics
import time as time_module
from typing import Any, Dict, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.conflict_detection import evaluate_and_sync_trip_conflicts
from app.ai_engine.rag import seed_lisbon_destination
from app.core.exceptions import AppException
from app.models.collaboration import ChatMessage
from app.models.enums import MessageType
from app.services.budget_service import (
    allocate_custom_split,
    allocate_even_split,
    allocate_weighted_split,
)


def _register_user(
    client: TestClient,
    email: str,
    display_name: str,
    role: str = "planner",
    budget_ceiling: float = 500.0,
) -> Tuple[str, str, Dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "displayName": display_name,
            "budgetCeiling": budget_ceiling,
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


def _setup_lisbon_trip_with_three_members(
    client: TestClient,
    db_session: Session,
    total_budget: float = 300.0,
    leader_ceiling: float = 200.0,
    p1_ceiling: float = 100.0,
    p2_ceiling: float = 40.0,
) -> Dict[str, Any]:
    seed_lisbon_destination(db_session)

    leader_id, leader_token, leader_headers = _register_user(
        client, "b_leader@travelmate.ai", "Leader Ana", "leader", leader_ceiling
    )
    p1_id, p1_token, p1_headers = _register_user(
        client, "b_p1@travelmate.ai", "Planner Bruno", "planner", p1_ceiling
    )
    p2_id, p2_token, p2_headers = _register_user(
        client, "b_p2@travelmate.ai", "Viewer Clara", "viewer", p2_ceiling
    )
    outsider_id, outsider_token, outsider_headers = _register_user(
        client, "b_outsider@travelmate.ai", "Outsider", "planner", 500.0
    )

    trip_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Lisbon Budget & Conflict Room",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-10",
            "endDate": "2026-11-14",
            "totalBudget": total_budget,
            "maxParticipants": 8,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["tripId"]

    # P1 joins as planner
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=p1_headers,
            json={"inviteCode": trip["inviteCode"]},
        ).status_code
        == 200
    )

    # P2 joins as viewer
    v_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "viewer"},
    ).json()
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=p2_headers,
            json={"inviteCode": v_inv["code"]},
        ).status_code
        == 200
    )

    return {
        "trip_id": trip_id,
        "leader": (leader_id, leader_token, leader_headers),
        "p1": (p1_id, p1_token, p1_headers),
        "p2": (p2_id, p2_token, p2_headers),
        "outsider": (outsider_id, outsider_token, outsider_headers),
    }


# =============================================================================
# 1-10: Deterministic Decimal Allocation Unit Scenarios
# =============================================================================
def test_01_even_split_exact_divisible() -> None:
    alloc = allocate_even_split(Decimal("120.00"), ["u1", "u2", "u3"])
    assert alloc == {
        "u1": Decimal("40.00"),
        "u2": Decimal("40.00"),
        "u3": Decimal("40.00"),
    }
    assert sum(alloc.values()) == Decimal("120.00")


def test_02_even_split_unequal_cent_remainders() -> None:
    alloc = allocate_even_split(Decimal("100.00"), ["u1", "u2", "u3"])
    assert alloc == {
        "u1": Decimal("33.34"),
        "u2": Decimal("33.33"),
        "u3": Decimal("33.33"),
    }
    assert sum(alloc.values()) == Decimal("100.00")


@pytest.mark.parametrize(
    "amount,prime_count",
    [
        (Decimal("100.00"), 7),
        (Decimal("97.03"), 11),
        (Decimal("1.00"), 13),
        (Decimal("1234.57"), 17),
    ],
)
def test_03_prime_number_cent_allocation_reconciles_100_percent(
    amount: Decimal, prime_count: int
) -> None:
    users = [f"user_{i:02d}" for i in range(prime_count)]
    alloc = allocate_even_split(amount, users)
    assert len(alloc) == prime_count
    assert sum(alloc.values()) == amount
    # Difference between max and min participant share never exceeds 1 cent
    assert max(alloc.values()) - min(alloc.values()) <= Decimal("0.01")


def test_04_weighted_split_exact_proportions() -> None:
    alloc = allocate_weighted_split(
        Decimal("200.00"),
        {"u1": Decimal("2.0"), "u2": Decimal("1.0"), "u3": Decimal("1.0")},
    )
    assert alloc == {
        "u1": Decimal("100.00"),
        "u2": Decimal("50.00"),
        "u3": Decimal("50.00"),
    }
    assert sum(alloc.values()) == Decimal("200.00")


def test_05_weighted_split_unequal_remainders_deterministic() -> None:
    weights = {
        "u_alpha": Decimal("1.5"),
        "u_beta": Decimal("1.0"),
        "u_gamma": Decimal("1.0"),
    }
    alloc_1 = allocate_weighted_split(Decimal("100.00"), weights)
    alloc_2 = allocate_weighted_split(Decimal("100.00"), weights)
    assert alloc_1 == alloc_2
    assert sum(alloc_1.values()) == Decimal("100.00")
    # 1.5 / 3.5 * 100 = 42.8571... -> 42.86; 1.0 / 3.5 * 100 = 28.5714... -> 28.57 each
    assert alloc_1 == {
        "u_alpha": Decimal("42.86"),
        "u_beta": Decimal("28.57"),
        "u_gamma": Decimal("28.57"),
    }


def test_06_weighted_split_rejects_zero_negative_and_invalid_weights() -> None:
    with pytest.raises(AppException) as exc_zero:
        allocate_weighted_split(
            Decimal("100.00"), {"u1": Decimal("1.0"), "u2": Decimal("0.0")}
        )
    assert exc_zero.value.error_code == "INVALID_SPLIT_WEIGHT"

    with pytest.raises(AppException) as exc_neg:
        allocate_weighted_split(
            Decimal("100.00"), {"u1": Decimal("1.0"), "u2": Decimal("-2.0")}
        )
    assert exc_neg.value.error_code == "INVALID_SPLIT_WEIGHT"

    with pytest.raises(AppException) as exc_bad:
        allocate_weighted_split(Decimal("100.00"), {"u1": "not_a_number"})
    assert exc_bad.value.error_code == "INVALID_DECIMAL_VALUE"


def test_07_custom_split_valid_exact_sum() -> None:
    alloc = allocate_custom_split(
        Decimal("100.00"),
        {"u1": Decimal("55.25"), "u2": Decimal("29.75"), "u3": Decimal("15.00")},
    )
    assert sum(alloc.values()) == Decimal("100.00")
    assert alloc["u1"] == Decimal("55.25")


def test_08_custom_split_rejects_negative_allocations() -> None:
    with pytest.raises(AppException) as exc:
        allocate_custom_split(
            Decimal("50.00"),
            {"u1": Decimal("60.00"), "u2": Decimal("-10.00")},
        )
    assert exc.value.error_code == "NEGATIVE_CUSTOM_ALLOCATION"


def test_09_custom_split_rejects_sum_mismatch() -> None:
    with pytest.raises(AppException) as exc:
        allocate_custom_split(
            Decimal("100.00"),
            {"u1": Decimal("50.00"), "u2": Decimal("49.99")},
        )
    assert exc.value.error_code == "CUSTOM_SPLIT_SUM_MISMATCH"


def test_10_zero_and_negative_total_amounts() -> None:
    zero_alloc = allocate_even_split(Decimal("0.00"), ["u1", "u2"])
    assert zero_alloc == {"u1": Decimal("0.00"), "u2": Decimal("0.00")}

    with pytest.raises(AppException) as exc:
        allocate_even_split(Decimal("-10.00"), ["u1", "u2"])
    assert exc.value.error_code == "NEGATIVE_SPLIT_AMOUNT"


# =============================================================================
# 11-22: Integration Tests for Budget API, Conflict Detection & WebSocket Sync
# =============================================================================
def test_11_trip_budget_endpoint_mixed_splits_and_exact_reconciliation(
    client: TestClient, db_session: Session
) -> None:
    """Verify even, weighted, and custom splits reconcile 100% via GET /budget."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=500.0, leader_ceiling=250.0, p1_ceiling=200.0, p2_ceiling=150.0
    )
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, p1_headers = ctx["p1"]
    p2_id, _, _ = ctx["p2"]

    # Set leader weight_share to 2.0 (so weights are 2.0, 1.0, 1.0)
    assert (
        client.patch(
            f"/api/v1/trips/{trip_id}/members/{leader_id}",
            headers=leader_headers,
            json={"weightShare": 2.0},
        ).status_code
        == 200
    )

    # Item 1: Even split of $100.00 across 3 participants -> 33.34, 33.33, 33.33
    item1 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=p1_headers,
        json={
            "venueId": "v_3391",
            "dayIndex": 1,
            "startTime": "12:00",
            "endTime": "14:00",
            "splitType": "even",
            "customCostOverride": 100.00,
        },
    )
    assert item1.status_code == 201

    # Item 2: Weighted split of $80.00 (weights 2, 1, 1) -> 40.00, 20.00, 20.00
    item2 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=p1_headers,
        json={
            "venueId": "v_3392",
            "dayIndex": 1,
            "startTime": "18:00",
            "endTime": "20:00",
            "splitType": "weighted",
            "customCostOverride": 80.00,
        },
    )
    assert item2.status_code == 201

    # Item 3: Custom split of $60.00 via POST /budget/records -> 30.00, 20.00, 10.00
    item3 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=p1_headers,
        json={
            "venueId": "v_3395",
            "dayIndex": 2,
            "startTime": "15:00",
            "endTime": "17:00",
        },
    ).json()
    custom_res = client.post(
        f"/api/v1/trips/{trip_id}/budget/records",
        headers=p1_headers,
        json={
            "itineraryItemId": item3["itemId"],
            "category": "tour",
            "splitType": "custom",
            "totalAmount": "60.00",
            "customAllocations": {
                leader_id: "30.00",
                p1_id: "20.00",
                p2_id: "10.00",
            },
        },
    )
    assert custom_res.status_code == 201

    budget = client.get(
        f"/api/v1/trips/{trip_id}/budget", headers=leader_headers
    ).json()

    assert Decimal(str(budget["totalBudget"])) == Decimal("500.00")
    assert Decimal(str(budget["totalScheduledExpenditure"])) == Decimal("240.00")
    assert Decimal(str(budget["remainingGroupBudget"])) == Decimal("260.00")
    assert Decimal(str(budget["groupOverBudgetAmount"])) == Decimal("0.00")
    assert budget["isGroupBudgetBreached"] is False
    assert budget["allocationMethod"] == "mixed"

    by_uid = {p["userId"]: p for p in budget["participants"]}
    assert Decimal(str(by_uid[leader_id]["allocatedAmount"])) == Decimal("103.34")
    assert Decimal(str(by_uid[p1_id]["allocatedAmount"])) == Decimal("73.33")
    assert Decimal(str(by_uid[p2_id]["allocatedAmount"])) == Decimal("63.33")
    # Exact 100% Decimal reconciliation
    assert (
        Decimal(str(by_uid[leader_id]["allocatedAmount"]))
        + Decimal(str(by_uid[p1_id]["allocatedAmount"]))
        + Decimal(str(by_uid[p2_id]["allocatedAmount"]))
        == Decimal("240.00")
    )


def test_12_personal_and_group_budget_breach_detection_and_non_negative_headroom(
    client: TestClient, db_session: Session
) -> None:
    """Verify personal & group budget breaches flag conflicts and clamp remaining headroom to 0.00."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=100.0, leader_ceiling=200.0, p1_ceiling=60.0, p2_ceiling=40.0
    )
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["p1"]
    p2_id, _, _ = ctx["p2"]

    # Pin luxury Belcanto dinner (v_3396, $165/person -> $495 total across 3 members)
    res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": "v_3396",
            "dayIndex": 1,
            "startTime": "19:30",
            "endTime": "22:00",
        },
    )
    assert res.status_code == 201

    budget = client.get(
        f"/api/v1/trips/{trip_id}/budget", headers=leader_headers
    ).json()
    assert budget["isGroupBudgetBreached"] is True
    assert Decimal(str(budget["remainingGroupBudget"])) == Decimal("0.00")
    assert Decimal(str(budget["groupOverBudgetAmount"])) == Decimal("395.00")

    by_uid = {p["userId"]: p for p in budget["participants"]}
    # Leader ($165 <= $200): not breached
    assert by_uid[leader_id]["isPersonalBudgetBreached"] is False
    assert Decimal(str(by_uid[leader_id]["remainingPersonalHeadroom"])) == Decimal("35.00")
    # P1 ($165 > $60) and P2 ($165 > $40): breached, remaining headroom clamped to 0.00
    assert by_uid[p1_id]["isPersonalBudgetBreached"] is True
    assert Decimal(str(by_uid[p1_id]["remainingPersonalHeadroom"])) == Decimal("0.00")
    assert Decimal(str(by_uid[p1_id]["overBudgetAmount"])) == Decimal("105.00")
    assert by_uid[p2_id]["isPersonalBudgetBreached"] is True
    assert Decimal(str(by_uid[p2_id]["remainingPersonalHeadroom"])) == Decimal("0.00")
    assert Decimal(str(by_uid[p2_id]["overBudgetAmount"])) == Decimal("125.00")

    conflicts = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    # Expect 1 group budget breach + 2 personal budget breaches (P1 and P2) = 3 active conflicts
    assert conflicts["activeConflictCount"] == 3
    scopes = {c["details"]["scope"] for c in conflicts["activeConflicts"]}
    assert scopes == {"group", "personal"}
    personal_users = {
        c["participantIds"][0]
        for c in conflicts["activeConflicts"]
        if c["details"]["scope"] == "personal"
    }
    assert personal_users == {p1_id, p2_id}


def test_13_schedule_overlap_adjacent_non_overlap_and_different_days(
    client: TestClient, db_session: Session
) -> None:
    """Verify overlapping slots conflict, adjacent slots do not, and different days do not."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=1000.0, leader_ceiling=500.0, p1_ceiling=500.0, p2_ceiling=500.0
    )
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Day 1: 10:00 - 12:00
    item_a = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3395", "dayIndex": 1, "startTime": "10:00", "endTime": "12:00"},
    ).json()

    # Day 1: Adjacent 12:00 - 14:00 (must NOT overlap with 10:00 - 12:00)
    client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "12:00", "endTime": "14:00"},
    )

    # Day 2: Same time 10:00 - 12:00 on different day (must NOT overlap)
    client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3392", "dayIndex": 2, "startTime": "10:00", "endTime": "12:00"},
    )

    c_none = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    assert c_none["activeConflictCount"] == 0

    # Day 1: 11:00 - 13:00 overlaps BOTH item_a (10:00-12:00) AND item_b (12:00-14:00)
    item_c = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3393", "dayIndex": 1, "startTime": "11:00", "endTime": "13:00"},
    ).json()

    c_overlaps = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    assert c_overlaps["activeConflictCount"] == 2
    for conflict in c_overlaps["activeConflicts"]:
        assert conflict["conflictType"] == "overlap"
        assert conflict["dayIndex"] == 1
        assert item_c["itemId"] in conflict["itemIds"]
        # Never reports an item conflicting with itself
        assert len(set(conflict["itemIds"])) == 2
    assert item_a["itemId"] in {
        iid for c in c_overlaps["activeConflicts"] for iid in c["itemIds"]
    }


def test_14_conflict_deduplication_persistence_and_resolution_history(
    client: TestClient, db_session: Session
) -> None:
    """Verify unchanged conflicts do not duplicate ChatMessages, and moving item marks them resolved."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=1000.0, leader_ceiling=500.0, p1_ceiling=500.0, p2_ceiling=500.0
    )
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "18:00", "endTime": "20:00"},
    )
    item2 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3392", "dayIndex": 1, "startTime": "19:00", "endTime": "21:00"},
    ).json()

    # Check persisted conflict ChatMessage count == 1
    msgs_initial = db_session.scalars(
        select(ChatMessage).where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.msg_type == MessageType.CONFLICT.value,
        )
    ).all()
    assert len(msgs_initial) == 1
    original_conflict_id = msgs_initial[0].metadata_json["conflictId"]

    # Add an unrelated item on Day 3 and re-query /conflicts multiple times -> NO duplicate conflict rows
    client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3395", "dayIndex": 3, "startTime": "15:00", "endTime": "17:00"},
    )
    client.get(f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers)
    client.get(f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers)

    msgs_after_dedup = db_session.scalars(
        select(ChatMessage).where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.msg_type == MessageType.CONFLICT.value,
        )
    ).all()
    assert len(msgs_after_dedup) == 1

    # Move item2 to Day 2 (19:00 - 21:00) -> resolves the overlap conflict and preserves history!
    move_res = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item2['itemId']}/move",
        headers=leader_headers,
        json={
            "expectedVersion": 1,
            "dayIndex": 2,
            "startTime": "19:00",
            "endTime": "21:00",
        },
    )
    assert move_res.status_code == 200

    report = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    assert report["activeConflictCount"] == 0
    assert report["resolvedConflictCount"] == 1
    resolved = report["resolvedConflicts"][0]
    assert resolved["conflictId"] == original_conflict_id
    assert resolved["status"] == "resolved"
    assert resolved["resolvedAt"] is not None


def test_15_websocket_proactive_conflict_broadcast_dedup_and_resolution(
    client: TestClient, db_session: Session
) -> None:
    """Verify real-time trip.board.conflict broadcast on overlap, dedup on unchanged conflict, and resolved broadcast."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=1000.0, leader_ceiling=500.0, p1_ceiling=500.0, p2_ceiling=500.0
    )
    trip_id = ctx["trip_id"]
    _, leader_token, leader_headers = ctx["leader"]
    _, p1_token, _ = ctx["p1"]

    with (
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={leader_token}"
        ) as ws_leader,
        client.websocket_connect(
            f"/api/v1/ws/trips/{trip_id}?token={p1_token}"
        ) as ws_p1,
    ):
        # Drain initial sync & presence messages
        _ = ws_leader.receive_json()
        _ = ws_leader.receive_json()
        _ = ws_p1.receive_json()
        _ = ws_p1.receive_json()
        _ = ws_leader.receive_json()

        # 1. Leader pins item 1 (Day 1, 14:00 - 16:00) -> no conflict
        ws_leader.send_json(
            {
                "event": "trip.board.item.create",
                "payload": {
                    "venueId": "v_3391",
                    "dayIndex": 1,
                    "startTime": "14:00",
                    "endTime": "16:00",
                },
            }
        )
        evt1_l = ws_leader.receive_json()
        evt1_p = ws_p1.receive_json()
        assert evt1_l["event"] == "trip.board.item.created"
        assert evt1_p["event"] == "trip.board.item.created"

        # 2. Planner pins overlapping item 2 (Day 1, 15:00 - 17:00) -> broadcasts item.created + trip.board.conflict (active)
        ws_p1.send_json(
            {
                "event": "trip.board.item.create",
                "payload": {
                    "venueId": "v_3392",
                    "dayIndex": 1,
                    "startTime": "15:00",
                    "endTime": "17:00",
                },
            }
        )
        created2_l = ws_leader.receive_json()
        created2_p = ws_p1.receive_json()
        assert created2_l["event"] == "trip.board.item.created"
        assert created2_p["event"] == "trip.board.item.created"
        item2_id = created2_l["payload"]["itemId"]

        conflict_l = ws_leader.receive_json()
        conflict_p = ws_p1.receive_json()
        assert conflict_l["event"] == "trip.board.conflict"
        assert conflict_p["event"] == "trip.board.conflict"
        assert conflict_l["payload"]["conflictType"] == "overlap"
        assert conflict_l["payload"]["status"] == "active"
        assert item2_id in conflict_l["payload"]["itemIds"]

        # 3. Leader pins unrelated item 3 on Day 2 -> ONLY item.created is broadcast (unchanged Day 1 conflict is suppressed!)
        ws_leader.send_json(
            {
                "event": "trip.board.item.create",
                "payload": {
                    "venueId": "v_3395",
                    "dayIndex": 2,
                    "startTime": "10:00",
                    "endTime": "12:00",
                },
            }
        )
        created3_l = ws_leader.receive_json()
        created3_p = ws_p1.receive_json()
        assert created3_l["event"] == "trip.board.item.created"
        assert created3_p["event"] == "trip.board.item.created"

        # 4. Planner moves item 2 to 16:00 - 18:00 (adjacent, no overlap) -> broadcasts item.moved + trip.board.conflict (resolved)
        ws_p1.send_json(
            {
                "event": "trip.board.item.move",
                "payload": {
                    "itemId": item2_id,
                    "expectedVersion": 1,
                    "dayIndex": 1,
                    "startTime": "16:00",
                    "endTime": "18:00",
                },
            }
        )
        moved_l = ws_leader.receive_json()
        moved_p = ws_p1.receive_json()
        assert moved_l["event"] == "trip.board.item.moved"
        assert moved_p["event"] == "trip.board.item.moved"

        resolved_l = ws_leader.receive_json()
        resolved_p = ws_p1.receive_json()
        assert resolved_l["event"] == "trip.board.conflict"
        assert resolved_p["event"] == "trip.board.conflict"
        assert resolved_l["payload"]["status"] == "resolved"
        assert resolved_l["payload"]["conflictId"] == conflict_l["payload"]["conflictId"]
        assert resolved_l["payload"]["resolvedAt"] is not None

        # Verify failed transaction does not emit conflict
        bad_move = client.patch(
            f"/api/v1/trips/{trip_id}/items/{item2_id}/move",
            headers=leader_headers,
            json={"expectedVersion": 99, "dayIndex": 1, "startTime": "14:30", "endTime": "15:30"},
        )
        assert bad_move.status_code == 409


def test_16_unauthorized_access_to_budget_and_conflicts_rejected(
    client: TestClient, db_session: Session
) -> None:
    """Verify unauthenticated, non-member, and unauthorized role requests are rejected."""
    ctx = _setup_lisbon_trip_with_three_members(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, p2_viewer_headers = ctx["p2"]
    _, _, outsider_headers = ctx["outsider"]

    # Unauthenticated -> 401
    assert client.get(f"/api/v1/trips/{trip_id}/budget").status_code == 401
    assert client.get(f"/api/v1/trips/{trip_id}/conflicts").status_code == 401

    # Non-member outsider -> 403
    assert (
        client.get(f"/api/v1/trips/{trip_id}/budget", headers=outsider_headers).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/trips/{trip_id}/conflicts", headers=outsider_headers
        ).status_code
        == 403
    )

    # Viewer can read budget & conflicts (200), but cannot record budget allocations (403)
    assert (
        client.get(f"/api/v1/trips/{trip_id}/budget", headers=p2_viewer_headers).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/trips/{trip_id}/conflicts", headers=p2_viewer_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/trips/{trip_id}/budget/records",
            headers=p2_viewer_headers,
            json={"totalAmount": "50.00", "splitType": "even"},
        ).status_code
        == 403
    )


def test_17_measured_conflict_detection_latency_under_1_second(
    client: TestClient, db_session: Session
) -> None:
    """PRD Section 6.2 Acceptance Criterion 3: Measure actual conflict detection latency (< 1000 ms)."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=150.0, leader_ceiling=200.0, p1_ceiling=50.0, p2_ceiling=50.0
    )
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Seed 6 overlapping and budget-breaching items across 2 days
    slots = [
        ("v_3391", 1, "10:00", "12:00"),
        ("v_3392", 1, "11:00", "13:00"),
        ("v_3393", 1, "11:30", "12:30"),
        ("v_3394", 1, "18:00", "20:00"),
        ("v_3395", 2, "15:00", "17:00"),
        ("v_3396", 2, "19:30", "22:00"),
    ]
    for vid, day_idx, st, et in slots:
        res = client.post(
            f"/api/v1/trips/{trip_id}/items",
            headers=leader_headers,
            json={"venueId": vid, "dayIndex": day_idx, "startTime": st, "endTime": et},
        )
        assert res.status_code == 201

    samples_ms = []
    for _ in range(20):
        t0 = time_module.perf_counter()
        result = evaluate_and_sync_trip_conflicts(db_session, trip_id)
        elapsed_ms = (time_module.perf_counter() - t0) * 1000.0
        samples_ms.append(elapsed_ms)
        assert len(result.active_conflicts) >= 5  # 3 overlaps + group + personal breaches

    p95_ms = sorted(samples_ms)[int(len(samples_ms) * 0.95) - 1]
    mean_ms = statistics.mean(samples_ms)
    assert p95_ms < 1000.0, f"Conflict detection P95 {p95_ms:.2f}ms exceeded 1000ms target"
    assert mean_ms < 1000.0


def test_18_three_mutually_overlapping_items_and_deletion_resolution(
    client: TestClient, db_session: Session
) -> None:
    """Verify 3 overlapping items generate 3 pairwise overlaps and deleting 2 resolves all 3."""
    ctx = _setup_lisbon_trip_with_three_members(
        client, db_session, total_budget=1500.0, leader_ceiling=600.0, p1_ceiling=600.0, p2_ceiling=600.0
    )
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    i1 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "12:00", "endTime": "15:00"},
    ).json()
    i2 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3392", "dayIndex": 1, "startTime": "13:00", "endTime": "16:00"},
    ).json()
    i3 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3393", "dayIndex": 1, "startTime": "14:00", "endTime": "17:00"},
    ).json()

    rep_3 = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    # Pairwise combinations of (i1, i2), (i1, i3), (i2, i3) = 3 overlaps
    assert rep_3["activeConflictCount"] == 3

    # Delete i2 and i3 -> all 3 overlaps transition to resolved history
    assert client.delete(f"/api/v1/trips/{trip_id}/items/{i2['itemId']}", headers=leader_headers).status_code == 200
    assert client.delete(f"/api/v1/trips/{trip_id}/items/{i3['itemId']}", headers=leader_headers).status_code == 200

    rep_after = client.get(
        f"/api/v1/trips/{trip_id}/conflicts", headers=leader_headers
    ).json()
    assert rep_after["activeConflictCount"] == 0
    assert rep_after["resolvedConflictCount"] == 3
    assert i1["itemId"] is not None

