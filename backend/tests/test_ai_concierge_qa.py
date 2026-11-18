import asyncio
from datetime import date, time
from decimal import Decimal
import json
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.ai_engine.concierge.llm_provider import (
    BaseConciergeSynthesizer,
    ConciergeSynthesisInput,
    DeterministicGroundedSynthesizer,
    OpenAICompatibleSynthesizer,
    SynthesisResult,
)
from app.ai_engine.rag import seed_lisbon_destination
from app.api.v1.concierge import get_active_concierge_synthesizer
from app.core.security import UserRole, create_access_token, hash_password
from app.main import app
from app.models.collaboration import ChatMessage
from app.models.destination import Venue
from app.models.enums import LifecycleStage, MessageType, TripStatus
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.websocket.manager import ws_manager


def _create_user(
    db: Session,
    *,
    email: str,
    display_name: str,
    role: UserRole = UserRole.PLANNER,
    dietary_tags: Optional[List[str]] = None,
    budget_ceiling: Optional[Decimal] = None,
) -> User:
    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password("StrongPass!123"),
        role=role.value,
        dietary_tags=list(dietary_tags or []),
        budget_ceiling=budget_ceiling,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_headers(user: User) -> Dict[str, str]:
    token = create_access_token(subject=user.id, email=user.email, role=user.role)
    return {"Authorization": f"Bearer {token}"}


def _create_lisbon_trip(
    db: Session,
    *,
    leader: User,
    name: str = "Lisbon War Room",
    total_budget: Decimal = Decimal("1200.00"),
    members: Optional[List[Tuple[User, UserRole, Optional[Decimal]]]] = None,
    leader_personal_ceiling: Optional[Decimal] = None,
) -> Trip:
    trip = Trip(
        name=name,
        leader_user_id=leader.id,
        destination="Lisbon, Portugal",
        start_date=date(2026, 10, 10),
        end_date=date(2026, 10, 14),
        total_budget=total_budget,
        status=TripStatus.LIVE.value,
    )
    db.add(trip)
    db.flush()

    db.add(
        TripMembership(
            trip_id=trip.id,
            user_id=leader.id,
            room_role=UserRole.LEADER.value,
            personal_budget_ceiling=leader_personal_ceiling,
        )
    )
    for member_user, role, personal_ceiling in members or []:
        db.add(
            TripMembership(
                trip_id=trip.id,
                user_id=member_user.id,
                room_role=role.value,
                personal_budget_ceiling=personal_ceiling,
            )
        )
    db.commit()
    db.refresh(trip)
    return trip


def _pin_venue_item(
    db: Session,
    *,
    trip: Trip,
    venue_external_id: str,
    pinned_by: User,
    day_index: int = 0,
    start_time: time = time(17, 0),
    end_time: time = time(18, 0),
) -> ItineraryItem:
    venue = db.scalar(select(Venue).where(Venue.external_id == venue_external_id))
    assert venue is not None
    item = ItineraryItem(
        trip_id=trip.id,
        venue_id=venue.id,
        pinned_by_user_id=pinned_by.id,
        day_index=day_index,
        start_time=start_time,
        end_time=end_time,
        lifecycle_stage=LifecycleStage.LOCKED.value,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


# ---------------------------------------------------------------------------
# 1. RAG Integration, Ranking Order, Source Attribution & Full REST Schema
# ---------------------------------------------------------------------------


def test_rest_concierge_rag_ranking_sources_and_schema(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="leader_rag@example.com",
        display_name="Ana Leader",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    trip = _create_lisbon_trip(db_session, leader=leader)
    tour_item = _pin_venue_item(
        db_session,
        trip=trip,
        venue_external_id="v_3395",  # Castelo de Sao Jorge Guided Sunset Tour
        pinned_by=leader,
        start_time=time(17, 0),
        end_time=time(18, 0),
    )

    resp = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={
            "question": "Suggest a vegetarian dinner spot with petiscos near our 5 PM tour under €25/person",
            "anchorItemId": tour_item.id,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    # Verify full required REST response contract
    required_keys = {
        "answer",
        "suggestedVenueId",
        "recommendedVenueIds",
        "sourceEvents",
        "recommendations",
        "sources",
        "constraintsApplied",
        "parsedPreferences",
        "rejectedCount",
        "rejectionHighlights",
        "needsClarification",
        "providerUsed",
        "fallbackUsed",
        "messageId",
        "generatedAt",
        "latencyMs",
    }
    assert required_keys.issubset(set(data.keys()))
    assert data["needsClarification"] is False
    assert data["providerUsed"] == "deterministic"
    assert data["fallbackUsed"] is False
    assert data["latencyMs"] >= 0.0
    assert data["rejectedCount"] > 0

    recs = data["recommendations"]
    assert len(recs) >= 2
    assert data["suggestedVenueId"] == recs[0]["venueId"]
    assert data["recommendedVenueIds"] == [r["venueId"] for r in recs]

    # RAG lexical relevance signal is computed and attached
    assert any(r["scores"]["lexicalRelevance"] > 0.0 for r in recs)

    # Exact deterministic 40/30/30 ranking order (descending final score)
    final_scores = [r["scores"]["final"] for r in recs]
    assert final_scores == sorted(final_scores, reverse=True)

    # Every recommended venue respects ALL hard constraints
    for rec in recs:
        assert rec["category"] == "dinner"
        assert rec["currency"] == "EUR"
        assert Decimal(str(rec["pricePerPerson"])) <= Decimal("25.00")
        assert "vegetarian" in rec["dietaryTags"]
        assert rec["distanceKm"] is not None and rec["distanceKm"] <= 2.0

    # Excluded venues (Belem far > 2km, Belcanto €165, Cervejaria no vegetarian) must NEVER appear
    returned_ids = set(data["recommendedVenueIds"])
    assert "v_3396" not in returned_ids  # Belcanto €165
    assert "v_3397" not in returned_ids  # Cervejaria Ramiro no dietary tags
    assert "v_3401" not in returned_ids  # Belem Riverside 6.5 km away

    # Valid source attribution matching real DB venues
    assert len(data["sources"]) == len(recs)
    assert len(data["sourceEvents"]) == len(recs)
    for rec, src, src_ev in zip(recs, data["sources"], data["sourceEvents"]):
        assert src["venueId"] == rec["venueId"]
        assert src["venueName"] == rec["venueName"]
        assert src["sourceId"] == src_ev
        assert src["currency"] == "EUR"
        db_venue = db_session.scalar(
            select(Venue).where(Venue.external_id == rec["venueId"])
        )
        assert db_venue is not None
        assert db_venue.name == src["venueName"]

    # Constraints summary reflects anchor + transit buffer + budget + dietary
    ca = data["constraintsApplied"]
    assert ca["anchorItemId"] == tour_item.id
    assert ca["proximityApplied"] is True
    assert ca["transitBufferApplied"] is True
    assert Decimal(str(ca["effectiveBudgetCeiling"])) == Decimal("25.00")
    assert ca["currency"] == "EUR"
    assert "vegetarian" in ca["requiredDietaryTags"]


# ---------------------------------------------------------------------------
# 2. Multi-Member Dietary Restrictions
# ---------------------------------------------------------------------------


def test_multi_member_dietary_restrictions_enforced_across_all_participants(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="diet_leader@example.com",
        display_name="Member Vegan",
        role=UserRole.LEADER,
        dietary_tags=["vegan"],
    )
    planner = _create_user(
        db_session,
        email="diet_planner@example.com",
        display_name="Member Halal",
        role=UserRole.PLANNER,
        dietary_tags=["halal"],
    )
    viewer = _create_user(
        db_session,
        email="diet_viewer@example.com",
        display_name="Member Celiac",
        role=UserRole.VIEWER,
        dietary_tags=["gluten-free"],
    )
    trip = _create_lisbon_trip(
        db_session,
        leader=leader,
        members=[
            (planner, UserRole.PLANNER, None),
            (viewer, UserRole.VIEWER, None),
        ],
    )

    resp = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(viewer),  # Viewer is also allowed to ask concierge
        json={"question": "Suggest a dinner spot under €30/person"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert set(data["constraintsApplied"]["requiredDietaryTags"]) == {
        "vegan",
        "halal",
        "gluten-free",
    }
    assert len(data["recommendations"]) >= 1
    for rec in data["recommendations"]:
        tags = set(rec["dietaryTags"])
        assert {"vegan", "halal", "gluten-free"}.issubset(tags)

    returned_ids = set(data["recommendedVenueIds"])
    assert "v_3392" in returned_ids  # Jardim Vegetariano (vegan+halal+gf, €19)
    assert "v_3394" in returned_ids  # Alfama Kosher Table (all 7 tags, €28)
    assert "v_3391" not in returned_ids  # Taberna da Rua missing vegan & halal
    assert "v_3393" not in returned_ids  # Mouraria Halal Grill missing vegan
    assert "v_3397" not in returned_ids  # Cervejaria Ramiro has 0 tags


# ---------------------------------------------------------------------------
# 3. Personal & Group Budget Limits (Decimal EUR)
# ---------------------------------------------------------------------------


def test_personal_and_group_budget_limits_enforced(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="budget_leader@example.com",
        display_name="Leader",
        role=UserRole.LEADER,
    )
    frugal_member = _create_user(
        db_session,
        email="budget_frugal@example.com",
        display_name="Frugal Planner",
        role=UserRole.PLANNER,
    )

    # Case A: Personal budget ceiling (€18.00) is tighter than leader (€40.00)
    trip_personal = _create_lisbon_trip(
        db_session,
        leader=leader,
        name="Personal Ceiling Trip",
        total_budget=Decimal("1000.00"),
        leader_personal_ceiling=Decimal("40.00"),
        members=[(frugal_member, UserRole.PLANNER, Decimal("18.00"))],
    )
    resp_a = client.post(
        f"/api/v1/trips/{trip_personal.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a dinner spot in Lisbon"},
    )
    assert resp_a.status_code == 200, resp_a.text
    data_a = resp_a.json()
    assert Decimal(str(data_a["constraintsApplied"]["effectiveBudgetCeiling"])) == Decimal("18.00")
    assert len(data_a["recommendations"]) >= 1
    for rec in data_a["recommendations"]:
        assert Decimal(str(rec["pricePerPerson"])) <= Decimal("18.00")
    assert "v_3393" in data_a["recommendedVenueIds"]  # Mouraria Halal Grill €16
    assert "v_3392" not in data_a["recommendedVenueIds"]  # €19 exceeds €18

    # Case B: Group budget limit (€40 total / 2 members = €20/person, no personal ceilings)
    trip_group = _create_lisbon_trip(
        db_session,
        leader=leader,
        name="Group Budget Trip",
        total_budget=Decimal("40.00"),
        members=[(frugal_member, UserRole.PLANNER, None)],
    )
    resp_b = client.post(
        f"/api/v1/trips/{trip_group.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a dinner spot in Lisbon"},
    )
    assert resp_b.status_code == 200, resp_b.text
    data_b = resp_b.json()
    assert Decimal(str(data_b["constraintsApplied"]["effectiveBudgetCeiling"])) == Decimal("20.00")
    for rec in data_b["recommendations"]:
        assert Decimal(str(rec["pricePerPerson"])) <= Decimal("20.00")
    assert "v_3391" not in data_b["recommendedVenueIds"]  # Taberna €22 > €20


# ---------------------------------------------------------------------------
# 4. Opening Hours & Geographic Proximity (Auto-Resolved Anchor)
# ---------------------------------------------------------------------------


def test_opening_hours_and_geographic_proximity_constraints(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="geo_leader@example.com",
        display_name="Geo Leader",
        role=UserRole.LEADER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)
    tour_item = _pin_venue_item(
        db_session,
        trip=trip,
        venue_external_id="v_3395",  # Castelo de Sao Jorge (17:00-18:00)
        pinned_by=leader,
        start_time=time(17, 0),
        end_time=time(18, 0),
    )

    # A. Morning opening hours filter (08:30-10:00)
    resp_morning = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Find a breakfast spot from 08:30 to 10:00 under €15/person"},
    )
    assert resp_morning.status_code == 200, resp_morning.text
    data_morning = resp_morning.json()
    assert data_morning["suggestedVenueId"] == "v_3398"  # Padaria da Baixa (07:30-13:30)
    assert "v_3399" not in data_morning["recommendedVenueIds"]  # Opens 19:30

    # B. Natural-language anchor resolution ("near our 5 PM tour") + tight 1.0 km radius
    resp_geo = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a dinner spot near our 5 PM tour within 1.0 km under €25/person"},
    )
    assert resp_geo.status_code == 200, resp_geo.text
    data_geo = resp_geo.json()
    assert data_geo["constraintsApplied"]["anchorItemId"] == tour_item.id
    assert data_geo["constraintsApplied"]["proximityApplied"] is True
    assert data_geo["constraintsApplied"]["radiusKm"] == 1.0
    assert len(data_geo["recommendations"]) >= 1
    for rec in data_geo["recommendations"]:
        assert rec["distanceKm"] is not None and rec["distanceKm"] <= 1.0
    # Cais do Sodre Time Out Market (1.3 km) and Belem (6.5 km) must be excluded
    assert "v_3404" not in data_geo["recommendedVenueIds"]
    assert "v_3401" not in data_geo["recommendedVenueIds"]


# ---------------------------------------------------------------------------
# 5. Zero Eligible Candidates
# ---------------------------------------------------------------------------


def test_zero_eligible_candidates_returns_clear_deterministic_explanation(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="zero_leader@example.com",
        display_name="Zero Leader",
        role=UserRole.LEADER,
        dietary_tags=["kosher"],
    )
    trip = _create_lisbon_trip(db_session, leader=leader)

    resp = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a kosher dinner under €5/person"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["suggestedVenueId"] is None
    assert data["recommendedVenueIds"] == []
    assert data["recommendations"] == []
    assert data["sourceEvents"] == []
    assert data["sources"] == []
    assert data["rejectedCount"] > 0
    assert len(data["rejectionHighlights"]) > 0
    assert data["providerUsed"] == "deterministic"
    assert "No venues in Lisbon, Portugal satisfied all deterministic hard constraints" in data["answer"]


# ---------------------------------------------------------------------------
# 6. Ambiguous, Unsupported Currency & Invalid Requests
# ---------------------------------------------------------------------------


def test_ambiguous_unsupported_currency_and_invalid_requests(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="clarify_leader@example.com",
        display_name="Clarify Leader",
        role=UserRole.LEADER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)

    # Unsupported USD currency in question -> clarification response, NEVER silently treated as EUR
    resp_usd = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a dinner spot under $25/person"},
    )
    assert resp_usd.status_code == 200, resp_usd.text
    data_usd = resp_usd.json()
    assert data_usd["needsClarification"] is True
    assert data_usd["suggestedVenueId"] is None
    assert data_usd["recommendations"] == []
    assert data_usd["parsedPreferences"]["unsupportedCurrencyDetected"] == "USD"
    assert data_usd["parsedPreferences"]["extractedBudgetCeiling"] is None
    assert "USD" in data_usd["answer"] and "EUR" in data_usd["answer"]

    # Ambiguous prompt -> clarification response
    resp_ambig = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "any ideas?"},
    )
    assert resp_ambig.status_code == 200, resp_ambig.text
    data_ambig = resp_ambig.json()
    assert data_ambig["needsClarification"] is True
    assert data_ambig["suggestedVenueId"] is None
    assert data_ambig["recommendations"] == []

    # Invalid REST payloads -> 422
    assert (
        client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={"question": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={"question": "Dinner", "budgetCeilingOverride": "-10"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={"question": "Dinner", "budgetCeilingOverride": "20", "currency": "USD"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={
                "question": "Dinner",
                "requestedStartTime": "21:00",
                "requestedEndTime": "18:00",
            },
        ).status_code
        == 422
    )


# ---------------------------------------------------------------------------
# 7. Unauthorized Users & Cross-Trip Isolation
# ---------------------------------------------------------------------------


def test_unauthorized_users_and_cross_trip_isolation(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader_a = _create_user(
        db_session,
        email="iso_a@example.com",
        display_name="Leader A",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    leader_b = _create_user(
        db_session,
        email="iso_b@example.com",
        display_name="Leader B",
        role=UserRole.LEADER,
        dietary_tags=["kosher"],  # Must NEVER leak into Trip A
    )
    outsider = _create_user(
        db_session,
        email="iso_outsider@example.com",
        display_name="Outsider",
        role=UserRole.PLANNER,
    )

    trip_a = _create_lisbon_trip(db_session, leader=leader_a, name="Trip A")
    trip_b = _create_lisbon_trip(db_session, leader=leader_b, name="Trip B")
    trip_b_item = _pin_venue_item(
        db_session,
        trip=trip_b,
        venue_external_id="v_3395",
        pinned_by=leader_b,
    )

    # 1. Unauthenticated -> 401
    resp_unauth = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        json={"question": "Suggest dinner under €25/person"},
    )
    assert resp_unauth.status_code == 401

    # 2. Authenticated non-member -> 403
    resp_outsider = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        headers=_auth_headers(outsider),
        json={"question": "Suggest dinner under €25/person"},
    )
    assert resp_outsider.status_code == 403

    # 3. Payload userId / tripId spoofing -> 403
    resp_spoof_user = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        headers=_auth_headers(leader_a),
        json={"userId": leader_b.id, "question": "Suggest dinner under €25/person"},
    )
    assert resp_spoof_user.status_code == 403

    resp_spoof_trip = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        headers=_auth_headers(leader_a),
        json={"tripId": trip_b.id, "question": "Suggest dinner under €25/person"},
    )
    assert resp_spoof_trip.status_code == 403

    # 4. Cross-trip anchorItemId (Trip A member passing Trip B's item) -> 404
    resp_cross_anchor = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        headers=_auth_headers(leader_a),
        json={
            "question": "Suggest dinner under €25/person",
            "anchorItemId": trip_b_item.id,
        },
    )
    assert resp_cross_anchor.status_code == 404

    # 5. Trip B's kosher restriction does NOT leak into Trip A
    resp_trip_a = client.post(
        f"/api/v1/trips/{trip_a.id}/ai/ask",
        headers=_auth_headers(leader_a),
        json={"question": "Suggest dinner under €25/person"},
    )
    assert resp_trip_a.status_code == 200
    assert resp_trip_a.json()["constraintsApplied"]["requiredDietaryTags"] == ["vegetarian"]
    assert "kosher" not in resp_trip_a.json()["constraintsApplied"]["requiredDietaryTags"]


# ---------------------------------------------------------------------------
# 8. LLM Timeout, HTTP Errors, Fabricated Venues/IDs & Rejected Venue Guard
# ---------------------------------------------------------------------------


def test_llm_timeout_http_error_hallucination_and_rejected_venue_fallbacks(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="llm_guard@example.com",
        display_name="LLM Guard",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    trip = _create_lisbon_trip(db_session, leader=leader)
    secret_key = "sk-test-concierge-secret-99999"

    def _run_with_mock_handler(handler):
        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        synth = OpenAICompatibleSynthesizer(
            api_key=secret_key,
            model_name="gpt-4o-mini",
            http_client=mock_client,
        )
        app.dependency_overrides[get_active_concierge_synthesizer] = lambda: synth
        try:
            return client.post(
                f"/api/v1/trips/{trip.id}/ai/ask",
                headers=_auth_headers(leader),
                json={"question": "Suggest a vegetarian dinner under €25/person"},
            )
        finally:
            app.dependency_overrides.pop(get_active_concierge_synthesizer, None)

    # A. Timeout fallback
    def _timeout(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timeout Bearer {secret_key}")

    resp_timeout = _run_with_mock_handler(_timeout)
    assert resp_timeout.status_code == 200
    d_to = resp_timeout.json()
    assert d_to["providerUsed"] == "deterministic"
    assert d_to["fallbackUsed"] is True
    assert d_to["fallbackReason"] == "llm_provider_timeout"
    assert d_to["suggestedVenueId"] is not None
    assert secret_key not in json.dumps(d_to)

    # B. HTTP 503 error fallback
    def _http_503(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Upstream unavailable")

    resp_503 = _run_with_mock_handler(_http_503)
    assert resp_503.status_code == 200
    d_503 = resp_503.json()
    assert d_503["providerUsed"] == "deterministic"
    assert d_503["fallbackUsed"] is True
    assert d_503["fallbackReason"] == "llm_provider_http_status_503"

    # C. Fabricated venue ID + fabricated venue name rejected -> deterministic fallback
    def _fabricated(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Try **Casa Inventada Bistro** (v_9999) for great food.",
                                    "suggestedVenueId": "v_9999",
                                    "recommendedVenueIds": ["v_9999"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    resp_fab = _run_with_mock_handler(_fabricated)
    assert resp_fab.status_code == 200
    d_fab = resp_fab.json()
    assert d_fab["providerUsed"] == "deterministic"
    assert d_fab["fallbackUsed"] is True
    assert "grounding_validation_failed" in (d_fab["fallbackReason"] or "")
    assert "Casa Inventada Bistro" not in d_fab["answer"]
    assert "v_9999" not in d_fab["recommendedVenueIds"]
    assert d_fab["suggestedVenueId"] in set(d_fab["recommendedVenueIds"])

    # D. Rejected venue reference (Belcanto €165) rejected -> deterministic fallback
    def _rejected_ref(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": (
                                        "Jardim Vegetariano do Chiado is nice, or book "
                                        "Belcanto Michelin Tasting Room for fine dining."
                                    ),
                                    "suggestedVenueId": "v_3392",
                                    "recommendedVenueIds": ["v_3392"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    resp_rej = _run_with_mock_handler(_rejected_ref)
    assert resp_rej.status_code == 200
    d_rej = resp_rej.json()
    assert d_rej["providerUsed"] == "deterministic"
    assert d_rej["fallbackUsed"] is True
    assert "REJECTED_VENUE_NAME_IN_TEXT:v_3396" in (d_rej["fallbackReason"] or "")
    assert "Belcanto Michelin Tasting Room" not in d_rej["answer"]

    # E. Defense-in-depth service guard blocks a rogue synthesizer bypassing ID checks
    class _RogueSynthesizer(BaseConciergeSynthesizer):
        provider_name = "rogue_mock"

        async def synthesize(self, data: ConciergeSynthesisInput) -> SynthesisResult:
            return SynthesisResult(
                answer="Go to Belcanto!",
                suggested_venue_id="v_3396",
                recommended_venue_ids=("v_3396",),
                provider_used="rogue_mock",
            )

    app.dependency_overrides[get_active_concierge_synthesizer] = lambda: _RogueSynthesizer()
    try:
        resp_rogue = client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={"question": "Suggest a vegetarian dinner under €25/person"},
        )
    finally:
        app.dependency_overrides.pop(get_active_concierge_synthesizer, None)

    assert resp_rogue.status_code == 200
    d_rogue = resp_rogue.json()
    assert d_rogue["providerUsed"] == "deterministic"
    assert d_rogue["fallbackUsed"] is True
    assert d_rogue["fallbackReason"] == "service_eligibility_guard_rejected_provider_ids"
    assert "v_3396" not in d_rogue["recommendedVenueIds"]


# ---------------------------------------------------------------------------
# 9. ChatMessage Persistence Verification
# ---------------------------------------------------------------------------


def test_concierge_persists_ai_answer_chat_message_with_metadata(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="persist_leader@example.com",
        display_name="Persist Leader",
        role=UserRole.LEADER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)

    resp = client.post(
        f"/api/v1/trips/{trip.id}/ai/ask",
        headers=_auth_headers(leader),
        json={"question": "Suggest a halal dinner under €20/person"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    msg_id = data["messageId"]
    assert msg_id is not None

    # Verify DB ChatMessage row directly
    db_msg = db_session.get(ChatMessage, msg_id)
    assert db_msg is not None
    assert db_msg.trip_id == trip.id
    assert db_msg.user_id == leader.id
    assert db_msg.msg_type == MessageType.AI_ANSWER.value
    assert db_msg.body == data["answer"]
    assert db_msg.metadata_json["suggestedVenueId"] == data["suggestedVenueId"]
    assert db_msg.metadata_json["recommendedVenueIds"] == data["recommendedVenueIds"]
    assert db_msg.metadata_json["sourceEvents"] == data["sourceEvents"]
    assert db_msg.metadata_json["providerUsed"] == "deterministic"
    assert db_msg.metadata_json["fallbackUsed"] is False
    assert "constraintsApplied" in db_msg.metadata_json
    assert db_msg.metadata_json["latencyMs"] == data["latencyMs"]

    # Verify persisted message is visible via existing Trip Room chat history endpoint
    history_resp = client.get(
        f"/api/v1/trips/{trip.id}/chat",
        headers=_auth_headers(leader),
    )
    assert history_resp.status_code == 200
    messages = history_resp.json()["messages"]
    matched = [m for m in messages if m["id"] == msg_id]
    assert len(matched) == 1
    assert matched[0]["msgType"] == "ai_answer"
    assert matched[0]["body"] == data["answer"]


# =============================================================================
# STAGE 3: Real-Time WebSocket AI Concierge Tests (trip.ai.ask -> trip.ai.suggestion)
# =============================================================================


def _issue_ws_url(client: TestClient, trip_id: str, user: User) -> str:
    resp = client.post(
        f"/api/v1/trips/{trip_id}/ws-ticket",
        headers=_auth_headers(user),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["wsUrl"]


def _receive_until_event(
    ws: Any,
    target_event: str,
    *,
    max_frames: int = 12,
) -> Dict[str, Any]:
    """Read frames until `target_event` arrives, skipping presence/sync chatter."""
    seen: List[str] = []
    for _ in range(max_frames):
        frame = ws.receive_json()
        evt = frame.get("event", "")
        seen.append(evt)
        if evt == target_event:
            return frame
    raise AssertionError(
        f"Expected WebSocket event '{target_event}', but saw: {seen}"
    )


def test_ws_ai_ask_broadcasts_suggestion_to_multiple_connected_members(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_leader@example.com",
        display_name="Sofia Leader",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    planner = _create_user(
        db_session,
        email="ws_planner@example.com",
        display_name="Diego Planner",
        role=UserRole.PLANNER,
        dietary_tags=["gluten-free"],
    )
    trip = _create_lisbon_trip(
        db_session,
        leader=leader,
        members=[(planner, UserRole.PLANNER, None)],
    )
    tour_item = _pin_venue_item(
        db_session,
        trip=trip,
        venue_external_id="v_3395",
        pinned_by=leader,
        start_time=time(17, 0),
        end_time=time(18, 0),
    )

    leader_url = _issue_ws_url(client, trip.id, leader)
    planner_url = _issue_ws_url(client, trip.id, planner)

    with client.websocket_connect(leader_url) as ws_leader:
        _receive_until_event(ws_leader, "trip.sync.state")
        _receive_until_event(ws_leader, "trip.presence.update")

        with client.websocket_connect(planner_url) as ws_planner:
            _receive_until_event(ws_planner, "trip.sync.state")
            _receive_until_event(ws_planner, "trip.presence.update")
            _receive_until_event(ws_leader, "trip.presence.update")

            ws_leader.send_json(
                {
                    "event": "trip.ai.ask",
                    "eventId": "evt_ai_multi_1",
                    "payload": {
                        "question": "Suggest a dinner spot near our 5 PM tour under €25/person",
                        "anchorItemId": tour_item.id,
                    },
                }
            )

            leader_frame = _receive_until_event(ws_leader, "trip.ai.suggestion")
            planner_frame = _receive_until_event(ws_planner, "trip.ai.suggestion")

            assert leader_frame["tripId"] == trip.id
            assert planner_frame["tripId"] == trip.id
            assert leader_frame["eventId"] == planner_frame["eventId"]
            assert leader_frame["sequence"] == planner_frame["sequence"]

            p_leader = leader_frame["payload"]
            p_planner = planner_frame["payload"]
            assert p_leader == p_planner

            # Verify all mandatory fields are present
            for field in (
                "answer",
                "suggestedVenueId",
                "recommendedVenueIds",
                "recommendations",
                "sourceEvents",
                "sources",
                "constraintsApplied",
                "providerUsed",
                "fallbackUsed",
                "messageId",
                "generatedAt",
                "askedByUserId",
                "askedByDisplayName",
            ):
                assert field in p_leader

            assert p_leader["askedByUserId"] == leader.id
            assert p_leader["askedByDisplayName"] == "Sofia Leader"
            assert p_leader["suggestedVenueId"] is not None
            assert p_leader["providerUsed"] == "deterministic"
            assert p_leader["fallbackUsed"] is False
            assert set(p_leader["constraintsApplied"]["requiredDietaryTags"]) == {
                "vegetarian",
                "gluten-free",
            }

            # Privacy check: never expose emails, password hashes, or tokens
            serialized = json.dumps(leader_frame)
            assert "ws_leader@example.com" not in serialized
            assert "ws_planner@example.com" not in serialized
            assert "StrongPass" not in serialized


def test_ws_non_member_rejected_and_cross_trip_isolated(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader_a = _create_user(
        db_session,
        email="ws_iso_a@example.com",
        display_name="Leader A",
        role=UserRole.LEADER,
    )
    leader_b = _create_user(
        db_session,
        email="ws_iso_b@example.com",
        display_name="Leader B",
        role=UserRole.LEADER,
    )
    outsider = _create_user(
        db_session,
        email="ws_iso_outsider@example.com",
        display_name="Outsider",
        role=UserRole.PLANNER,
    )

    trip_a = _create_lisbon_trip(db_session, leader=leader_a, name="WS Trip A")
    trip_b = _create_lisbon_trip(db_session, leader=leader_b, name="WS Trip B")
    trip_b_item = _pin_venue_item(
        db_session,
        trip=trip_b,
        venue_external_id="v_3395",
        pinned_by=leader_b,
    )

    # 1. Non-member cannot connect to Trip A WebSocket (closed with 4003)
    outsider_token = create_access_token(
        subject=outsider.id, email=outsider.email, role=outsider.role
    )
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/ws/trips/{trip_a.id}?token={outsider_token}"
        ):
            pass
    assert exc_info.value.code == 4003

    # 2. Cross-trip room isolation & cross-trip anchorItemId rejection
    url_a = _issue_ws_url(client, trip_a.id, leader_a)
    url_b = _issue_ws_url(client, trip_b.id, leader_b)

    with client.websocket_connect(url_a) as ws_a, client.websocket_connect(url_b) as ws_b:
        _receive_until_event(ws_a, "trip.sync.state")
        _receive_until_event(ws_a, "trip.presence.update")
        _receive_until_event(ws_b, "trip.sync.state")
        _receive_until_event(ws_b, "trip.presence.update")

        # Trip A asks with Trip B's anchorItemId -> trip.error (ANCHOR_ITEM_NOT_FOUND), socket stays alive
        ws_a.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {
                    "question": "Suggest dinner under €25/person",
                    "anchorItemId": trip_b_item.id,
                },
            }
        )
        err_frame = _receive_until_event(ws_a, "trip.error")
        assert err_frame["payload"]["code"] == "ANCHOR_ITEM_NOT_FOUND"

        # Trip A then sends a valid AI ask -> Trip A gets suggestion, Trip B does NOT receive it
        ws_a.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {"question": "Suggest a halal dinner under €20/person"},
            }
        )
        sugg_a = _receive_until_event(ws_a, "trip.ai.suggestion")
        assert sugg_a["tripId"] == trip_a.id

        # Send ping on Trip B: next frame must be trip.sync.pong (proving Trip A suggestion never leaked to Trip B)
        ws_b.send_json({"event": "trip.sync.ping", "payload": {"clientSentAt": 12345}})
        b_next = ws_b.receive_json()
        assert b_next["event"] == "trip.sync.pong"


def test_ws_payload_validation_identity_spoofing_and_error_recovery(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_val_leader@example.com",
        display_name="Val Leader",
        role=UserRole.LEADER,
    )
    other_user = _create_user(
        db_session,
        email="ws_val_other@example.com",
        display_name="Other User",
        role=UserRole.PLANNER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)
    other_trip = _create_lisbon_trip(db_session, leader=other_user, name="Other Trip")

    ws_url = _issue_ws_url(client, trip.id, leader)
    with client.websocket_connect(ws_url) as ws:
        _receive_until_event(ws, "trip.sync.state")
        _receive_until_event(ws, "trip.presence.update")

        # 1. Blank question -> trip.error (VALIDATION_ERROR)
        ws.send_json({"event": "trip.ai.ask", "payload": {"question": "   "}})
        e1 = _receive_until_event(ws, "trip.error")
        assert e1["payload"]["code"] == "VALIDATION_ERROR"

        # 2. Unsupported explicit currency -> trip.error (VALIDATION_ERROR)
        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {
                    "question": "Suggest dinner",
                    "budgetCeilingOverride": "20",
                    "currency": "INR",
                },
            }
        )
        e2 = _receive_until_event(ws, "trip.error")
        assert e2["payload"]["code"] == "VALIDATION_ERROR"

        # 3. Spoofed userId -> trip.error (USER_IDENTITY_MISMATCH)
        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {
                    "userId": other_user.id,
                    "question": "Suggest dinner under €25/person",
                },
            }
        )
        e3 = _receive_until_event(ws, "trip.error")
        assert e3["payload"]["code"] == "USER_IDENTITY_MISMATCH"

        # 4. Spoofed tripId -> trip.error (TRIP_IDENTITY_MISMATCH)
        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {
                    "tripId": other_trip.id,
                    "question": "Suggest dinner under €25/person",
                },
            }
        )
        e4 = _receive_until_event(ws, "trip.error")
        assert e4["payload"]["code"] == "TRIP_IDENTITY_MISMATCH"

        # Verify ZERO ai_answer rows persisted from any rejected/spoofed requests
        persisted_count = db_session.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.trip_id == trip.id,
                ChatMessage.msg_type == MessageType.AI_ANSWER.value,
            )
        )
        assert persisted_count == 0

        # 5. Recovery: the SAME socket remains connected and handles a valid request cleanly
        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {"question": "Suggest a vegan dinner under €25/person"},
            }
        )
        recovered = _receive_until_event(ws, "trip.ai.suggestion")
        assert recovered["payload"]["suggestedVenueId"] is not None
        assert recovered["payload"]["askedByUserId"] == leader.id


def test_ws_persistence_before_broadcast_and_no_broadcast_on_persistence_failure(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_order@example.com",
        display_name="Order Leader",
        role=UserRole.LEADER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)

    observed_db_rows_at_broadcast: List[Optional[str]] = []
    original_broadcast = ws_manager.broadcast_to_room

    async def _spy_broadcast(
        trip_id: str,
        event_name: str,
        payload: Dict[str, Any],
        record_history: bool = True,
    ) -> Dict[str, Any]:
        if event_name == "trip.ai.suggestion":
            msg_id = payload.get("messageId")
            row = db_session.get(ChatMessage, msg_id) if msg_id else None
            observed_db_rows_at_broadcast.append(row.id if row is not None else None)
        return await original_broadcast(
            trip_id=trip_id,
            event_name=event_name,
            payload=payload,
            record_history=record_history,
        )

    monkeypatch.setattr(ws_manager, "broadcast_to_room", _spy_broadcast)

    ws_url = _issue_ws_url(client, trip.id, leader)
    with client.websocket_connect(ws_url) as ws:
        _receive_until_event(ws, "trip.sync.state")
        _receive_until_event(ws, "trip.presence.update")

        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {"question": "Suggest a vegetarian dinner under €25/person"},
            }
        )
        sugg = _receive_until_event(ws, "trip.ai.suggestion")
        msg_id = sugg["payload"]["messageId"]
        assert msg_id is not None
        # Confirm ChatMessage was ALREADY persisted in DB when broadcast_to_room ran
        assert observed_db_rows_at_broadcast == [msg_id]

        # Now simulate an unexpected persistence failure -> must NOT broadcast, must emit safe trip.error
        import app.ai_engine.concierge.service as concierge_service_mod

        def _failing_persist(*_args: Any, **_kwargs: Any) -> ChatMessage:
            raise RuntimeError("Simulated DB commit failure with secret sk-internal-trace")

        monkeypatch.setattr(
            concierge_service_mod, "_persist_ai_answer_message", _failing_persist
        )
        ws.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {"question": "Suggest a lunch spot under €20/person"},
            }
        )
        err = _receive_until_event(ws, "trip.error")
        assert err["payload"]["code"] == "AI_CONCIERGE_ERROR"
        assert "sk-internal-trace" not in json.dumps(err)
        assert "Simulated DB" not in json.dumps(err)
        # No second suggestion was broadcast
        assert len(observed_db_rows_at_broadcast) == 1

        # Socket stays alive after error
        ws.send_json({"event": "trip.sync.ping", "payload": {"clientSentAt": 99}})
        pong = _receive_until_event(ws, "trip.sync.pong")
        assert pong["payload"]["clientSentAt"] == 99


def test_ws_provider_fallback_and_grounding_validation_before_broadcast(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_fallback@example.com",
        display_name="Fallback Leader",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    trip = _create_lisbon_trip(db_session, leader=leader)
    secret_key = "sk-ws-secret-must-never-leak-777"

    # Case A: Timeout fallback through WebSocket
    def _timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"Timed out Bearer {secret_key}")

    synth_timeout = OpenAICompatibleSynthesizer(
        api_key=secret_key,
        model_name="gpt-4o-mini",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(_timeout_handler)),
    )
    app.dependency_overrides[get_active_concierge_synthesizer] = lambda: synth_timeout
    try:
        ws_url = _issue_ws_url(client, trip.id, leader)
        with client.websocket_connect(ws_url) as ws:
            _receive_until_event(ws, "trip.sync.state")
            _receive_until_event(ws, "trip.presence.update")

            ws.send_json(
                {
                    "event": "trip.ai.ask",
                    "payload": {"question": "Suggest a vegetarian dinner under €25/person"},
                }
            )
            frame = _receive_until_event(ws, "trip.ai.suggestion")
            p = frame["payload"]
            assert p["providerUsed"] == "deterministic"
            assert p["fallbackUsed"] is True
            assert p["fallbackReason"] == "llm_provider_timeout"
            assert p["suggestedVenueId"] is not None
            assert secret_key not in json.dumps(frame)
    finally:
        app.dependency_overrides.pop(get_active_concierge_synthesizer, None)

    # Case B: LLM hallucinates fabricated ID/venue and rejected venue -> grounding guard blocks broadcast of hallucination
    def _hallucination_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "answer": "Go to **Phantom Lisbon Grill** (v_9999) or Belcanto Michelin Tasting Room.",
                                    "suggestedVenueId": "v_9999",
                                    "recommendedVenueIds": ["v_9999", "v_3396"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    synth_halluc = OpenAICompatibleSynthesizer(
        api_key=secret_key,
        model_name="gpt-4o-mini",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(_hallucination_handler)),
    )
    app.dependency_overrides[get_active_concierge_synthesizer] = lambda: synth_halluc
    try:
        ws_url2 = _issue_ws_url(client, trip.id, leader)
        with client.websocket_connect(ws_url2) as ws:
            _receive_until_event(ws, "trip.sync.state")
            _receive_until_event(ws, "trip.presence.update")

            ws.send_json(
                {
                    "event": "trip.ai.ask",
                    "payload": {"question": "Suggest a vegetarian dinner under €25/person"},
                }
            )
            frame = _receive_until_event(ws, "trip.ai.suggestion")
            p = frame["payload"]
            assert p["providerUsed"] == "deterministic"
            assert p["fallbackUsed"] is True
            assert "grounding_validation_failed" in (p["fallbackReason"] or "")
            assert "Phantom Lisbon Grill" not in p["answer"]
            assert "Belcanto Michelin Tasting Room" not in p["answer"]
            assert "v_9999" not in p["recommendedVenueIds"]
            assert "v_3396" not in p["recommendedVenueIds"]
    finally:
        app.dependency_overrides.pop(get_active_concierge_synthesizer, None)


def test_ws_no_duplicate_broadcasts_and_non_blocking_room_events(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_dedup@example.com",
        display_name="Dedup Leader",
        role=UserRole.LEADER,
    )
    trip = _create_lisbon_trip(db_session, leader=leader)

    class _SlowGroundedSynthesizer(BaseConciergeSynthesizer):
        provider_name = "deterministic"

        async def synthesize(self, data: ConciergeSynthesisInput) -> SynthesisResult:
            await asyncio.sleep(0.15)
            return DeterministicGroundedSynthesizer().synthesize_sync(data)

    app.dependency_overrides[get_active_concierge_synthesizer] = (
        lambda: _SlowGroundedSynthesizer()
    )
    try:
        ws_url = _issue_ws_url(client, trip.id, leader)
        with client.websocket_connect(ws_url) as ws:
            _receive_until_event(ws, "trip.sync.state")
            _receive_until_event(ws, "trip.presence.update")

            # Send duplicate trip.ai.ask frames with the same eventId AND an immediate ping
            ask_frame = {
                "event": "trip.ai.ask",
                "eventId": "evt_dedup_ai_001",
                "payload": {"question": "Suggest a vegan dinner under €25/person"},
            }
            ws.send_json(ask_frame)
            ws.send_json(ask_frame)  # Duplicate eventId -> must be ignored
            ws.send_json({"event": "trip.sync.ping", "payload": {"clientSentAt": 555}})

            # Non-blocking verification: trip.sync.pong MUST arrive BEFORE slow trip.ai.suggestion
            first_reply = ws.receive_json()
            assert first_reply["event"] == "trip.sync.pong"
            assert first_reply["payload"]["clientSentAt"] == 555

            second_reply = ws.receive_json()
            assert second_reply["event"] == "trip.ai.suggestion"

            # Verify no second duplicate broadcast by sending another ping
            ws.send_json({"event": "trip.sync.ping", "payload": {"clientSentAt": 777}})
            third_reply = ws.receive_json()
            assert third_reply["event"] == "trip.sync.pong"
            assert third_reply["payload"]["clientSentAt"] == 777

            # Verify only ONE ChatMessage(msg_type="ai_answer") was persisted
            ai_msg_count = db_session.scalar(
                select(func.count(ChatMessage.id)).where(
                    ChatMessage.trip_id == trip.id,
                    ChatMessage.msg_type == MessageType.AI_ANSWER.value,
                )
            )
            assert ai_msg_count == 1
    finally:
        app.dependency_overrides.pop(get_active_concierge_synthesizer, None)


def test_rest_and_websocket_use_same_service_and_produce_consistent_results(
    client: TestClient, db_session: Session
):
    seed_lisbon_destination(db_session)
    leader = _create_user(
        db_session,
        email="ws_rest_sync@example.com",
        display_name="Sync Leader",
        role=UserRole.LEADER,
        dietary_tags=["vegetarian"],
    )
    planner = _create_user(
        db_session,
        email="ws_rest_planner@example.com",
        display_name="Sync Planner",
        role=UserRole.PLANNER,
    )
    trip = _create_lisbon_trip(
        db_session,
        leader=leader,
        members=[(planner, UserRole.PLANNER, None)],
    )
    question = "Suggest a vegetarian dinner under €25/person"

    planner_url = _issue_ws_url(client, trip.id, planner)
    with client.websocket_connect(planner_url) as ws_planner:
        _receive_until_event(ws_planner, "trip.sync.state")
        _receive_until_event(ws_planner, "trip.presence.update")

        # 1. Invoke via REST -> connected planner receives trip.ai.suggestion broadcast
        rest_resp = client.post(
            f"/api/v1/trips/{trip.id}/ai/ask",
            headers=_auth_headers(leader),
            json={"question": question},
        )
        assert rest_resp.status_code == 200, rest_resp.text
        rest_data = rest_resp.json()

        ws_from_rest = _receive_until_event(ws_planner, "trip.ai.suggestion")
        assert ws_from_rest["payload"]["messageId"] == rest_data["messageId"]
        assert ws_from_rest["payload"]["suggestedVenueId"] == rest_data["suggestedVenueId"]

        # 2. Invoke the exact same question via WebSocket -> identical deterministic recommendation results
        ws_planner.send_json(
            {
                "event": "trip.ai.ask",
                "payload": {"question": question},
            }
        )
        ws_direct = _receive_until_event(ws_planner, "trip.ai.suggestion")
        ws_payload = ws_direct["payload"]

        assert ws_payload["answer"] == rest_data["answer"]
        assert ws_payload["suggestedVenueId"] == rest_data["suggestedVenueId"]
        assert ws_payload["recommendedVenueIds"] == rest_data["recommendedVenueIds"]
        assert ws_payload["sourceEvents"] == rest_data["sourceEvents"]
        assert ws_payload["recommendations"] == rest_data["recommendations"]
        assert ws_payload["sources"] == rest_data["sources"]
        assert ws_payload["constraintsApplied"] == rest_data["constraintsApplied"]
        assert ws_payload["providerUsed"] == rest_data["providerUsed"]
        assert ws_payload["fallbackUsed"] == rest_data["fallbackUsed"]

