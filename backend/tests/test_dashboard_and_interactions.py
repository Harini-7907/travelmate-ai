from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.rag import seed_lisbon_destination
from app.models.collaboration import Interaction
from app.models.enums import TripStatus
from app.models.trip import Trip


def _register_user(
    client: TestClient,
    email: str,
    display_name: str,
    role: str = "planner",
    budget_ceiling: float = 500.0,
    dietary_tags: list = None,
) -> Tuple[str, str, Dict[str, str]]:
    payload = {
        "email": email,
        "password": "StrongPassword!2026",
        "displayName": display_name,
        "role": role,
        "budgetCeiling": budget_ceiling,
    }
    if dietary_tags is not None:
        payload["dietaryTags"] = dietary_tags
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201
    body = res.json()
    token = body["accessToken"]
    return body["user"]["id"], token, {"Authorization": f"Bearer {token}"}


def test_record_interaction_with_venue_id_success(client: TestClient, db_session: Session) -> None:
    seed_lisbon_destination(db_session)
    user_id, token, headers = _register_user(client, "user_venue@travelmate.ai", "Venue Explorer")

    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "venueId": "v_3391",
            "liked": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()

    assert data["userId"] == user_id
    assert data["venueId"] == "v_3391"
    assert data["destination"] == "Lisbon, Portugal"
    assert data["category"] == "dinner"
    assert data["liked"] is True
    assert data["coTraveledWith"] == []
    assert "createdAt" in data

    # Verify database persistence
    db_record = db_session.scalar(select(Interaction).where(Interaction.id == data["id"]))
    assert db_record is not None
    assert db_record.user_id == user_id
    assert db_record.liked is True


def test_record_interaction_with_destination_and_category_success(
    client: TestClient, db_session: Session
) -> None:
    user_id, token, headers = _register_user(client, "user_cat@travelmate.ai", "Category Explorer")

    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "destination": "Porto, Portugal",
            "category": "Wine Tasting",
            "liked": False,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()

    assert data["userId"] == user_id
    assert data["venueId"] is None
    assert data["destination"] == "Porto, Portugal"
    assert data["category"] == "wine tasting"
    assert data["liked"] is False


def test_record_interaction_unauthenticated_fails(client: TestClient) -> None:
    res = client.post(
        "/api/v1/interactions",
        json={"destination": "Lisbon", "category": "Food"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "MISSING_TOKEN"


def test_record_interaction_spoofed_user_id_rejected(client: TestClient) -> None:
    user_a_id, _, headers_a = _register_user(client, "user_a@travelmate.ai", "User A")
    user_b_id, _, _ = _register_user(client, "user_b@travelmate.ai", "User B")

    # User A sends request attempting to log interaction under User B's ID
    res = client.post(
        "/api/v1/interactions",
        headers=headers_a,
        json={
            "userId": user_b_id,
            "destination": "Lisbon, Portugal",
            "category": "nightlife",
            "liked": True,
        },
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "USER_IDENTITY_MISMATCH"


def test_record_interaction_invalid_venue_rejected(client: TestClient, db_session: Session) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers = _register_user(client, "user_bad_v@travelmate.ai", "Bad Venue User")

    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "venueId": "nonexistent-imaginary-venue-12345",
            "liked": True,
        },
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "VENUE_NOT_FOUND"


def test_record_interaction_missing_metadata_rejected(client: TestClient) -> None:
    _, _, headers = _register_user(client, "user_missing_meta@travelmate.ai", "Missing Meta")

    # Neither venueId nor category provided
    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon, Portugal"},
    )
    assert res.status_code == 422


def test_record_interaction_co_traveled_without_trip_rejected(client: TestClient) -> None:
    _, _, headers = _register_user(client, "user_co_no_trip@travelmate.ai", "Co Traveler No Trip")

    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "destination": "Lisbon, Portugal",
            "category": "museums",
            "liked": True,
            "coTraveledWith": ["some-user-id"],
        },
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "TRIP_REQUIRED_FOR_CO_TRAVELERS"


def test_record_interaction_invalid_co_traveler_rejected(
    client: TestClient, db_session: Session
) -> None:
    leader_id, _, headers = _register_user(client, "user_co_trav@travelmate.ai", "Co Traveler Test")

    trip_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Co Traveler Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 500.0,
            "maxParticipants": 5,
        },
    )
    trip_id = trip_res.json()["tripId"]

    res = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "tripId": trip_id,
            "destination": "Lisbon, Portugal",
            "category": "museums",
            "liked": True,
            "coTraveledWith": ["nonexistent-user-uuid-9999"],
        },
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_CO_TRAVELER"


def test_record_interaction_self_and_duplicate_co_travelers(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    leader_id, _, leader_headers = _register_user(client, "self_dup_l@travelmate.ai", "Self Dup Leader")
    member_id, _, member_headers = _register_user(client, "self_dup_m@travelmate.ai", "Self Dup Member")

    trip_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Self Dup Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 500.0,
            "maxParticipants": 5,
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["tripId"]
    invite_code = trip_res.json()["inviteCode"]

    client.post("/api/v1/invitations/join", headers=member_headers, json={"inviteCode": invite_code})

    # Member logs interaction including self (member_id) twice and leader_id twice
    res = client.post(
        "/api/v1/interactions",
        headers=member_headers,
        json={
            "tripId": trip_id,
            "venueId": "v_3391",
            "liked": True,
            "coTraveledWith": [member_id, leader_id, leader_id, member_id],
        },
    )
    assert res.status_code == 201
    data = res.json()
    # Self-reference must be stripped and duplicates removed deterministically
    assert data["coTraveledWith"] == [leader_id]


def test_record_interaction_venue_trip_destination_mismatch_and_match(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    leader_id, _, leader_headers = _register_user(client, "mismatch_l@travelmate.ai", "Mismatch Leader")

    # Porto trip
    porto_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Porto Trip",
            "destination": "Porto, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 500.0,
            "maxParticipants": 5,
        },
    )
    porto_id = porto_res.json()["tripId"]

    # Lisbon trip
    lisbon_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Lisbon Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 500.0,
            "maxParticipants": 5,
        },
    )
    lisbon_id = lisbon_res.json()["tripId"]

    # 1. Negative test: Venue v_3391 is in Lisbon; trying to log against Porto trip must fail
    res_bad = client.post(
        "/api/v1/interactions",
        headers=leader_headers,
        json={
            "tripId": porto_id,
            "venueId": "v_3391",
            "liked": True,
        },
    )
    assert res_bad.status_code == 400
    assert res_bad.json()["error"]["code"] == "VENUE_DESTINATION_MISMATCH"

    # 2. Positive test: Venue v_3391 with Lisbon trip succeeds
    res_good = client.post(
        "/api/v1/interactions",
        headers=leader_headers,
        json={
            "tripId": lisbon_id,
            "venueId": "v_3391",
            "liked": True,
        },
    )
    assert res_good.status_code == 201
    assert res_good.json()["venueId"] == "v_3391"
    assert res_good.json()["tripId"] == lisbon_id


def test_record_interaction_category_integrity_and_mismatch_rejected(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers = _register_user(client, "cat_integ@travelmate.ai", "Category Integrity")

    # Venue v_3391 has category "dinner"
    # 1. Negative: mismatched category supplied with venueId
    res_bad = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "venueId": "v_3391",
            "category": "nightlife",
            "liked": True,
        },
    )
    assert res_bad.status_code == 400
    assert res_bad.json()["error"]["code"] == "CATEGORY_VENUE_MISMATCH"

    # 2. Positive: matching category supplied with venueId
    res_good = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "venueId": "v_3391",
            "category": "dinner",
            "liked": True,
        },
    )
    assert res_good.status_code == 201
    assert res_good.json()["category"] == "dinner"

    # 3. Positive: category derived automatically from venue record when omitted
    res_auto = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={
            "venueId": "v_3391",
            "liked": True,
        },
    )
    assert res_auto.status_code == 201
    assert res_auto.json()["category"] == "dinner"


def test_record_interaction_trip_authorization_and_cross_trip_isolation(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    leader_id, _, leader_headers = _register_user(client, "leader_iso@travelmate.ai", "Leader Iso")
    member_id, _, member_headers = _register_user(client, "member_iso@travelmate.ai", "Member Iso")
    outsider_id, _, outsider_headers = _register_user(
        client, "outsider_iso@travelmate.ai", "Outsider Iso"
    )

    # Leader creates a trip
    trip_res = client.post(
        "/api/v1/trips",
        headers=leader_headers,
        json={
            "name": "Lisbon Isolation Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 600.0,
            "maxParticipants": 5,
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["tripId"]
    invite_code = trip_res.json()["inviteCode"]

    # Member joins trip
    join_res = client.post(
        "/api/v1/invitations/join",
        headers=member_headers,
        json={"inviteCode": invite_code},
    )
    assert join_res.status_code == 200

    # 1. Outsider cannot record interaction referencing this trip
    outsider_res = client.post(
        "/api/v1/interactions",
        headers=outsider_headers,
        json={
            "tripId": trip_id,
            "venueId": "v_3391",
            "liked": True,
        },
    )
    assert outsider_res.status_code == 403
    assert outsider_res.json()["error"]["code"] == "NOT_A_TRIP_MEMBER"

    # 2. Member cannot claim an outsider as a co-traveler for this trip
    bad_co_res = client.post(
        "/api/v1/interactions",
        headers=member_headers,
        json={
            "tripId": trip_id,
            "venueId": "v_3391",
            "liked": True,
            "coTraveledWith": [outsider_id],
        },
    )
    assert bad_co_res.status_code == 400
    assert bad_co_res.json()["error"]["code"] == "INVALID_CO_TRAVELER"

    # 3. Member successfully records interaction with valid co-traveler (Leader)
    good_res = client.post(
        "/api/v1/interactions",
        headers=member_headers,
        json={
            "tripId": trip_id,
            "venueId": "v_3391",
            "liked": True,
            "coTraveledWith": [leader_id],
        },
    )
    assert good_res.status_code == 201
    assert good_res.json()["tripId"] == trip_id
    assert good_res.json()["coTraveledWith"] == [leader_id]


def test_user_preference_profile_zero_interactions(client: TestClient) -> None:
    user_id, token, headers = _register_user(
        client,
        "clean_user@travelmate.ai",
        "Clean User",
        role="planner",
        budget_ceiling=420.0,
        dietary_tags=["halal", "gluten-free"],
    )

    res = client.get("/api/v1/users/me/preferences", headers=headers)
    assert res.status_code == 200
    profile = res.json()

    assert profile["userId"] == user_id
    assert profile["displayName"] == "Clean User"
    assert profile["email"] == "clean_user@travelmate.ai"
    assert profile["role"] == "planner"
    assert Decimal(str(profile["budgetCeiling"])) == Decimal("420.00")
    assert profile["currency"] == "EUR"
    assert set(profile["dietaryTags"]) == {"halal", "gluten-free"}
    assert profile["favoredCategories"] == []
    assert profile["dislikedCategories"] == []
    assert profile["categoryAffinities"] == []
    assert profile["totalInteractions"] == 0
    assert profile["positiveInteractions"] == 0
    assert profile["negativeInteractions"] == 0


def test_preference_profile_deterministic_aggregation_and_tie_breaking(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    user_id, token, headers = _register_user(
        client,
        "affinity_user@travelmate.ai",
        "Affinity Master",
        budget_ceiling=300.0,
        dietary_tags=["vegetarian"],
    )

    # 3 likes for "cultural & historic" (net = 3, pos = 3)
    for _ in range(3):
        client.post(
            "/api/v1/interactions",
            headers=headers,
            json={"destination": "Lisbon", "category": "cultural & historic", "liked": True},
        )

    # 2 likes, 1 dislike for "cafes & bakeries" (net = 1, pos = 2, neg = 1)
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "cafes & bakeries", "liked": True},
    )
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "cafes & bakeries", "liked": True},
    )
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "cafes & bakeries", "liked": False},
    )

    # 1 like for "viewpoints & scenic" (net = 1, pos = 1, neg = 0)
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "viewpoints & scenic", "liked": True},
    )

    # 2 dislikes for "nightlife" (net = -2, pos = 0, neg = 2)
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "nightlife", "liked": False},
    )
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "nightlife", "liked": False},
    )

    # 1 dislike for "shopping & markets" (net = -1, pos = 0, neg = 1)
    client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"destination": "Lisbon", "category": "shopping & markets", "liked": False},
    )

    res = client.get("/api/v1/users/me/preferences", headers=headers)
    assert res.status_code == 200
    p = res.json()

    assert p["totalInteractions"] == 10
    assert p["positiveInteractions"] == 6
    assert p["negativeInteractions"] == 4

    # Deterministic tie-breaking verification:
    # "cultural & historic" (net=3) > "cafes & bakeries" (net=1, pos=2) > "viewpoints & scenic" (net=1, pos=1)
    assert p["favoredCategories"] == [
        "cultural & historic",
        "cafes & bakeries",
        "viewpoints & scenic",
    ]

    # Disliked: "nightlife" (net=-2) < "shopping & markets" (net=-1)
    assert p["dislikedCategories"] == [
        "nightlife",
        "shopping & markets",
    ]

    # Verify category affinities details
    affinities_map = {a["category"]: a for a in p["categoryAffinities"]}
    assert affinities_map["cultural & historic"]["netScore"] == 3
    assert affinities_map["cultural & historic"]["positiveCount"] == 3
    assert affinities_map["cultural & historic"]["negativeCount"] == 0

    assert affinities_map["cafes & bakeries"]["netScore"] == 1
    assert affinities_map["cafes & bakeries"]["positiveCount"] == 2
    assert affinities_map["cafes & bakeries"]["negativeCount"] == 1

    assert affinities_map["nightlife"]["netScore"] == -2
    assert affinities_map["nightlife"]["positiveCount"] == 0
    assert affinities_map["nightlife"]["negativeCount"] == 2


def test_dashboard_trip_classification_active_past_finalized(
    client: TestClient, db_session: Session
) -> None:
    leader_id, token, headers = _register_user(
        client, "dash_leader@travelmate.ai", "Dashboard Leader"
    )

    now = datetime.now(timezone.utc).date()

    # 1. Active trip: drafting / live with future end date
    trip1_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Active Trip Lisbon",
            "destination": "Lisbon, Portugal",
            "startDate": str(now),
            "endDate": str(now + timedelta(days=5)),
            "totalBudget": 500.0,
            "maxParticipants": 4,
        },
    )
    assert trip1_res.status_code == 201
    trip1_id = trip1_res.json()["tripId"]

    # 2. Expired trip: end date in the past, but status NOT finalized
    # (PRD explicitly states: do not assume expired trip is necessarily finalized)
    trip2_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Past Unfinalized Trip",
            "destination": "Lisbon, Portugal",
            "startDate": str(now - timedelta(days=10)),
            "endDate": str(now - timedelta(days=2)),
            "totalBudget": 400.0,
            "maxParticipants": 4,
        },
    )
    assert trip2_res.status_code == 201
    trip2_id = trip2_res.json()["tripId"]

    # 3. Finalized trip
    trip3_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Finalized Trip",
            "destination": "Lisbon, Portugal",
            "startDate": str(now + timedelta(days=1)),
            "endDate": str(now + timedelta(days=6)),
            "totalBudget": 800.0,
            "maxParticipants": 4,
        },
    )
    assert trip3_res.status_code == 201
    trip3_id = trip3_res.json()["tripId"]

    # Mark trip3 as finalized in db
    t3 = db_session.get(Trip, trip3_id)
    assert t3 is not None
    t3.status = TripStatus.FINALIZED.value
    db_session.commit()

    # Fetch complete dashboard
    dash_res = client.get("/api/v1/users/me/dashboard", headers=headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()

    # Check summary counts
    assert dash["summary"]["totalTrips"] == 3
    assert dash["summary"]["activeTripCount"] == 1
    assert dash["summary"]["pastTripCount"] == 1
    assert dash["summary"]["finalizedTripCount"] == 1

    # Verify active trips
    assert len(dash["activeTrips"]) == 1
    active = dash["activeTrips"][0]
    assert active["tripId"] == trip1_id
    assert active["canRejoin"] is True
    assert active["rejoinWsUrl"] == f"/api/v1/ws/trips/{trip1_id}"
    assert active["inviteCode"] is not None
    assert active["isLeader"] is True

    # Verify past trips
    assert len(dash["pastTrips"]) == 1
    past = dash["pastTrips"][0]
    assert past["tripId"] == trip2_id
    assert past["canRejoin"] is False
    assert past["rejoinWsUrl"] is None
    assert past["inviteCode"] is None

    # Verify finalized trips
    assert len(dash["finalizedTrips"]) == 1
    fin = dash["finalizedTrips"][0]
    assert fin["tripId"] == trip3_id
    assert fin["canRejoin"] is False
    assert fin["rejoinWsUrl"] is None
    assert fin["inviteCode"] is None

    # Quick rejoin list contains only active trips
    assert len(dash["quickRejoinTrips"]) == 1
    assert dash["quickRejoinTrips"][0]["tripId"] == trip1_id


def test_dashboard_privacy_isolation_between_users(
    client: TestClient, db_session: Session
) -> None:
    user_a_id, _, headers_a = _register_user(client, "private_a@travelmate.ai", "Private A")
    user_b_id, _, headers_b = _register_user(client, "private_b@travelmate.ai", "Private B")

    # User A creates a trip
    trip_res = client.post(
        "/api/v1/trips",
        headers=headers_a,
        json={
            "name": "User A Private Trip",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-11-20",
            "endDate": "2026-11-25",
            "totalBudget": 500.0,
            "maxParticipants": 4,
        },
    )
    assert trip_res.status_code == 201

    # User A logs an interaction
    client.post(
        "/api/v1/interactions",
        headers=headers_a,
        json={"destination": "Lisbon", "category": "surfing", "liked": True},
    )

    # User B logs a different interaction
    client.post(
        "/api/v1/interactions",
        headers=headers_b,
        json={"destination": "Porto", "category": "architecture", "liked": True},
    )

    # Check User A's dashboard
    res_a = client.get("/api/v1/users/me/dashboard", headers=headers_a)
    dash_a = res_a.json()
    assert dash_a["summary"]["totalTrips"] == 1
    assert dash_a["user"]["favoredCategories"] == ["surfing"]
    assert dash_a["user"]["totalInteractions"] == 1

    # Check User B's dashboard: zero trips of User A leaked, preferences isolated
    res_b = client.get("/api/v1/users/me/dashboard", headers=headers_b)
    dash_b = res_b.json()
    assert dash_b["summary"]["totalTrips"] == 0
    assert dash_b["summary"]["activeTripCount"] == 0
    assert dash_b["user"]["favoredCategories"] == ["architecture"]
    assert dash_b["user"]["totalInteractions"] == 1
    assert dash_b["activeTrips"] == []
    assert dash_b["quickRejoinTrips"] == []


def test_dashboard_quick_rejoin_revoked_and_expired_invitation(
    client: TestClient, db_session: Session
) -> None:
    leader_id, _, headers = _register_user(client, "rejoin_sec@travelmate.ai", "Rejoin Sec")
    now = datetime.now(timezone.utc).date()

    trip_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Rejoin Security Trip",
            "destination": "Lisbon, Portugal",
            "startDate": str(now),
            "endDate": str(now + timedelta(days=4)),
            "totalBudget": 500.0,
            "maxParticipants": 4,
        },
    )
    trip_id = trip_res.json()["tripId"]
    code = trip_res.json()["inviteCode"]

    # 1. Normal active trip exposes inviteCode and canRejoin=True
    dash1 = client.get("/api/v1/users/me/dashboard", headers=headers).json()
    assert dash1["activeTrips"][0]["canRejoin"] is True
    assert dash1["activeTrips"][0]["inviteCode"] == code

    # 2. Register an outsider
    outsider_id, _, outsider_headers = _register_user(
        client, "outsider_rejoin@travelmate.ai", "Outsider Rejoin"
    )

    # 3. Revoke the invitation in the database
    from app.models.trip import Invitation

    inv = db_session.scalar(select(Invitation).where(Invitation.token == code))
    assert inv is not None
    inv.status = "revoked"
    db_session.commit()

    # Now inviteCode must NOT be exposed on dashboard, but canRejoin remains True
    dash2 = client.get("/api/v1/users/me/dashboard", headers=headers).json()
    assert dash2["activeTrips"][0]["canRejoin"] is True
    assert dash2["activeTrips"][0]["inviteCode"] is None

    # Outsider cannot join using revoked code
    join_revoked = client.post(
        "/api/v1/invitations/join",
        headers=outsider_headers,
        json={"inviteCode": code},
    )
    assert join_revoked.status_code == 400
    assert join_revoked.json()["error"]["code"] == "INVITATION_REVOKED"

    # Authorized member can still obtain a fresh single-use WebSocket ticket
    ticket_res = client.post(f"/api/v1/trips/{trip_id}/ws-ticket", headers=headers)
    assert ticket_res.status_code == 201
    assert "ticket" in ticket_res.json()
    assert ticket_res.json()["wsUrl"].startswith(f"/api/v1/ws/trips/{trip_id}?ticket=")

    # 4. Expired invitation: inviteCode must NOT be exposed
    inv.status = "expired"
    db_session.commit()
    dash3 = client.get("/api/v1/users/me/dashboard", headers=headers).json()
    assert dash3["activeTrips"][0]["canRejoin"] is True
    assert dash3["activeTrips"][0]["inviteCode"] is None

    # Outsider cannot join using expired code
    join_expired = client.post(
        "/api/v1/invitations/join",
        headers=outsider_headers,
        json={"inviteCode": code},
    )
    assert join_expired.status_code == 400
    assert join_expired.json()["error"]["code"] == "INVITATION_EXPIRED"

    # Authorized member still successfully obtains a ticket
    ticket_res2 = client.post(f"/api/v1/trips/{trip_id}/ws-ticket", headers=headers)
    assert ticket_res2.status_code == 201


def test_dashboard_quick_rejoin_locked_trip_hides_invitation(
    client: TestClient, db_session: Session
) -> None:
    leader_id, _, headers = _register_user(client, "locked_trip_u@travelmate.ai", "Locked User")
    outsider_id, _, outsider_headers = _register_user(
        client, "locked_outsider@travelmate.ai", "Locked Outsider"
    )
    now = datetime.now(timezone.utc).date()

    trip_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Locked Trip",
            "destination": "Lisbon, Portugal",
            "startDate": str(now),
            "endDate": str(now + timedelta(days=4)),
            "totalBudget": 500.0,
            "maxParticipants": 4,
        },
    )
    trip_id = trip_res.json()["tripId"]
    code = trip_res.json()["inviteCode"]

    # Lock the trip
    t = db_session.get(Trip, trip_id)
    assert t is not None
    t.is_locked = True
    db_session.commit()

    # Dashboard exposes canRejoin=True for members, but inviteCode is None
    dash = client.get("/api/v1/users/me/dashboard", headers=headers).json()
    assert dash["activeTrips"][0]["canRejoin"] is True
    assert dash["activeTrips"][0]["inviteCode"] is None

    # Outsider cannot join locked trip
    join_locked = client.post(
        "/api/v1/invitations/join",
        headers=outsider_headers,
        json={"inviteCode": code},
    )
    assert join_locked.status_code == 409
    assert join_locked.json()["error"]["code"] == "TRIP_CLOSED_OR_LOCKED"

    # Outsider cannot obtain a ticket
    bad_ticket = client.post(f"/api/v1/trips/{trip_id}/ws-ticket", headers=outsider_headers)
    assert bad_ticket.status_code == 403
    assert bad_ticket.json()["error"]["code"] == "NOT_TRIP_PARTICIPANT"

    # Authorized member can still obtain ticket and reconnect
    good_ticket = client.post(f"/api/v1/trips/{trip_id}/ws-ticket", headers=headers)
    assert good_ticket.status_code == 201


def test_dashboard_trip_classification_missing_end_date_and_edge_cases(
    client: TestClient, db_session: Session
) -> None:
    leader_id, _, headers = _register_user(client, "edge_leader@travelmate.ai", "Edge Leader")

    now = datetime.now(timezone.utc).date()
    trip_res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": "Edge Date Trip",
            "destination": "Lisbon, Portugal",
            "startDate": str(now),
            "endDate": str(now + timedelta(days=5)),
            "totalBudget": 500.0,
            "maxParticipants": 5,
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["tripId"]

    # In-memory test: verify get_user_dashboard defensively handles missing end_date without crash
    from app.models.user import User
    from app.services.dashboard_service import get_user_dashboard

    user = db_session.get(User, leader_id)
    assert user is not None
    trip = db_session.get(Trip, trip_id)
    assert trip is not None
    trip.end_date = None  # in-memory edge case

    dash = get_user_dashboard(db_session, user)
    assert dash.summary.total_trips == 1
    assert dash.summary.active_trip_count == 1
    assert dash.active_trips[0].end_date is None
    assert dash.active_trips[0].can_rejoin is True
