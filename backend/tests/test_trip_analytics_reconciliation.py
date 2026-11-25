from datetime import datetime, timedelta, timezone
from decimal import Decimal
import time as time_mod
from typing import Any, Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai_engine.conflict_detection import evaluate_and_sync_trip_conflicts
from app.ai_engine.rag import seed_lisbon_destination
from app.models.budget import BudgetRecord, BudgetSplit
from app.models.collaboration import ChatMessage, Interaction
from app.models.destination import Venue
from app.models.enums import MessageType, TripStatus
from app.models.itinerary import ItineraryItem, ItemVote
from app.models.trip import Trip, TripMembership
from app.websocket.manager import ws_manager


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


def _setup_test_trip(
    client: TestClient,
    db_session: Session,
    total_budget: float = 1200.0,
) -> Dict[str, Any]:
    seed_lisbon_destination(db_session)

    leader_id, leader_token, leader_headers = _register_user(
        client, "ana_lead@travelmate.ai", "Ana Leader", "leader", 400.0
    )
    p1_id, p1_token, p1_headers = _register_user(
        client, "bruno_p1@travelmate.ai", "Bruno Planner", "planner", 300.0
    )
    v1_id, v1_token, v1_headers = _register_user(
        client, "clara_v1@travelmate.ai", "Clara Viewer", "viewer", 200.0
    )
    outsider_id, outsider_token, outsider_headers = _register_user(
        client, "dan_out@travelmate.ai", "Dan Outsider", "planner", 500.0
    )

    trip_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Lisbon Analytics Test Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-10",
            "endDate": "2026-11-14",
            "totalBudget": total_budget,
            "maxParticipants": 6,
        },
    )
    assert trip_res.status_code == 201
    trip_data = trip_res.json()
    trip_id = trip_data["tripId"]
    invite_code = trip_data["inviteCode"]

    # P1 joins as planner
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=p1_headers,
            json={"inviteCode": invite_code},
        ).status_code
        == 200
    )

    # V1 joins as viewer
    v_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "viewer"},
    ).json()
    assert (
        client.post(
            "/api/v1/invitations/join",
            headers=v1_headers,
            json={"inviteCode": v_inv["code"]},
        ).status_code
        == 200
    )

    return {
        "trip_id": trip_id,
        "invite_code": invite_code,
        "leader": (leader_id, leader_token, leader_headers),
        "planner": (p1_id, p1_token, p1_headers),
        "viewer": (v1_id, v1_token, v1_headers),
        "outsider": (outsider_id, outsider_token, outsider_headers),
    }


# =============================================================================
# 1. Authentication & Security
# =============================================================================

def test_01_unauthenticated_request_returns_401(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    res = client.get(f"/api/v1/trips/{ctx['trip_id']}/analytics")
    assert res.status_code == 401


def test_02_non_existent_trip_returns_404(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    _, _, leader_headers = ctx["leader"]
    res = client.get("/api/v1/trips/00000000-0000-0000-0000-000000000000/analytics", headers=leader_headers)
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "TRIP_NOT_FOUND"


def test_03_cross_trip_isolation_non_member_returns_403(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    _, _, outsider_headers = ctx["outsider"]
    res = client.get(f"/api/v1/trips/{ctx['trip_id']}/analytics", headers=outsider_headers)
    assert res.status_code == 403
    assert res.json()["error"]["code"] in ("NOT_TRIP_PARTICIPANT", "NOT_A_TRIP_MEMBER")


def test_04_all_permitted_room_roles_can_access_analytics(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]

    for role_name in ("leader", "planner", "viewer"):
        _, _, headers = ctx[role_name]
        res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=headers)
        assert res.status_code == 200, f"Role {role_name} failed to access analytics"
        body = res.json()
        assert body["tripId"] == trip_id
        assert body["sessionMetrics"]["totalParticipants"] == 3


# =============================================================================
# 2. Planning Duration Semantics (Dedicated finalized_at & Dynamic Active)
# =============================================================================

def test_05_dynamic_active_trip_duration(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Manipulate trip created_at to 2 hours ago
    trip = db_session.get(Trip, trip_id)
    trip.created_at = datetime.now(timezone.utc) - timedelta(hours=2, minutes=15)
    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res.status_code == 200
    metrics = res.json()["sessionMetrics"]
    assert metrics["isSessionActive"] is True
    assert metrics["finalizedAt"] is None
    assert metrics["planningDurationSeconds"] >= 8100  # at least 2h 15m
    assert "2h 15m" in metrics["planningDurationFormatted"]


def test_06_dedicated_finalized_at_timestamp_integrity(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Close and finalize the trip
    close_res = client.delete(f"/api/v1/trips/{trip_id}?mode=close", headers=leader_headers)
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"

    trip = db_session.get(Trip, trip_id)
    assert trip.status == TripStatus.FINALIZED.value
    assert trip.finalized_at is not None

    # Fix created_at to 3 hours before finalized_at
    trip.created_at = trip.finalized_at - timedelta(hours=3, minutes=30)
    db_session.commit()

    res1 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    dur1 = res1.json()["sessionMetrics"]["planningDurationSeconds"]
    assert dur1 == 12600  # 3h 30m
    assert res1.json()["sessionMetrics"]["planningDurationFormatted"] == "3h 30m"
    assert res1.json()["sessionMetrics"]["isSessionActive"] is False

    # Subsequent update to updated_at must NOT mutate finalized_at or duration
    trip.updated_at = datetime.now(timezone.utc) + timedelta(days=1)
    db_session.commit()

    res2 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    dur2 = res2.json()["sessionMetrics"]["planningDurationSeconds"]
    assert dur2 == dur1, "Planning duration must not mutate when updated_at changes"


def test_07_legacy_finalized_trip_fallback(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    t0 = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)
    t_act = datetime(2026, 11, 1, 14, 0, 0, tzinfo=timezone.utc)
    t_updated = datetime(2026, 11, 5, 12, 0, 0, tzinfo=timezone.utc)

    trip = db_session.get(Trip, trip_id)
    trip.status = TripStatus.FINALIZED.value
    trip.is_locked = True
    trip.finalized_at = None  # Legacy trip without finalized_at
    trip.created_at = t0
    trip.updated_at = t_updated  # Distant updated_at
    db_session.commit()

    # Add a chat message at t_act
    msg = ChatMessage(
        trip_id=trip_id,
        user_id=ctx["leader"][0],
        msg_type=MessageType.CHAT.value,
        body="Final consensus reached!",
        created_at=t_act,
    )
    db_session.add(msg)
    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    metrics = res.json()["sessionMetrics"]
    # Fallback duration should be t_act - t0 = 4 hours (14400s), NEVER t_updated - t0
    assert metrics["planningDurationSeconds"] == 14400
    assert metrics["planningDurationFormatted"] == "4h 0m"


# =============================================================================
# 3. Peak Concurrent Planners & Live Presence Separation
# =============================================================================

def test_08_peak_concurrent_planners_5_minute_sliding_window(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]
    v1_id, _, _ = ctx["viewer"]

    base_time = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)

    # Leader acts at t=0
    # P1 acts at t=2 min (overlap with Leader)
    # V1 acts at t=4 min (overlap with both Leader and P1) -> Peak is 3
    db_session.add(ChatMessage(trip_id=trip_id, user_id=leader_id, msg_type="chat", body="Hi", created_at=base_time))
    db_session.add(ChatMessage(trip_id=trip_id, user_id=p1_id, msg_type="chat", body="Hello", created_at=base_time + timedelta(minutes=2)))
    db_session.add(ChatMessage(trip_id=trip_id, user_id=v1_id, msg_type="chat", body="Hey", created_at=base_time + timedelta(minutes=4)))
    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    metrics = res.json()["sessionMetrics"]
    assert metrics["historicalPeakConcurrentPlanners"] == 3
    assert metrics["concurrencyEstimateMethod"] == "5_minute_sliding_inactivity_window"


def test_09_spaced_events_produce_peak_one_and_separate_live_presence(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]

    base_time = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)

    # Ensure members joined well before base_time and hours apart
    m_rows = db_session.scalars(select(TripMembership).where(TripMembership.trip_id == trip_id)).all()
    for idx, m in enumerate(m_rows):
        m.joined_at = base_time - timedelta(hours=10 + idx * 5)

    # Leader acts at t=0
    # P1 acts at t=15 min (strictly outside 5-minute window) -> Peak remains 1
    db_session.add(ChatMessage(trip_id=trip_id, user_id=leader_id, msg_type="chat", body="Hi", created_at=base_time))
    db_session.add(ChatMessage(trip_id=trip_id, user_id=p1_id, msg_type="chat", body="Hello", created_at=base_time + timedelta(minutes=15)))
    db_session.commit()

    # Simulate live WebSocket room connections in memory
    ws_manager._room_connections[trip_id] = {leader_id: {"dummy_ws_1"}, p1_id: {"dummy_ws_2"}}

    try:
        res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
        metrics = res.json()["sessionMetrics"]
        # Historical peak must remain 1 (not conflated with live presence)
        assert metrics["historicalPeakConcurrentPlanners"] == 1
        # Live presence reported separately
        assert metrics["liveActivePlanners"] == 2
    finally:
        ws_manager._room_connections.pop(trip_id, None)


# =============================================================================
# 4. AI Concierge Question Counting & Deduplication
# =============================================================================

def test_10_ai_concierge_question_counting_and_deduplication(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]

    t0 = datetime(2026, 11, 10, 14, 0, 0, tzinfo=timezone.utc)

    # 1. Normal question by Leader
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=leader_id,
        msg_type=MessageType.AI_ANSWER.value,
        body="Here is a dinner spot",
        metadata_json={
            "question": "Where should we have dinner?",
            "latencyMs": 120.0,
            "constraintsApplied": {"category": "dinner"},
        },
        created_at=t0,
    ))

    # 2. Rapid duplicate submission (same user, identical question 2 seconds later) -> should deduplicate
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=leader_id,
        msg_type=MessageType.AI_ANSWER.value,
        body="Here is a dinner spot",
        metadata_json={
            "question": "Where should we have dinner?",
            "latencyMs": 115.0,
            "constraintsApplied": {"category": "dinner"},
        },
        created_at=t0 + timedelta(seconds=2),
    ))

    # 3. New question by P1
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=p1_id,
        msg_type=MessageType.AI_ANSWER.value,
        body="Here is an art museum",
        metadata_json={
            "question": "Any museums nearby?",
            "latencyMs": 160.0,
            "constraintsApplied": {"category": "attraction"},
        },
        created_at=t0 + timedelta(minutes=1),
    ))

    # 4. Chat messages, system messages, and conflict alerts must NOT be counted as questions
    db_session.add(ChatMessage(trip_id=trip_id, user_id=leader_id, msg_type=MessageType.CHAT.value, body="Sounds good!", created_at=t0))
    db_session.add(ChatMessage(trip_id=trip_id, user_id=None, msg_type=MessageType.CONFLICT.value, body="Conflict alert", created_at=t0))

    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    ai_usage = res.json()["aiUsage"]

    assert ai_usage["totalUserQuestions"] == 2
    assert ai_usage["uniqueQuestionAskers"] == 2
    assert ai_usage["avgResponseLatencyMs"] == 140.0  # mean(120, 160)
    assert ai_usage["categoriesQueried"]["dinner"] == 1
    assert ai_usage["categoriesQueried"]["attraction"] == 1


# =============================================================================
# 5. Conflict Analytics & Lifecycle Completeness
# =============================================================================

def test_11_conflict_lifecycle_and_fingerprint_deduplication(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Post 2 overlapping itinerary items
    i1 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "10:00", "endTime": "12:00"},
    ).json()
    i2 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3392", "dayIndex": 1, "startTime": "11:00", "endTime": "13:00"},
    ).json()

    # Re-evaluate multiple times to ensure sync sweeps do not duplicate flagged counts
    for _ in range(3):
        evaluate_and_sync_trip_conflicts(db_session, trip_id)

    res1 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    conf1 = res1.json()["conflictMetrics"]
    assert conf1["totalConflictsFlagged"] == 1
    assert conf1["activeConflictsCount"] == 1
    assert conf1["totalConflictsResolved"] == 0
    assert conf1["resolutionRatePct"] == 0.0
    assert conf1["lifecycleCompleteness"] == "COMPLETE"

    # Now delete i2 to resolve the conflict
    assert client.delete(f"/api/v1/trips/{trip_id}/items/{i2['itemId']}", headers=leader_headers).status_code == 200

    res2 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    conf2 = res2.json()["conflictMetrics"]
    assert conf2["totalConflictsFlagged"] == 1
    assert conf2["activeConflictsCount"] == 0
    assert conf2["totalConflictsResolved"] == 1
    assert conf2["resolutionRatePct"] == 100.0
    assert conf2["lifecycleCompleteness"] == "COMPLETE"


def test_12_malformed_conflict_record_surfaces_incomplete_status(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Inject a malformed conflict message with missing status and fingerprint
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=None,
        msg_type=MessageType.CONFLICT.value,
        body="Corrupted conflict",
        metadata_json={"details": "bad record"},
    ))
    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    conf = res.json()["conflictMetrics"]
    assert conf["unknownLifecycleCount"] == 1
    assert conf["lifecycleCompleteness"] == "INCOMPLETE"


# =============================================================================
# 6. Budget Accounting & 100% Exact Decimal Ledger Audit
# =============================================================================

def test_13_cent_level_exact_decimal_budget_reconciliation(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session, total_budget=600.0)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]
    v1_id, _, _ = ctx["viewer"]

    # 1. Pinned Item with explicit BudgetRecord ($100.00 even split among 3 members: $33.34, $33.33, $33.33)
    item_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "10:00", "endTime": "12:00", "customCostOverride": "100.00"},
    ).json()

    # Record budget split explicitly
    rec_res = client.post(
        f"/api/v1/trips/{trip_id}/budget/records",
        headers=leader_headers,
        json={"itineraryItemId": item_res["itemId"], "totalAmount": "100.00", "splitType": "even"},
    )
    assert rec_res.status_code == 201

    # 2. Standalone custom budget record ($50.00 split: Ana $25.00, Bruno $25.00, Clara $0.00)
    rec2_res = client.post(
        f"/api/v1/trips/{trip_id}/budget/records",
        headers=leader_headers,
        json={
            "totalAmount": "50.00",
            "splitType": "custom",
            "customAllocations": {leader_id: "25.00", p1_id: "25.00", v1_id: "0.00"},
        },
    )
    assert rec2_res.status_code == 201

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res.status_code == 200
    body = res.json()

    accounting = body["budgetAccounting"]
    audit = body["ledgerAudit"]

    # Recorded = $100.00 + $50.00 = $150.00
    assert accounting["recordedExpenditure"] == "150.00"
    assert accounting["allocatedExpenditure"] == "150.00"
    assert accounting["plannedExpenditure"] == "100.00"
    assert accounting["remainingGroupBudget"] == "450.00"
    assert accounting["isGroupBudgetBreached"] is False

    # Audit Ledger Invariants
    assert audit["recordedExpenditure"] == "150.00"
    assert audit["allocatedExpenditure"] == "150.00"
    assert audit["participantAllocationsTotal"] == "150.00"
    assert audit["recordedAllocatedVariance"] == "0.00"
    assert audit["allocatedParticipantVariance"] == "0.00"
    assert audit["isReconciled"] is True
    assert audit["reconciliationAccuracyPct"] == 100.0
    assert audit["reconciliationStatus"] == "RECONCILED"
    assert audit["unrecordedItemIds"] == []
    assert audit["unallocatedRecordIds"] == []
    assert audit["inconsistentRecordIds"] == []
    assert audit["orphanedSplitIds"] == []


def test_14_unrecorded_items_surfaced_without_mutating_data(client: TestClient, db_session: Session) -> None:
    ctx = _setup_test_trip(client, db_session, total_budget=600.0)
    trip_id = ctx["trip_id"]
    _, _, leader_headers = ctx["leader"]

    # Pin an item with cost override but DO NOT create a BudgetRecord for it
    item_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "10:00", "endTime": "12:00", "customCostOverride": "75.00"},
    ).json()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    body = res.json()
    audit = body["ledgerAudit"]
    accounting = body["budgetAccounting"]

    assert accounting["plannedExpenditure"] == "75.00"
    assert accounting["recordedExpenditure"] == "0.00"
    assert accounting["plannedVsRecordedVariance"] == "75.00"

    assert audit["isReconciled"] is False
    assert audit["reconciliationStatus"] == "INCOMPLETE_RECORDS"
    assert item_res["itemId"] in audit["unrecordedItemIds"]

    # Re-query DB to verify nothing was mutated
    records_count = db_session.scalar(select(func.count()).select_from(BudgetRecord).where(BudgetRecord.trip_id == trip_id))
    assert records_count == 0, "Analytics must be strictly read-only and never silently create budget records"


# =============================================================================
# 7. Comprehensive Ground-Truth Verified Session (PRD Section 6.3 AC)
# =============================================================================

def test_15_ground_truth_multi_member_planning_session_prd_ac(client: TestClient, db_session: Session) -> None:
    """PRD Section 6.3 Acceptance Criterion: Verify all session analytics numbers

    reconcile exactly with the underlying event log for a fully manually verified test session.
    """
    ctx = _setup_test_trip(client, db_session, total_budget=1000.0)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]
    v1_id, _, _ = ctx["viewer"]

    t0 = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)

    # 1. Manually seed 4 chat messages (2 human chat, 2 AI concierge Q&A)
    # Chat 1 (Human)
    db_session.add(ChatMessage(trip_id=trip_id, user_id=leader_id, msg_type="chat", body="Welcome team!", created_at=t0))
    # AI Q&A 1
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=leader_id,
        msg_type=MessageType.AI_ANSWER.value,
        body="Grounded answer 1",
        metadata_json={"question": "Find vegan lunch", "latencyMs": 150.0, "constraintsApplied": {"category": "lunch"}},
        created_at=t0 + timedelta(minutes=5),
    ))
    # AI Q&A 2
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=p1_id,
        msg_type=MessageType.AI_ANSWER.value,
        body="Grounded answer 2",
        metadata_json={"question": "Find dinner spot", "latencyMs": 250.0, "constraintsApplied": {"category": "dinner"}},
        created_at=t0 + timedelta(minutes=10),
    ))
    # Chat 2 (Human)
    db_session.add(ChatMessage(trip_id=trip_id, user_id=v1_id, msg_type="chat", body="Looks great!", created_at=t0 + timedelta(minutes=15)))

    # 2. Add 2 itinerary items and their exact budget records
    v3391 = db_session.scalar(select(Venue).where(Venue.external_id == "v_3391"))
    v3392 = db_session.scalar(select(Venue).where(Venue.external_id == "v_3392"))

    item1 = ItineraryItem(
        trip_id=trip_id,
        venue_id=v3391.id,
        pinned_by_user_id=leader_id,
        day_index=1,
        start_time=datetime.strptime("12:00", "%H:%M").time(),
        end_time=datetime.strptime("14:00", "%H:%M").time(),
        custom_cost_override=Decimal("120.00"),
        created_at=t0 + timedelta(minutes=20),
        updated_at=t0 + timedelta(minutes=20),
    )
    item2 = ItineraryItem(
        trip_id=trip_id,
        venue_id=v3392.id,
        pinned_by_user_id=p1_id,
        day_index=1,
        start_time=datetime.strptime("19:00", "%H:%M").time(),
        end_time=datetime.strptime("21:00", "%H:%M").time(),
        custom_cost_override=Decimal("90.00"),
        created_at=t0 + timedelta(minutes=25),
        updated_at=t0 + timedelta(minutes=25),
    )
    db_session.add_all([item1, item2])
    db_session.flush()

    # Budget Record 1: $120.00 split equally among 3 users ($40.00 each)
    rec1 = BudgetRecord(
        trip_id=trip_id,
        itinerary_item_id=item1.id,
        recorded_by_user_id=leader_id,
        category="lunch",
        record_type="expense",
        split_type="even",
        total_amount=Decimal("120.00"),
        created_at=t0 + timedelta(minutes=20),
    )
    db_session.add(rec1)
    db_session.flush()
    for uid in (leader_id, p1_id, v1_id):
        db_session.add(BudgetSplit(budget_record_id=rec1.id, itinerary_item_id=item1.id, user_id=uid, allocated_amount=Decimal("40.00"), weight_used=Decimal("1.0000")))

    # Budget Record 2: $90.00 split equally among 3 users ($30.00 each)
    rec2 = BudgetRecord(
        trip_id=trip_id,
        itinerary_item_id=item2.id,
        recorded_by_user_id=p1_id,
        category="dinner",
        record_type="expense",
        split_type="even",
        total_amount=Decimal("90.00"),
        created_at=t0 + timedelta(minutes=25),
    )
    db_session.add(rec2)
    db_session.flush()
    for uid in (leader_id, p1_id, v1_id):
        db_session.add(BudgetSplit(budget_record_id=rec2.id, itinerary_item_id=item2.id, user_id=uid, allocated_amount=Decimal("30.00"), weight_used=Decimal("1.0000")))

    # 3. Add 1 resolved conflict
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=None,
        msg_type=MessageType.CONFLICT.value,
        body="Overlap resolved",
        metadata_json={
            "conflictId": "conf_gt_01",
            "fingerprint": "overlap:day1:i1:i2",
            "conflictType": "scheduleOverlap",
            "status": "resolved",
            "detectedAt": (t0 + timedelta(minutes=21)).isoformat(),
            "resolvedAt": (t0 + timedelta(minutes=24)).isoformat(),
        },
        created_at=t0 + timedelta(minutes=21),
    ))

    # 4. Finalize the trip at t0 + 30 minutes
    trip = db_session.get(Trip, trip_id)
    trip.created_at = t0
    trip.status = TripStatus.FINALIZED.value
    trip.is_locked = True
    trip.finalized_at = t0 + timedelta(minutes=30)
    db_session.commit()

    # Query analytics
    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res.status_code == 200
    data = res.json()

    # Assert exact ground-truth values
    assert data["sessionMetrics"]["planningDurationSeconds"] == 1800  # exactly 30 minutes
    assert data["sessionMetrics"]["planningDurationFormatted"] == "30m"
    assert data["sessionMetrics"]["isSessionActive"] is False
    assert data["sessionMetrics"]["totalParticipants"] == 3
    assert data["sessionMetrics"]["totalItineraryItems"] == 2
    assert data["sessionMetrics"]["totalChatMessages"] == 5  # 2 chat + 2 AI + 1 conflict

    # AI Q&A metrics
    assert data["aiUsage"]["totalUserQuestions"] == 2
    assert data["aiUsage"]["uniqueQuestionAskers"] == 2
    assert data["aiUsage"]["avgResponseLatencyMs"] == 200.0  # (150 + 250) / 2
    assert data["aiUsage"]["categoriesQueried"] == {"lunch": 1, "dinner": 1}

    # Conflict metrics
    assert data["conflictMetrics"]["totalConflictsFlagged"] == 1
    assert data["conflictMetrics"]["totalConflictsResolved"] == 1
    assert data["conflictMetrics"]["activeConflictsCount"] == 0
    assert data["conflictMetrics"]["resolutionRatePct"] == 100.0
    assert data["conflictMetrics"]["avgResolutionTimeSeconds"] == 180.0  # 3 minutes

    # Budget accounting
    assert data["budgetAccounting"]["totalTripBudget"] == "1000.00"
    assert data["budgetAccounting"]["plannedExpenditure"] == "210.00"  # 120 + 90
    assert data["budgetAccounting"]["recordedExpenditure"] == "210.00"
    assert data["budgetAccounting"]["allocatedExpenditure"] == "210.00"
    assert data["budgetAccounting"]["plannedVsRecordedVariance"] == "0.00"
    assert data["budgetAccounting"]["remainingGroupBudget"] == "790.00"
    assert data["budgetAccounting"]["isGroupBudgetBreached"] is False

    # Participant allocations: Ana $70, Bruno $70, Clara $70
    for p in data["budgetAccounting"]["participants"]:
        assert p["allocatedAmount"] == "70.00"
        assert p["isPersonalBudgetBreached"] is False

    # Ledger audit
    assert data["ledgerAudit"]["isReconciled"] is True
    assert data["ledgerAudit"]["reconciliationAccuracyPct"] == 100.0
    assert data["ledgerAudit"]["reconciliationStatus"] == "RECONCILED"
    assert data["ledgerAudit"]["recordedAllocatedVariance"] == "0.00"
    assert data["ledgerAudit"]["allocatedParticipantVariance"] == "0.00"


def test_16_global_admin_can_access_analytics_without_trip_membership(
    client: TestClient,
    db_session: Session,
):
    """Verify that a global system admin (UserRole.ADMIN) can query trip analytics

    without having an explicit TripMembership row, succeeding with status 200.
    """
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]

    # Register a global admin user
    admin_id, admin_token, admin_headers = _register_user(
        client, "super_admin@travelmate.ai", "Global Admin", role="admin"
    )

    # Confirm the admin has NO membership record for this trip
    admin_membership = db_session.scalar(
        select(TripMembership).where(
            TripMembership.trip_id == trip_id,
            TripMembership.user_id == admin_id,
        )
    )
    assert admin_membership is None

    # Query analytics with admin credentials - must succeed with 200 OK
    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["tripId"] == trip_id
    assert "sessionMetrics" in data
    assert "budgetAccounting" in data
    assert "ledgerAudit" in data


def test_17_alembic_migration_0003_upgrade_and_downgrade():
    """Verify Alembic migration 0003_add_trip_finalized_at upgrade and downgrade

    in an isolated database, confirming nullable column creation, downgrade dropping,
    and row preservation across schema changes.
    """
    import os
    import sys
    import tempfile
    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config

    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    temp_dir = tempfile.mkdtemp()
    db_file = os.path.join(temp_dir, "test_migration_0003.db")
    db_url = f"sqlite:///{db_file}"

    ini_path = os.path.join(backend_dir, "alembic.ini")
    script_loc = os.path.join(backend_dir, "alembic")

    cfg = Config(ini_path)
    cfg.set_main_option("script_location", script_loc)
    cfg.set_main_option("sqlalchemy.url", db_url)

    engine = sa.create_engine(db_url)

    try:
        # 1. Upgrade to down_revision 0002_add_trip_name
        command.upgrade(cfg, "0002_add_trip_name")

        inspector = sa.inspect(engine)
        cols_0002 = [c["name"] for c in inspector.get_columns("trips")]
        assert "name" in cols_0002
        assert "finalized_at" not in cols_0002

        # 2. Insert test user and trip row at revision 0002 to test row preservation
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, display_name, role, budget_ceiling, dietary_tags, is_active, created_at, updated_at) "
                    "VALUES ('u-mig-1', 'mig@travelmate.ai', 'hash', 'Mig User', 'leader', 1000.0, '[]', 1, '2026-11-10 10:00:00', '2026-11-10 10:00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO trips (id, name, invite_code, leader_user_id, destination, start_date, end_date, total_budget, status, max_participants, is_locked, created_at, updated_at) "
                    "VALUES ('t-mig-1', 'Pre-Migration Trip', 'AB-MIG1', 'u-mig-1', 'Lisbon', '2026-11-10', '2026-11-14', 1500.0, 'drafting', 6, 0, '2026-11-10 10:00:00', '2026-11-10 10:00:00')"
                )
            )

        # 3. Upgrade to revision 0003_add_trip_finalized_at
        command.upgrade(cfg, "0003_add_trip_finalized_at")

        inspector = sa.inspect(engine)
        cols_0003 = [c["name"] for c in inspector.get_columns("trips")]
        assert "finalized_at" in cols_0003

        # Verify existing row data is preserved and finalized_at is NULL
        with engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, name, status, finalized_at FROM trips WHERE id = 't-mig-1'")
            ).fetchone()
            assert row is not None
            assert row[0] == "t-mig-1"
            assert row[1] == "Pre-Migration Trip"
            assert row[2] == "drafting"
            assert row[3] is None

        # 4. Update finalized_at on the row
        with engine.begin() as conn:
            conn.execute(
                sa.text("UPDATE trips SET finalized_at = '2026-11-10 12:00:00' WHERE id = 't-mig-1'")
            )

        # 5. Downgrade back to 0002_add_trip_name
        command.downgrade(cfg, "0002_add_trip_name")

        inspector = sa.inspect(engine)
        cols_downgrade = [c["name"] for c in inspector.get_columns("trips")]
        assert "finalized_at" not in cols_downgrade
        assert "name" in cols_downgrade

        # Verify row is still preserved
        with engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, name, status FROM trips WHERE id = 't-mig-1'")
            ).fetchone()
            assert row is not None
            assert row[0] == "t-mig-1"
            assert row[1] == "Pre-Migration Trip"

        # 6. Re-upgrade to head (0003)
        command.upgrade(cfg, "0003_add_trip_finalized_at")
        inspector = sa.inspect(engine)
        cols_final = [c["name"] for c in inspector.get_columns("trips")]
        assert "finalized_at" in cols_final

    finally:
        engine.dispose()
        try:
            if os.path.exists(db_file):
                os.remove(db_file)
            if os.path.exists(temp_dir):
                os.rmdir(temp_dir)
        except Exception:
            pass


def test_18_orphaned_split_with_null_budget_record_id_detected(
    client: TestClient,
    db_session: Session,
):
    """Verify that a BudgetSplit with budget_record_id=NULL linked to a valid ItineraryItem

    is accurately detected as an orphaned split and flagged in ledger audit without data mutation.
    """
    from datetime import time

    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, _ = ctx["planner"]

    venue = db_session.scalars(select(Venue)).first()
    assert venue is not None

    item = ItineraryItem(
        trip_id=trip_id,
        venue_id=venue.id,
        pinned_by_user_id=leader_id,
        day_index=1,
        start_time=time(14, 0),
        end_time=time(16, 0),
        lifecycle_stage="locked",
        custom_cost_override=Decimal("100.00"),
    )
    db_session.add(item)
    db_session.flush()

    orphan_split = BudgetSplit(
        id="orphan-split-null-record-01",
        budget_record_id=None,
        itinerary_item_id=item.id,
        user_id=p1_id,
        allocated_amount=Decimal("50.00"),
        weight_used=Decimal("1.0000"),
    )
    db_session.add(orphan_split)
    db_session.commit()

    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res.status_code == 200
    data = res.json()
    audit = data["ledgerAudit"]

    assert "orphan-split-null-record-01" in audit["orphanedSplitIds"]
    assert audit["isReconciled"] is False
    assert audit["reconciliationStatus"] in ("INCOMPLETE_RECORDS", "VARIANCE_DETECTED")
    assert data["budgetAccounting"]["allocatedExpenditure"] == "50.00"

    refreshed_split = db_session.get(BudgetSplit, "orphan-split-null-record-01")
    assert refreshed_split is not None
    assert refreshed_split.budget_record_id is None
    assert refreshed_split.allocated_amount == Decimal("50.00")


def test_19_cross_trip_isolation_for_orphan_detection(
    client: TestClient,
    db_session: Session,
):
    """Verify that orphaned splits on Trip B are strictly isolated and never

    leak into or affect the ledger audit or reconciliation of Trip A.
    """
    from datetime import time

    # Setup Trip A
    ctx_a = _setup_test_trip(client, db_session, total_budget=1000.0)
    trip_a_id = ctx_a["trip_id"]
    _, _, leader_a_headers = ctx_a["leader"]

    # Setup Trip B (distinct users and trip)
    leader_b_id, _, leader_b_headers = _register_user(
        client, "leader_b@travelmate.ai", "Leader B", "leader", 600.0
    )
    user_b_id, _, _ = _register_user(
        client, "user_b@travelmate.ai", "User B", "planner", 400.0
    )
    res_b = client.post(
        "/api/v1/trips",
        headers=leader_b_headers,
        json={
            "name": "Trip B with Orphan Split",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-20",
            "endDate": "2026-11-25",
            "totalBudget": 800.0,
            "maxParticipants": 4,
        },
    )
    assert res_b.status_code == 201
    trip_b_id = res_b.json()["tripId"]

    venue = db_session.scalars(select(Venue)).first()
    item_b = ItineraryItem(
        trip_id=trip_b_id,
        venue_id=venue.id,
        pinned_by_user_id=leader_b_id,
        day_index=1,
        start_time=time(10, 0),
        end_time=time(12, 0),
        lifecycle_stage="locked",
        custom_cost_override=Decimal("80.00"),
    )
    db_session.add(item_b)
    db_session.flush()

    orphan_split_b = BudgetSplit(
        id="orphan-split-trip-b",
        budget_record_id=None,
        itinerary_item_id=item_b.id,
        user_id=user_b_id,
        allocated_amount=Decimal("40.00"),
        weight_used=Decimal("1.0000"),
    )
    db_session.add(orphan_split_b)
    db_session.commit()

    # 1. Query Trip A analytics: Trip A must have ZERO trace of Trip B's orphan split
    res_a = client.get(f"/api/v1/trips/{trip_a_id}/analytics", headers=leader_a_headers)
    assert res_a.status_code == 200
    data_a = res_a.json()
    audit_a = data_a["ledgerAudit"]
    assert "orphan-split-trip-b" not in audit_a["orphanedSplitIds"]
    assert audit_a["orphanedSplitIds"] == []
    assert data_a["budgetAccounting"]["allocatedExpenditure"] == "0.00"

    # 2. Query Trip B analytics: Trip B DOES detect its orphan split
    res_b_analytics = client.get(f"/api/v1/trips/{trip_b_id}/analytics", headers=leader_b_headers)
    assert res_b_analytics.status_code == 200
    data_b = res_b_analytics.json()
    audit_b = data_b["ledgerAudit"]
    assert "orphan-split-trip-b" in audit_b["orphanedSplitIds"]
    assert data_b["budgetAccounting"]["allocatedExpenditure"] == "40.00"


def test_20_trip_with_no_activity_reports_zero_historical_peak(client: TestClient, db_session: Session) -> None:
    """Verify that a trip with no planning activity reports peak concurrency 0,

    and that live WebSocket presence does not alter historical peak.
    """
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, p1_headers = ctx["planner"]

    # 1. Fresh trip with members but NO chat messages, NO itinerary items, and NO budget records
    res = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res.status_code == 200
    metrics = res.json()["sessionMetrics"]
    assert metrics["historicalPeakConcurrentPlanners"] == 0
    assert metrics["liveActivePlanners"] == 0

    # 2. Simulate live WebSocket presence (2 planners online)
    ws_manager._room_connections[trip_id] = {leader_id: {"dummy_ws_1"}, p1_id: {"dummy_ws_2"}}
    try:
        res_live = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
        assert res_live.status_code == 200
        live_metrics = res_live.json()["sessionMetrics"]
        # Historical peak MUST remain 0 (never conflated with live presence)
        assert live_metrics["historicalPeakConcurrentPlanners"] == 0
        # Live presence is reported separately as 2
        assert live_metrics["liveActivePlanners"] == 2
    finally:
        ws_manager._room_connections.pop(trip_id, None)

    # 3. Add single activity event: historical peak becomes 1
    base_time = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=leader_id,
        msg_type="chat",
        body="Planning starts now",
        created_at=base_time,
    ))
    db_session.commit()

    res_single = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res_single.status_code == 200
    assert res_single.json()["sessionMetrics"]["historicalPeakConcurrentPlanners"] == 1

    # 4. Add concurrent activity within 5-minute sliding window: peak becomes 2
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=p1_id,
        msg_type="chat",
        body="I'm here too",
        created_at=base_time + timedelta(minutes=2),
    ))
    db_session.commit()

    res_concurrent = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res_concurrent.status_code == 200
    assert res_concurrent.json()["sessionMetrics"]["historicalPeakConcurrentPlanners"] == 2


def test_21_item_vote_and_trip_scoped_interaction_contribute_to_concurrency(
    client: TestClient, db_session: Session
) -> None:
    """Verify that ItemVote and trip-scoped Interaction events contribute to historical peak concurrency."""
    ctx = _setup_test_trip(client, db_session)
    trip_id = ctx["trip_id"]
    leader_id, _, leader_headers = ctx["leader"]
    p1_id, _, p1_headers = ctx["planner"]
    v1_id, _, _ = ctx["viewer"]

    venue = db_session.scalars(select(Venue)).first()
    assert venue is not None

    base_time = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)

    # 1. Leader posts a chat message at t=0 -> Peak = 1
    db_session.add(ChatMessage(
        trip_id=trip_id,
        user_id=leader_id,
        msg_type="chat",
        body="Starting our itinerary vote",
        created_at=base_time,
    ))
    db_session.commit()

    res1 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res1.json()["sessionMetrics"]["historicalPeakConcurrentPlanners"] == 1

    # 2. Add an itinerary item for voting
    item = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={"venueId": "v_3391", "dayIndex": 1, "startTime": "10:00", "endTime": "12:00"},
    ).json()
    item_id = item["itemId"]

    # Planner P1 casts an ItemVote at t=2 min (within 5-min window of Leader's chat)
    # Planner P1 has NO chat messages and NO budget records.
    db_session.add(ItemVote(
        itinerary_item_id=item_id,
        user_id=p1_id,
        choice_venue_id=venue.id,
        cast_at=base_time + timedelta(minutes=2),
    ))
    db_session.commit()

    # Peak should now be 2 (Leader + Planner P1 overlapping)
    res2 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res2.json()["sessionMetrics"]["historicalPeakConcurrentPlanners"] == 2

    # 3. Viewer V1 records an in-room Interaction (likes a venue with trip_id=trip_id) at t=4 min
    # Viewer V1 has NO chat messages, NO itinerary edits, and NO budget records.
    db_session.add(Interaction(
        user_id=v1_id,
        trip_id=trip_id,
        venue_id=venue.id,
        destination="Lisbon, Portugal",
        category="attraction",
        liked=True,
        created_at=base_time + timedelta(minutes=4),
    ))
    db_session.commit()

    # Peak should now be 3 (Leader, Planner P1, Viewer V1 all concurrent in 5-minute window)
    res3 = client.get(f"/api/v1/trips/{trip_id}/analytics", headers=leader_headers)
    assert res3.json()["sessionMetrics"]["historicalPeakConcurrentPlanners"] == 3


def test_22_vote_and_interaction_cross_trip_isolation_and_none_trip_exclusion(
    client: TestClient, db_session: Session
) -> None:
    """Verify that interactions with trip_id=None and votes/interactions from other trips are excluded."""
    # Trip A
    ctx_a = _setup_test_trip(client, db_session)
    trip_a_id = ctx_a["trip_id"]
    leader_a_id, _, leader_a_headers = ctx_a["leader"]

    venue = db_session.scalars(select(Venue)).first()
    assert venue is not None

    # Trip B
    leader_b_id, _, leader_b_headers = _register_user(
        client, "leader_iso_b@travelmate.ai", "Leader B", "leader", 600.0
    )
    user_b_id, _, _ = _register_user(
        client, "user_iso_b@travelmate.ai", "User B", "planner", 400.0
    )
    res_b = client.post(
        "/api/v1/trips",
        headers=leader_b_headers,
        json={
            "name": "Trip B Isolation",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-10",
            "endDate": "2026-11-14",
            "totalBudget": 1000.0,
            "maxParticipants": 6,
        },
    )
    assert res_b.status_code == 201
    trip_b_id = res_b.json()["tripId"]

    base_time = datetime(2026, 11, 10, 14, 0, 0, tzinfo=timezone.utc)

    # 1. Trip A has only 1 chat message by Leader A at t=0
    db_session.add(ChatMessage(
        trip_id=trip_a_id,
        user_id=leader_a_id,
        msg_type="chat",
        body="Trip A planning",
        created_at=base_time,
    ))

    # 2. User B creates an interaction with trip_id=None (global recommendation feedback)
    db_session.add(Interaction(
        user_id=user_b_id,
        trip_id=None,
        venue_id=venue.id,
        destination="Lisbon, Portugal",
        category="attraction",
        liked=True,
        created_at=base_time + timedelta(minutes=1),
    ))

    # 3. User B creates an interaction for Trip B (trip_id=trip_b_id)
    db_session.add(Interaction(
        user_id=user_b_id,
        trip_id=trip_b_id,
        venue_id=venue.id,
        destination="Lisbon, Portugal",
        category="restaurant",
        liked=True,
        created_at=base_time + timedelta(minutes=2),
    ))

    # Leader B posts in Trip B at t=1 min (overlapping with User B)
    db_session.add(ChatMessage(
        trip_id=trip_b_id,
        user_id=leader_b_id,
        msg_type="chat",
        body="Trip B planning start",
        created_at=base_time + timedelta(minutes=1),
    ))

    # 4. Trip B has an itinerary item, and User B casts a vote on Trip B's item
    item_b = client.post(
        f"/api/v1/trips/{trip_b_id}/items",
        headers=leader_b_headers,
        json={"venueId": "v_3393", "dayIndex": 1, "startTime": "14:00", "endTime": "16:00"},
    ).json()
    db_session.add(ItemVote(
        itinerary_item_id=item_b["itemId"],
        user_id=user_b_id,
        choice_venue_id=venue.id,
        cast_at=base_time + timedelta(minutes=3),
    ))
    db_session.commit()

    # Query Trip A analytics:
    # Trip A must NOT count the trip_id=None interaction, Trip B's interaction, or Trip B's vote.
    # Trip A has only Leader A active -> Historical peak MUST be exactly 1!
    res_a = client.get(f"/api/v1/trips/{trip_a_id}/analytics", headers=leader_a_headers)
    assert res_a.status_code == 200
    metrics_a = res_a.json()["sessionMetrics"]
    assert metrics_a["historicalPeakConcurrentPlanners"] == 1

    # Query Trip B analytics:
    # Trip B has Leader B creating item_b (updated_at) and User B with interaction + vote at t+2, t+3 min.
    # Both active in 5-minute window -> Trip B peak is 2!
    res_b_analytics = client.get(f"/api/v1/trips/{trip_b_id}/analytics", headers=leader_b_headers)
    assert res_b_analytics.status_code == 200
    metrics_b = res_b_analytics.json()["sessionMetrics"]
    assert metrics_b["historicalPeakConcurrentPlanners"] == 2

