"""Unit and Integration Tests for the Hybrid Recommendation Engine (Milestone 6.2).

Covers:
1. REST API endpoint GET /api/v1/recommendations (RBAC, 401, 403, 404, 200).
2. Content-based scoring: category net affinity, direct venue likes/dislikes (latest interaction invariant).
3. Collaborative filtering: co-traveler (2.0x) vs destination peer (1.0x) weighting.
4. Cold-start fallback: deterministic profile fallback and truthful explanation phrasing.
5. Dynamic updates: logging interaction immediately shifts rankings without retraining.
6. Hard constraints invariant: candidate filtering precedes scoring; zero eligible venues returns 200 with empty items.
7. Alpha interpolation and category filtering query parameters.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai_engine.rag import seed_lisbon_destination
from app.ai_engine.recommendations.hybrid_model import (
    compute_collaborative_score,
    compute_content_score,
    compute_hybrid_score,
    generate_recommendation_reason,
)
from app.models.destination import Venue


def _register_user(
    client: TestClient,
    email: str,
    display_name: str,
    role: str = "planner",
    budget_ceiling: float = 500.0,
    dietary_tags: List[str] = None,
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
    assert res.status_code == 201, res.text
    body = res.json()
    token = body["accessToken"]
    return body["user"]["id"], token, {"Authorization": f"Bearer {token}"}


def _create_trip(
    client: TestClient,
    headers: Dict[str, str],
    name: str = "Lisbon Vacation",
    destination: str = "Lisbon, Portugal",
    total_budget: float = 1000.0,
) -> Tuple[str, str]:
    res = client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "name": name,
            "destination": destination,
            "startDate": "2026-12-01",
            "endDate": "2026-12-08",
            "totalBudget": total_budget,
            "maxParticipants": 10,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["tripId"], body.get("inviteCode", "")


# ---------------------------------------------------------------------------
# 1. API Security & RBAC Tests
# ---------------------------------------------------------------------------


def test_recommendations_unauthenticated_returns_401(client: TestClient) -> None:
    res = client.get("/api/v1/recommendations?tripId=some-trip-id")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "MISSING_TOKEN"


def test_recommendations_nonexistent_trip_returns_404(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers = _register_user(client, "recs_user1@travelmate.ai", "User One")
    res = client.get(
        "/api/v1/recommendations?tripId=00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "TRIP_NOT_FOUND"


def test_recommendations_non_member_returns_403(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers_owner = _register_user(client, "owner_recs@travelmate.ai", "Trip Owner")
    trip_id, _ = _create_trip(client, headers_owner, name="Owner Trip")

    _, _, headers_outsider = _register_user(client, "outsider_recs@travelmate.ai", "Outsider")
    res = client.get(f"/api/v1/recommendations?tripId={trip_id}", headers=headers_outsider)
    assert res.status_code == 403
    assert res.json()["error"]["code"] in ["NOT_TRIP_PARTICIPANT", "FORBIDDEN"]


# ---------------------------------------------------------------------------
# 2. Cold-Start Fallback & Truthful Explanations
# ---------------------------------------------------------------------------


def test_cold_start_recommendations_for_new_user(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    user_id, _, headers = _register_user(
        client,
        "cold_start_user@travelmate.ai",
        "New Traveler",
        budget_ceiling=100.0,
        dietary_tags=["vegetarian"],
    )
    trip_id, _ = _create_trip(client, headers, name="Cold Start Trip", total_budget=800.0)

    res = client.get(f"/api/v1/recommendations?tripId={trip_id}&limit=5", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["tripId"] == trip_id
    assert data["userHasInteractions"] is False
    assert len(data["items"]) > 0
    assert len(data["items"]) <= 5

    # Check cold start items
    for item in data["items"]:
        assert item["collaborativeScore"] == 0.50
        assert item["contentScore"] > 0.0
        # Cold start explanation phrasing requirement from PRD Section 6.2
        assert "no collaborative feedback is available yet" in item["recommendationReason"].lower()
        # Must never output "popular option" without collaborative feedback
        assert "popular option" not in item["recommendationReason"].lower()


# ---------------------------------------------------------------------------
# 3. Dynamic Updates Without Model Retraining
# ---------------------------------------------------------------------------


def test_dynamic_interaction_immediately_shifts_recommendations(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    user_id, _, headers = _register_user(
        client, "dynamic_user@travelmate.ai", "Dynamic Traveler", budget_ceiling=80.0
    )
    trip_id, _ = _create_trip(client, headers, name="Dynamic Trip", total_budget=1000.0)

    # Initial recommendation before any interactions
    res1 = client.get(f"/api/v1/recommendations?tripId={trip_id}&limit=5", headers=headers)
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["userHasInteractions"] is False

    # User explicitly logs a positive interaction for a specific venue (e.g. v_3391, Taberna da Rua, dinner)
    res_ix1 = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"tripId": trip_id, "venueId": "v_3391", "liked": True},
    )
    assert res_ix1.status_code == 201

    # Second recommendation call: must immediately reflect interaction without retraining
    res2 = client.get(f"/api/v1/recommendations?tripId={trip_id}&limit=5", headers=headers)
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["userHasInteractions"] is True

    # Taberna da Rua (v_3391) should now have direct score 1.0 and rank #1
    top_venue = data2["items"][0]
    assert top_venue["venueId"] == "v_3391"
    assert "You previously liked this venue" in top_venue["recommendationReason"]

    # Now user logs a DISLIKE for the exact same venue v_3391 (latest interaction invariant)
    res_ix2 = client.post(
        "/api/v1/interactions",
        headers=headers,
        json={"tripId": trip_id, "venueId": "v_3391", "liked": False},
    )
    assert res_ix2.status_code == 201

    # Third call: v_3391 direct score must drop to 0.0, demoting it from #1
    res3 = client.get(f"/api/v1/recommendations?tripId={trip_id}&limit=5", headers=headers)
    assert res3.status_code == 200
    data3 = res3.json()

    # Find v_3391 in items if present
    for item in data3["items"]:
        if item["venueId"] == "v_3391":
            # Its content score must be lower than in data2
            assert item["contentScore"] < top_venue["contentScore"]


# ---------------------------------------------------------------------------
# 4. Collaborative Filtering: Co-Traveler (2.0x) vs Destination Peer (1.0x)
# ---------------------------------------------------------------------------


def test_collaborative_cotraveler_weighting_exceeds_peer_weighting(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    # Trip 1: Leader A and Co-Traveler B
    user_a_id, _, headers_a = _register_user(client, "leader_a@travelmate.ai", "Leader A")
    trip1_id, invite_code = _create_trip(client, headers_a, name="Trip One")

    user_b_id, _, headers_b = _register_user(client, "cotraveler_b@travelmate.ai", "CoTraveler B")
    # Join Trip 1 via invite code
    join_res = client.post(
        "/api/v1/invitations/join",
        headers=headers_b,
        json={"inviteCode": invite_code},
    )
    assert join_res.status_code == 200, join_res.text

    # Trip 2: Completely independent trip in Lisbon with Peer C
    user_c_id, _, headers_c = _register_user(client, "peer_c@travelmate.ai", "Peer C")
    trip2_id, _ = _create_trip(client, headers_c, name="Trip Two")

    # Co-Traveler B likes venue v_3393 on Trip 1
    client.post(
        "/api/v1/interactions",
        headers=headers_b,
        json={"tripId": trip1_id, "venueId": "v_3393", "liked": True},
    )

    # Independent Peer C likes venue v_3394 on Trip 2
    client.post(
        "/api/v1/interactions",
        headers=headers_c,
        json={"tripId": trip2_id, "venueId": "v_3394", "liked": True},
    )

    # Request recommendations for Leader A with alpha=0.0 (collaborative-only)
    res = client.get(
        f"/api/v1/recommendations?tripId={trip1_id}&alpha=0.0&limit=10", headers=headers_a
    )
    assert res.status_code == 200
    items = {it["venueId"]: it for it in res.json()["items"]}

    # Venue v_3393 (liked by co-traveler B with W_co=2.0) must have higher collaborative score
    # than venue v_3394 (liked by external peer C with W_peer=1.0)
    assert "v_3393" in items
    assert "v_3394" in items
    assert items["v_3393"]["collaborativeScore"] > items["v_3394"]["collaborativeScore"]


def test_arbitrary_client_supplied_cotraveler_cannot_manipulate_collaborative_scores(
    client: TestClient, db_session: Session
) -> None:
    """Verify that arbitrary client-supplied co-traveler IDs cannot elevate peer scores to W_co=2.0."""
    from app.models.collaboration import Interaction

    seed_lisbon_destination(db_session)

    # Leader A on Trip 1
    user_a_id, _, headers_a = _register_user(client, "leader_sec@travelmate.ai", "Leader Sec")
    trip1_id, invite_code = _create_trip(client, headers_a, name="Security Trip")

    # Stranger X on unrelated Trip 2 (NEVER shared a trip with Leader A)
    user_x_id, _, headers_x = _register_user(client, "stranger_x@travelmate.ai", "Stranger X")
    trip2_id, _ = _create_trip(client, headers_x, name="Unrelated Trip")

    # 1. API Boundary Guard: Attempting to record an interaction claiming Stranger X as a co-traveler is rejected with 400
    res_bad = client.post(
        "/api/v1/interactions",
        headers=headers_a,
        json={
            "tripId": trip1_id,
            "venueId": "v_3391",
            "liked": True,
            "coTraveledWith": [user_x_id],
        },
    )
    assert res_bad.status_code == 400
    assert res_bad.json()["error"]["code"] == "INVALID_CO_TRAVELER"

    # 2. Database Provenance Guard: Even if a corrupted/injected interaction row exists with Stranger X in co_traveled_with,
    # generate_hybrid_recommendations strictly validates against DB TripMembership and refuses to elevate Stranger X to W_co.
    from sqlalchemy import select
    v3391 = db_session.scalar(select(Venue).where(Venue.external_id == "v_3391"))
    corrupted_ix = Interaction(
        user_id=user_a_id,
        trip_id=trip1_id,
        destination="Lisbon, Portugal",
        venue_id=v3391.id,
        category="dinner",
        liked=True,
        co_traveled_with=[user_x_id],  # unverified stranger
    )
    db_session.add(corrupted_ix)
    db_session.commit()

    # Stranger X likes venue v_3395 (tour)
    client.post(
        "/api/v1/interactions",
        headers=headers_x,
        json={"tripId": trip2_id, "venueId": "v_3395", "liked": True},
    )

    # Stranger X must NOT be treated as a co-traveler when scoring for Leader A
    res_rec = client.get(
        f"/api/v1/recommendations?tripId={trip1_id}&alpha=0.0&limit=10", headers=headers_a
    )
    assert res_rec.status_code == 200
    items = {it["venueId"]: it for it in res_rec.json()["items"]}

    # Because Stranger X is not a verified co-traveler, their feedback receives peer weight (1.0), not co-traveler weight (2.0)
    # Peer feedback for v_3395: PeerNet_v = 1.0, PeerNet_cat = 1.0 -> RawSignal = 1.0 * 1.0 + 0.5 * 1.0 = 1.5
    # S_collab = sigmoid(0.5 * 1.5) = 0.6792 (NOT elevated to co-traveler sigmoid(0.5 * 3.0) = 0.8176)
    assert "v_3395" in items
    assert items["v_3395"]["collaborativeScore"] == pytest.approx(0.6792, abs=0.001)


# ---------------------------------------------------------------------------
# 5. Hard Constraints Invariant & Empty Results
# ---------------------------------------------------------------------------


def test_hard_constraints_filter_before_scoring(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    # User with strict vegan restriction and low budget
    _, _, headers = _register_user(
        client,
        "vegan_budget@travelmate.ai",
        "Vegan Backpacker",
        budget_ceiling=15.0,
        dietary_tags=["vegan"],
    )
    trip_id, _ = _create_trip(client, headers, name="Low Budget Trip", total_budget=15.0)

    res = client.get(f"/api/v1/recommendations?tripId={trip_id}", headers=headers)
    assert res.status_code == 200
    data = res.json()

    for item in data["items"]:
        # Price must not exceed budget ceiling
        assert float(item["pricePerPerson"]) <= 15.0


def test_zero_eligible_venues_returns_200_with_empty_items(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    # User with impossible budget ceiling of 1.0 EUR in Lisbon
    _, _, headers = _register_user(
        client, "zero_budget@travelmate.ai", "Zero Budget", budget_ceiling=1.0
    )
    trip_id, _ = _create_trip(client, headers, name="Zero Budget Trip", total_budget=1.0)

    res = client.get(f"/api/v1/recommendations?tripId={trip_id}", headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["items"] == []
    assert len(data["rejectionHighlights"]) > 0
    # Rejection highlight should specify budget violation
    budget_rejections = [
        r
        for r in data["rejectionHighlights"]
        if any("BUDGET" in code or "PRICE" in code for code in r["reasonCodes"])
    ]
    assert len(budget_rejections) > 0


# ---------------------------------------------------------------------------
# 6. Parameter Tuning: Alpha & Category Filtering
# ---------------------------------------------------------------------------


def test_recommendations_category_filtering(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers = _register_user(client, "cat_user@travelmate.ai", "Category Filterer")
    trip_id, _ = _create_trip(client, headers, name="Tour Trip")

    res = client.get(
        f"/api/v1/recommendations?tripId={trip_id}&category=tour", headers=headers
    )
    assert res.status_code == 200
    data = res.json()

    assert len(data["items"]) > 0
    for item in data["items"]:
        assert item["category"].lower() == "tour"


def test_alpha_interpolation_bounds(
    client: TestClient, db_session: Session
) -> None:
    seed_lisbon_destination(db_session)
    _, _, headers = _register_user(client, "alpha_user@travelmate.ai", "Alpha Tester")
    trip_id, _ = _create_trip(client, headers, name="Alpha Trip")

    # Alpha = 1.0 (pure content)
    res_1 = client.get(
        f"/api/v1/recommendations?tripId={trip_id}&alpha=1.0&limit=3", headers=headers
    )
    assert res_1.status_code == 200
    for item in res_1.json()["items"]:
        assert item["hybridScore"] == item["contentScore"]

    # Alpha = 0.0 (pure collaborative)
    res_0 = client.get(
        f"/api/v1/recommendations?tripId={trip_id}&alpha=0.0&limit=3", headers=headers
    )
    assert res_0.status_code == 200
    for item in res_0.json()["items"]:
        assert item["hybridScore"] == item["collaborativeScore"]
