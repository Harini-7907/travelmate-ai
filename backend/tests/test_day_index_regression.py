"""Regression test suite for itinerary day-index boundary validation (Milestone 8.3.7).

Verifies:
1. Boundary conditions:
   - First valid day (0) accepted.
   - Last valid day (trip_days - 1) accepted.
   - First invalid day (trip_days) rejected with HTTP 400 INVALID_DAY_INDEX.
   - Negative index rejected.
   - Index greater than trip_days rejected with HTTP 400 INVALID_DAY_INDEX.
2. Trip durations:
   - One-day trip: day 0 accepted, day 1 rejected.
   - Two-day trip: days 0, 1 accepted, day 2 rejected.
   - Five-day trip: days 0..4 accepted, day 5 rejected.
   - Inclusive start and end dates calculation.
   - Inverted/invalid trip date range rejected.
3. Operations:
   - Create item on valid vs invalid day.
   - Update item on valid vs invalid day.
   - Move item on valid vs invalid day.
4. Concurrency & RBAC regression:
   - Optimistic concurrency (expectedVersion) intact.
   - RBAC enforcement (Viewer blocked, Planner allowed) intact.
   - Locked item rules intact.
"""

from datetime import date, time
from decimal import Decimal
from typing import Any, Dict, Tuple
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.destination import Destination
from app.models.itinerary import ItineraryItem, LifecycleStage, SplitType
from app.models.trip import Trip, TripStatus
from app.models.user import User
from app.schemas.collaboration import (
    ItineraryItemCreateRequest,
    ItineraryItemMoveRequest,
    ItineraryItemUpdateRequest,
)
from app.services.collaboration_service import (
    _validate_day_index_for_trip,
    create_board_item,
    move_board_item,
    update_board_item,
)
from tests.conftest import TestingSessionLocal


# =============================================================================
# Test Helpers
# =============================================================================

def _register_user(
    client: TestClient, email: str, display_name: str, role: str = "planner"
) -> Tuple[str, str, Dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "displayName": display_name,
            "budgetCeiling": 800.0,
            "dietaryTags": ["vegetarian"],
        },
    )
    assert res.status_code == 201
    body = res.json()
    user_id = body["user"]["id"]
    if role != "planner":
        with TestingSessionLocal() as db:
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


def _seed_venue_and_destination(db: Session, venue_external_id: str = "v_test_reg_01") -> str:
    dest = db.query(Destination).filter(Destination.name == "Lisbon, Portugal").first()
    if not dest:
        dest = Destination(
            slug="lisbon-portugal",
            name="Lisbon, Portugal",
            country="Portugal",
            currency="EUR",
            default_lat=38.7223,
            default_lng=-9.1393,
        )
        db.add(dest)
        db.flush()

    from app.models.destination import Venue
    v = db.query(Venue).filter(Venue.external_id == venue_external_id).first()
    if not v:
        v = Venue(
            destination_id=dest.id,
            destination="Lisbon, Portugal",
            external_id=venue_external_id,
            name="Test Lisbon Venue",
            category="dinner",
            price_per_person=Decimal("25.00"),
            lat=38.7100,
            lng=-9.1400,
            hours_open=time(10, 0),
            hours_close=time(23, 0),
        )
        db.add(v)
        db.commit()
        db.refresh(v)
    return v.id


def _create_trip_via_api(
    client: TestClient,
    leader_headers: Dict[str, str],
    name: str,
    start_date: str,
    end_date: str,
) -> Dict[str, Any]:
    res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": name,
            "destination": "Lisbon, Portugal",
            "startDate": start_date,
            "endDate": end_date,
            "totalBudget": 3000.0,
            "maxParticipants": 10,
        },
    )
    assert res.status_code == 201
    return res.json()


# =============================================================================
# Unit Tests for _validate_day_index_for_trip
# =============================================================================

class DummyTrip:
    def __init__(self, start: date, end: date) -> None:
        self.start_date = start
        self.end_date = end


def test_unit_day_index_validation_one_day_trip() -> None:
    """1-day trip: start 2026-12-01, end 2026-12-01 (trip_days = 1). Valid: 0. Invalid: 1, 2, -1."""
    trip = DummyTrip(date(2026, 12, 1), date(2026, 12, 1))

    # Day 0 is valid
    _validate_day_index_for_trip(trip, 0)

    # Day 1 is the first invalid day (trip_days)
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 1)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"
    assert "dayIndex 1 is outside the trip's valid day range (0 to 0)" in exc_info.value.message

    # Day 2 is invalid
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 2)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"

    # Negative day is invalid
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, -1)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"


def test_unit_day_index_validation_two_day_trip() -> None:
    """2-day trip: start 2026-12-01, end 2026-12-02 (trip_days = 2). Valid: 0, 1. Invalid: 2, 3, -1."""
    trip = DummyTrip(date(2026, 12, 1), date(2026, 12, 2))

    # Days 0 and 1 are valid
    _validate_day_index_for_trip(trip, 0)
    _validate_day_index_for_trip(trip, 1)

    # Day 2 is the first invalid day
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 2)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"
    assert "dayIndex 2 is outside the trip's valid day range (0 to 1)" in exc_info.value.message

    # Day 3 is invalid
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 3)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"


def test_unit_day_index_validation_five_day_trip() -> None:
    """5-day trip: start 2026-12-01, end 2026-12-05 (trip_days = 5). Valid: 0..4. Invalid: 5, 6, -1."""
    trip = DummyTrip(date(2026, 12, 1), date(2026, 12, 5))

    # Days 0, 1, 2, 3, 4 are all valid
    for d in range(5):
        _validate_day_index_for_trip(trip, d)

    # Day 5 is the confirmed defect boundary (previously allowed, now strictly rejected)
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 5)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"
    assert "dayIndex 5 is outside the trip's valid day range (0 to 4)" in exc_info.value.message

    # Day 6 is invalid
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 6)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"

    # Negative day is invalid
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, -1)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"


def test_unit_day_index_validation_invalid_date_range() -> None:
    """Trip with end_date < start_date (trip_days <= 0): all indices rejected."""
    trip = DummyTrip(date(2026, 12, 5), date(2026, 12, 1))
    with pytest.raises(AppException) as exc_info:
        _validate_day_index_for_trip(trip, 0)
    assert exc_info.value.error_code == "INVALID_DAY_INDEX"


# =============================================================================
# API End-to-End Tests for Day-Index Boundaries and Operations
# =============================================================================

def test_api_five_day_trip_boundary_matrix(client: TestClient, db_session: Session) -> None:
    """Verify full boundary matrix on a 5-day trip:

    - dayIndex 0 (first valid): 201 Created
    - dayIndex 4 (last valid): 201 Created
    - dayIndex 5 (first invalid): 400 Bad Request (INVALID_DAY_INDEX)
    - dayIndex 6 (beyond): 400 Bad Request (INVALID_DAY_INDEX)
    - dayIndex -1: 422 Unprocessable Entity (Pydantic ge=0 constraint)
    """
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_5day")
    _, _, leader_headers = _register_user(client, "leader_5day@travelmate.ai", "Leader 5Day", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "5-Day Lisbon Trip", "2026-12-01", "2026-12-05"
    )
    trip_id = trip["tripId"]

    # 1. Day 0 (first valid)
    res_0 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "09:00",
            "endTime": "11:00",
        },
    )
    assert res_0.status_code == 201
    assert res_0.json()["dayIndex"] == 0

    # 2. Day 4 (last valid day = 5 - 1)
    res_4 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 4,
            "startTime": "14:00",
            "endTime": "16:00",
        },
    )
    assert res_4.status_code == 201
    assert res_4.json()["dayIndex"] == 4

    # 3. Day 5 (first invalid day: previously allowed, now rejected)
    res_5 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 5,
            "startTime": "17:00",
            "endTime": "19:00",
        },
    )
    assert res_5.status_code == 400
    err_5 = res_5.json()["error"]
    assert err_5["code"] == "INVALID_DAY_INDEX"
    assert "0 to 4" in err_5["message"]

    # 4. Day 6 (invalid day)
    res_6 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 6,
            "startTime": "19:00",
            "endTime": "21:00",
        },
    )
    assert res_6.status_code == 400
    err_6 = res_6.json()["error"]
    assert err_6["code"] == "INVALID_DAY_INDEX"
    assert "0 to 4" in err_6["message"]

    # 5. Day -1 (negative index rejected by schema validator)
    res_neg = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": -1,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert res_neg.status_code == 422


def test_api_one_day_trip_boundaries(client: TestClient, db_session: Session) -> None:
    """Verify 1-day trip (start_date == end_date, trip_days = 1):

    - dayIndex 0: 201 Created
    - dayIndex 1: 400 Bad Request (INVALID_DAY_INDEX)
    - dayIndex 2: 400 Bad Request (INVALID_DAY_INDEX)
    """
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_1day")
    _, _, leader_headers = _register_user(client, "leader_1day@travelmate.ai", "Leader 1Day", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "1-Day Lisbon Excursion", "2026-12-01", "2026-12-01"
    )
    trip_id = trip["tripId"]

    # Day 0: Valid
    res_0 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert res_0.status_code == 201
    assert res_0.json()["dayIndex"] == 0

    # Day 1: Invalid (first invalid day for 1-day trip)
    res_1 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 1,
            "startTime": "14:00",
            "endTime": "16:00",
        },
    )
    assert res_1.status_code == 400
    err_1 = res_1.json()["error"]
    assert err_1["code"] == "INVALID_DAY_INDEX"
    assert "0 to 0" in err_1["message"]


def test_api_two_day_trip_boundaries(client: TestClient, db_session: Session) -> None:
    """Verify 2-day trip (trip_days = 2):

    - dayIndex 0: 201 Created
    - dayIndex 1: 201 Created
    - dayIndex 2: 400 Bad Request (INVALID_DAY_INDEX)
    """
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_2day")
    _, _, leader_headers = _register_user(client, "leader_2day@travelmate.ai", "Leader 2Day", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "2-Day Weekend Lisbon", "2026-12-01", "2026-12-02"
    )
    trip_id = trip["tripId"]

    res_0 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert res_0.status_code == 201

    res_1 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 1,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert res_1.status_code == 201

    res_2 = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 2,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert res_2.status_code == 400
    assert res_2.json()["error"]["code"] == "INVALID_DAY_INDEX"
    assert "0 to 1" in res_2.json()["error"]["message"]


# =============================================================================
# Operation Tests: Update & Move Day Validation
# =============================================================================

def test_api_update_and_move_day_index_boundaries(
    client: TestClient, db_session: Session
) -> None:
    """Verify update and move endpoints enforce identical boundary conditions.

    Trip: 3-day trip (2026-12-01 to 2026-12-03, trip_days = 3, valid: 0, 1, 2).
    - Create on day 0.
    - Update to day 1 -> 200 OK.
    - Update to day 3 (invalid) -> 400 Bad Request, state preserved.
    - Move to day 2 (valid) -> 200 OK.
    - Move to day 3 (invalid) -> 400 Bad Request, state preserved.
    - Move to day 5 (invalid) -> 400 Bad Request.
    """
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_ops")
    _, _, leader_headers = _register_user(client, "leader_ops@travelmate.ai", "Leader Ops", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "3-Day Operations Trip", "2026-12-01", "2026-12-03"
    )
    trip_id = trip["tripId"]

    # Create item on day 0 (version 1)
    create_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert create_res.status_code == 201
    item = create_res.json()
    item_id = item["id"]
    version = item["positionVersion"]
    assert item["dayIndex"] == 0
    assert version == 1

    # Update item to day 1 (valid) -> version becomes 2
    update_res_valid = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}",
        headers=leader_headers,
        json={
            "expectedVersion": version,
            "dayIndex": 1,
        },
    )
    assert update_res_valid.status_code == 200
    updated_item = update_res_valid.json()
    assert updated_item["dayIndex"] == 1
    assert updated_item["positionVersion"] == 2
    version = 2

    # Update item to day 3 (invalid: trip_days = 3) -> 400 INVALID_DAY_INDEX
    update_res_invalid = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}",
        headers=leader_headers,
        json={
            "expectedVersion": version,
            "dayIndex": 3,
        },
    )
    assert update_res_invalid.status_code == 400
    err = update_res_invalid.json()["error"]
    assert err["code"] == "INVALID_DAY_INDEX"
    assert "0 to 2" in err["message"]

    # Verify item is untouched in DB (still dayIndex 1, positionVersion 2)
    with TestingSessionLocal() as db:
        db_item = db.get(ItineraryItem, item_id)
        assert db_item is not None
        assert db_item.day_index == 1
        assert db_item.position_version == 2

    # Move item to day 2 (valid: last valid day) -> version becomes 3
    move_res_valid = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": version,
            "dayIndex": 2,
            "startTime": "14:00",
            "endTime": "16:00",
        },
    )
    assert move_res_valid.status_code == 200
    moved_item = move_res_valid.json()
    assert moved_item["dayIndex"] == 2
    assert moved_item["positionVersion"] == 3
    version = 3

    # Move item to day 3 (invalid) -> 400 INVALID_DAY_INDEX
    move_res_invalid = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": version,
            "dayIndex": 3,
            "startTime": "16:00",
            "endTime": "18:00",
        },
    )
    assert move_res_invalid.status_code == 400
    assert move_res_invalid.json()["error"]["code"] == "INVALID_DAY_INDEX"

    # Move item to day 4 (invalid) -> 400 INVALID_DAY_INDEX
    move_res_invalid_4 = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": version,
            "dayIndex": 4,
            "startTime": "16:00",
            "endTime": "18:00",
        },
    )
    assert move_res_invalid_4.status_code == 400
    assert move_res_invalid_4.json()["error"]["code"] == "INVALID_DAY_INDEX"

    # Verify item in DB is still dayIndex 2, positionVersion 3
    with TestingSessionLocal() as db:
        db_item = db.get(ItineraryItem, item_id)
        assert db_item is not None
        assert db_item.day_index == 2
        assert db_item.position_version == 3


# =============================================================================
# Concurrency, RBAC & Lock Regression Tests
# =============================================================================

def test_concurrency_expected_version_remains_enforced(
    client: TestClient, db_session: Session
) -> None:
    """Verify that optimistic concurrency conflict (HTTP 409) is preserved."""
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_occ")
    _, _, leader_headers = _register_user(client, "leader_occ@travelmate.ai", "Leader OCC", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "OCC Concurrency Trip", "2026-12-01", "2026-12-04"
    )
    trip_id = trip["tripId"]

    create_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert create_res.status_code == 201
    item_id = create_res.json()["id"]

    # Attempt update with wrong expectedVersion (e.g. 99 instead of 1)
    stale_update = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}",
        headers=leader_headers,
        json={
            "expectedVersion": 99,
            "dayIndex": 1,
        },
    )
    assert stale_update.status_code == 409
    assert stale_update.json()["error"]["code"] == "STALE_ITEM_VERSION"

    # Attempt move with wrong expectedVersion
    stale_move = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": 99,
            "dayIndex": 1,
            "startTime": "14:00",
            "endTime": "16:00",
        },
    )
    assert stale_move.status_code == 409
    assert stale_move.json()["error"]["code"] == "STALE_ITEM_VERSION"


def test_rbac_restrictions_on_itinerary_operations(
    client: TestClient, db_session: Session
) -> None:
    """Verify Viewer cannot create/update/move items (HTTP 403), while Planner can."""
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_rbac")
    _, _, leader_headers = _register_user(client, "leader_rbac@travelmate.ai", "Leader RBAC", "leader")
    planner_id, _, planner_headers = _register_user(client, "planner_rbac@travelmate.ai", "Planner RBAC", "planner")
    viewer_id, _, viewer_headers = _register_user(client, "viewer_rbac@travelmate.ai", "Viewer RBAC", "viewer")

    trip = _create_trip_via_api(
        client, leader_headers, "RBAC Trip", "2026-12-01", "2026-12-05"
    )
    trip_id = trip["tripId"]

    # Planner joins via invite code
    join_planner = client.post(
        "/api/v1/invitations/join",
        headers=planner_headers,
        json={"inviteCode": trip["inviteCode"]},
    )
    assert join_planner.status_code == 200

    # Viewer invitation created by Leader
    viewer_inv = client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=leader_headers,
        json={"assignedRole": "viewer"},
    ).json()
    join_viewer = client.post(
        "/api/v1/invitations/join",
        headers=viewer_headers,
        json={"inviteCode": viewer_inv["code"]},
    )
    assert join_viewer.status_code == 200

    # 1. Viewer cannot create item (HTTP 403)
    viewer_create = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=viewer_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert viewer_create.status_code == 403
    assert viewer_create.json()["error"]["code"] in ("INSUFFICIENT_ROOM_PERMISSIONS", "INSUFFICIENT_PERMISSIONS")

    # 2. Planner CAN create item (HTTP 201)
    planner_create = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=planner_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert planner_create.status_code == 201
    item_id = planner_create.json()["id"]

    # 3. Viewer cannot update or move item (HTTP 403)
    viewer_update = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}",
        headers=viewer_headers,
        json={"expectedVersion": 1, "dayIndex": 1},
    )
    assert viewer_update.status_code == 403
    assert viewer_update.json()["error"]["code"] in ("INSUFFICIENT_ROOM_PERMISSIONS", "INSUFFICIENT_PERMISSIONS")

    viewer_move = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=viewer_headers,
        json={
            "expectedVersion": 1,
            "dayIndex": 1,
            "startTime": "14:00",
            "endTime": "16:00",
        },
    )
    assert viewer_move.status_code == 403
    assert viewer_move.json()["error"]["code"] in ("INSUFFICIENT_ROOM_PERMISSIONS", "INSUFFICIENT_PERMISSIONS")


def test_locked_item_rules_and_invalid_day_boundary(
    client: TestClient, db_session: Session
) -> None:
    """Verify locked items cannot be moved without Leader override, and even with override, invalid days are rejected."""
    venue_id = _seed_venue_and_destination(db_session, "v_test_reg_lock")
    _, _, leader_headers = _register_user(client, "leader_lock@travelmate.ai", "Leader Lock", "leader")

    trip = _create_trip_via_api(
        client, leader_headers, "Locked Item Trip", "2026-12-01", "2026-12-03"
    )
    trip_id = trip["tripId"]

    create_res = client.post(
        f"/api/v1/trips/{trip_id}/items",
        headers=leader_headers,
        json={
            "venueId": venue_id,
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        },
    )
    assert create_res.status_code == 201
    item_id = create_res.json()["id"]

    # Lock the item via API (increments version from 1 to 2)
    lock_res = client.post(
        f"/api/v1/trips/{trip_id}/items/{item_id}/lock",
        headers=leader_headers,
        json={"locked": True},
    )
    assert lock_res.status_code == 200
    lock_version = lock_res.json()["positionVersion"]
    assert lock_version == 2

    # Moving locked item without overrideLock fails with HTTP 409 ITEM_LOCKED
    move_locked = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": lock_version,
            "dayIndex": 1,
            "startTime": "14:00",
            "endTime": "16:00",
            "overrideLock": False,
        },
    )
    assert move_locked.status_code == 409
    assert move_locked.json()["error"]["code"] == "ITEM_LOCKED"

    # Moving locked item with overrideLock to INVALID day (dayIndex 3 on 3-day trip) fails with 400 INVALID_DAY_INDEX
    move_locked_invalid_day = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": lock_version,
            "dayIndex": 3,
            "startTime": "14:00",
            "endTime": "16:00",
            "overrideLock": True,
        },
    )
    assert move_locked_invalid_day.status_code == 400
    assert move_locked_invalid_day.json()["error"]["code"] == "INVALID_DAY_INDEX"

    # Moving locked item with overrideLock to VALID day (dayIndex 1) succeeds
    move_locked_valid = client.patch(
        f"/api/v1/trips/{trip_id}/items/{item_id}/move",
        headers=leader_headers,
        json={
            "expectedVersion": lock_version,
            "dayIndex": 1,
            "startTime": "14:00",
            "endTime": "16:00",
            "overrideLock": True,
        },
    )
    assert move_locked_valid.status_code == 200
    assert move_locked_valid.json()["dayIndex"] == 1
    assert move_locked_valid.json()["positionVersion"] == 3
