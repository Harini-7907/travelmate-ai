from datetime import date, time
from decimal import Decimal
from typing import Any, Dict, List

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.constraints import (
    BUDGET_HEADROOM_WEIGHT,
    PROXIMITY_WEIGHT,
    RATING_WEIGHT,
    HardConstraintContext,
    build_trip_constraint_context,
    compute_budget_headroom_score,
    compute_proximity_score,
    compute_rating_score,
    filter_candidates,
    haversine_distance_km,
    rank_candidates,
    retrieve_filter_and_rank_for_destination,
    retrieve_filter_and_rank_venues,
    score_candidate,
)
from app.ai_engine.rag import seed_lisbon_destination
from app.core.security import UserRole, hash_password
from app.models.destination import Venue, VenueDietaryTag
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User

# Anchor coordinates: Castelo de Sao Jorge (v_3395)
CASTLE_LAT = 38.7139
CASTLE_LNG = -9.1334

# 24 distinct constraint scenarios covering budget, dietary, hours, buffers, proximity, and categories
TWENTY_FOUR_CONSTRAINT_SCENARIOS: List[Dict[str, Any]] = [
    # 1. PRD canonical scenario: Dinner near 5 PM tour under $25/person with vegetarian
    {
        "id": "S01_prd_canonical_dinner_under_25_veg",
        "category": "dinner",
        "budget": Decimal("25.00"),
        "tags": {"vegetarian"},
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 2. Strict vegan + halal + gluten-free dinner under $20
    {
        "id": "S02_vegan_halal_gf_dinner_under_20",
        "category": "dinner",
        "budget": Decimal("20.00"),
        "tags": {"vegan", "halal", "gluten-free"},
        "start": time(18, 30),
        "end": time(20, 30),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 3. Kosher + nut-free + dairy-free requirement under $30
    {
        "id": "S03_kosher_nutfree_dairyfree_under_30",
        "category": "dinner",
        "budget": Decimal("30.00"),
        "tags": {"kosher", "nut-free", "dairy-free"},
        "start": time(13, 0),
        "end": time(15, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 4. Ultra-tight budget ($10) for any category near Castle
    {
        "id": "S04_ultra_budget_10_near_castle",
        "category": None,
        "budget": Decimal("10.00"),
        "tags": {"vegetarian"},
        "start": time(10, 0),
        "end": time(11, 30),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 1.0,
        "expect_non_empty": True,
    },
    # 5. Morning breakfast slot (08:00 - 09:30)
    {
        "id": "S05_morning_breakfast_slot",
        "category": "breakfast",
        "budget": Decimal("15.00"),
        "tags": {"vegetarian", "vegan"},
        "start": time(8, 0),
        "end": time(9, 30),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 6. Late-night dinner slot (20:00 - 23:00) where venues closing at 22:00 are excluded
    {
        "id": "S06_late_night_dinner_after_22",
        "category": "dinner",
        "budget": Decimal("25.00"),
        "tags": {"vegetarian"},
        "start": time(20, 0),
        "end": time(23, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 7. Opening boundary with 30-minute transit buffer (11:15 start requires open <= 10:45)
    {
        "id": "S07_opening_boundary_with_30m_buffer",
        "category": "dinner",
        "budget": Decimal("25.00"),
        "tags": {"vegetarian", "vegan"},
        "start": time(11, 15),
        "end": time(12, 45),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 8. Closing boundary with 30-minute transit buffer (21:45 end requires close >= 22:15)
    {
        "id": "S08_closing_boundary_with_30m_buffer",
        "category": "dinner",
        "budget": Decimal("25.00"),
        "tags": {"vegetarian"},
        "start": time(20, 0),
        "end": time(21, 45),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 9. Tight 0.6 km walking radius around Castle
    {
        "id": "S09_tight_0_6km_radius",
        "category": None,
        "budget": Decimal("30.00"),
        "tags": {"vegetarian"},
        "start": time(12, 0),
        "end": time(14, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 0.6,
        "expect_non_empty": True,
    },
    # 10. Expanded 3.0 km radius (includes Estrela Garden Bistro v_3409 at 2.35 km)
    {
        "id": "S10_expanded_3km_radius_lunch",
        "category": "lunch",
        "budget": Decimal("20.00"),
        "tags": {"vegetarian", "vegan"},
        "start": time(12, 0),
        "end": time(14, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 3.0,
        "expect_non_empty": True,
    },
    # 11. Belem anchor (38.6916, -9.2160) within 2.0 km (matches Belem venues only)
    {
        "id": "S11_belem_anchor_2km",
        "category": "dinner",
        "budget": Decimal("25.00"),
        "tags": {"vegetarian", "halal"},
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": True,
        "buffer_min": 30,
        "lat": 38.6916,
        "lng": -9.2160,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 12. Luxury budget ($200) allowing Michelin Belcanto (v_3396) late evening
    {
        "id": "S12_luxury_budget_200_evening",
        "category": "dinner",
        "budget": Decimal("200.00"),
        "tags": {"vegetarian", "gluten-free"},
        "start": time(19, 30),
        "end": time(22, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 13. Zero dietary restrictions (includes zero-tag Cervejaria Ramiro v_3397 when budget >= 52)
    {
        "id": "S13_no_dietary_restrictions_seafood_allowed",
        "category": "dinner",
        "budget": Decimal("60.00"),
        "tags": set(),
        "start": time(13, 0),
        "end": time(15, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 14. Lodging category under $35/night
    {
        "id": "S14_lodging_under_35",
        "category": "lodging",
        "budget": Decimal("35.00"),
        "tags": {"vegetarian", "vegan"},
        "start": None,
        "end": None,
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 15. Activity category in afternoon (15:00 - 17:00) near Castle
    {
        "id": "S15_afternoon_activity_near_castle",
        "category": "activity",
        "budget": Decimal("35.00"),
        "tags": {"vegetarian", "vegan", "gluten-free", "dairy-free"},
        "start": time(15, 0),
        "end": time(17, 0),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 16. Transit category under $10
    {
        "id": "S16_transit_under_10",
        "category": "transit",
        "budget": Decimal("10.00"),
        "tags": {"vegetarian", "kosher"},
        "start": time(9, 0),
        "end": time(10, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 17. All 7 dietary tags required simultaneously
    {
        "id": "S17_all_seven_dietary_tags_required",
        "category": "dinner",
        "budget": Decimal("35.00"),
        "tags": {
            "vegetarian",
            "vegan",
            "halal",
            "gluten-free",
            "kosher",
            "nut-free",
            "dairy-free",
        },
        "start": time(13, 0),
        "end": time(15, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 18. Unanchored city-wide query (includes Belem & Parque das Nacoes)
    {
        "id": "S18_unanchored_citywide_activities_and_tours",
        "category": "activity",
        "budget": Decimal("30.00"),
        "tags": {"vegetarian"},
        "start": time(11, 0),
        "end": time(14, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": None,
        "lng": None,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 19. Impossible budget ($3.00 ceiling) -> 0 eligible candidates
    {
        "id": "S19_impossible_budget_3_dollars",
        "category": "dinner",
        "budget": Decimal("3.00"),
        "tags": {"vegetarian"},
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": False,
    },
    # 20. Impossible hours (03:00 - 05:00 AM dinner) -> 0 eligible candidates
    {
        "id": "S20_impossible_hours_3am_dinner",
        "category": "dinner",
        "budget": Decimal("100.00"),
        "tags": {"vegetarian"},
        "start": time(3, 0),
        "end": time(5, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": False,
    },
    # 21. Impossible anchor location (middle of Atlantic Ocean 38.0, -10.5) -> 0 eligible
    {
        "id": "S21_impossible_ocean_anchor_2km",
        "category": "dinner",
        "budget": Decimal("100.00"),
        "tags": set(),
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": 38.0000,
        "lng": -10.5000,
        "radius_km": 2.0,
        "expect_non_empty": False,
    },
    # 22. Kosher dinner under $20 (only kosher dinner v_3394 costs $28) -> 0 eligible
    {
        "id": "S22_kosher_dinner_under_20_none_exist",
        "category": "dinner",
        "budget": Decimal("20.00"),
        "tags": {"kosher"},
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": False,
        "buffer_min": 0,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": False,
    },
    # 23. Halal dinner under $17 (matches Mouraria Halal Grill v_3393 at $16)
    {
        "id": "S23_halal_dinner_under_17",
        "category": "dinner",
        "budget": Decimal("17.00"),
        "tags": {"halal", "dairy-free"},
        "start": time(18, 0),
        "end": time(20, 0),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
    # 24. Guided tour in morning (10:00 - 12:00) with 30m buffer (09:30 - 12:30)
    {
        "id": "S24_morning_guided_tour_with_30m_buffer",
        "category": "tour",
        "budget": Decimal("20.00"),
        "tags": {"vegetarian", "vegan", "halal", "gluten-free"},
        "start": time(10, 0),
        "end": time(12, 0),
        "buffer": True,
        "buffer_min": 30,
        "lat": CASTLE_LAT,
        "lng": CASTLE_LNG,
        "radius_km": 2.0,
        "expect_non_empty": True,
    },
]


@pytest.mark.parametrize(
    "scenario",
    TWENTY_FOUR_CONSTRAINT_SCENARIOS,
    ids=[s["id"] for s in TWENTY_FOUR_CONSTRAINT_SCENARIOS],
)
def test_twenty_four_simulated_constraint_combinations_100_percent_compliance(
    db_session: Session,
    scenario: Dict[str, Any],
) -> None:
    """PRD Section 6.2 Acceptance Criterion 1: Assert 100% hard-constraint compliance across 24 scenarios."""
    seed_lisbon_destination(db_session)

    ctx = HardConstraintContext(
        budget_ceiling_override=scenario["budget"],
        required_dietary_tags=set(scenario["tags"]),
        requested_start_time=scenario["start"],
        requested_end_time=scenario["end"],
        apply_transit_buffer=scenario["buffer"],
        transit_buffer_minutes=scenario["buffer_min"],
        anchor_lat=scenario["lat"],
        anchor_lng=scenario["lng"],
        radius_km=scenario["radius_km"],
        require_proximity=(scenario["lat"] is not None and scenario["lng"] is not None),
        category=scenario["category"],
    )

    result = retrieve_filter_and_rank_for_destination(
        db=db_session,
        destination="Lisbon, Portugal",
        context=ctx,
        query=f"recommend {scenario['category'] or 'venue'} in Lisbon",
    )

    total_accounted = len(result.ranked_candidates) + len(result.rejected_venues)
    assert total_accounted == 20

    if scenario["expect_non_empty"]:
        assert len(result.ranked_candidates) >= 1
    else:
        assert len(result.ranked_candidates) == 0
        assert len(result.rejected_venues) == 20

    # Assert 100% hard-constraint compliance on every returned candidate
    for candidate in result.ranked_candidates:
        v = candidate.venue
        # 1. Category check
        if scenario["category"]:
            assert v.category == scenario["category"]

        # 2. Budget check
        assert Decimal(str(v.price_per_person)) <= scenario["budget"]

        # 3. Dietary superset check
        assert set(scenario["tags"]).issubset(set(v.dietary_tags))

        # 4. Operating hours + transit buffer check
        if scenario["start"] and scenario["end"]:
            buf = scenario["buffer_min"] if scenario["buffer"] else 0
            open_m = v.hours_open.hour * 60 + v.hours_open.minute
            close_m = v.hours_close.hour * 60 + v.hours_close.minute
            req_s = scenario["start"].hour * 60 + scenario["start"].minute - buf
            req_e = scenario["end"].hour * 60 + scenario["end"].minute + buf
            assert open_m <= req_s and close_m >= req_e

        # 5. Geographic proximity check
        if scenario["lat"] is not None and scenario["lng"] is not None:
            dist = haversine_distance_km(
                scenario["lat"], scenario["lng"], v.lat, v.lng
            )
            assert dist <= scenario["radius_km"]
            assert candidate.distance_km is not None
            assert candidate.distance_km <= scenario["radius_km"]

        # 6. Score bounds check
        assert 0.0 <= candidate.proximity_score <= 1.0
        assert 0.0 <= candidate.rating_score <= 1.0
        assert 0.0 <= candidate.budget_headroom_score <= 1.0
        assert 0.0 <= candidate.final_score <= 1.0

    # Assert every rejected venue has at least 1 structured rejection reason
    for rej in result.rejected_venues:
        assert len(rej.reasons) >= 1
        assert len(rej.reason_codes) >= 1


def test_multi_participant_dietary_and_budget_aggregation(
    db_session: Session,
) -> None:
    """Refinement #2: Verify dietary tags and budget ceilings aggregate across all trip members."""
    seed_lisbon_destination(db_session)

    # Create 3 participants with distinct dietary restrictions and budget ceilings:
    # Leader: vegetarian + gluten-free, ceiling $35
    # Planner 1: vegan + halal, ceiling $24
    # Planner 2: nut-free + dairy-free, ceiling $20
    leader = User(
        email="mp_leader@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Leader",
        role=UserRole.LEADER.value,
        budget_ceiling=Decimal("35.00"),
        dietary_tags=["vegetarian", "gluten-free"],
    )
    planner1 = User(
        email="mp_p1@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Planner 1",
        role=UserRole.PLANNER.value,
        budget_ceiling=Decimal("24.00"),
        dietary_tags=["vegan", "halal"],
    )
    planner2 = User(
        email="mp_p2@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Planner 2",
        role=UserRole.PLANNER.value,
        budget_ceiling=Decimal("20.00"),
        dietary_tags=["nut-free", "dairy-free"],
    )
    db_session.add_all([leader, planner1, planner2])
    db_session.flush()

    trip = Trip(
        name="Multi-Participant Dietary Trip",
        leader_user_id=leader.id,
        destination="Lisbon, Portugal",
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 14),
        total_budget=Decimal("900.00"),
    )
    db_session.add(trip)
    db_session.flush()

    db_session.add_all(
        [
            TripMembership(
                trip_id=trip.id,
                user_id=leader.id,
                room_role=UserRole.LEADER.value,
                personal_budget_ceiling=Decimal("35.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=planner1.id,
                room_role=UserRole.PLANNER.value,
                personal_budget_ceiling=Decimal("24.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=planner2.id,
                room_role=UserRole.PLANNER.value,
                personal_budget_ceiling=Decimal("20.00"),
            ),
        ]
    )

    castle_venue = db_session.scalar(
        select(Venue).where(Venue.external_id == "v_3395")
    )
    assert castle_venue is not None
    anchor_item = ItineraryItem(
        trip_id=trip.id,
        venue_id=castle_venue.id,
        pinned_by_user_id=leader.id,
        day_index=1,
        start_time=time(15, 0),
        end_time=time(17, 0),
    )
    db_session.add(anchor_item)
    db_session.commit()

    ctx = build_trip_constraint_context(
        db=db_session,
        trip=trip,
        anchor_item=anchor_item,
        requested_start_time=time(18, 0),
        requested_end_time=time(20, 0),
        category="dinner",
    )

    # Binding ceiling must be min(35, 24, 20) == 20.00
    assert ctx.effective_budget_ceiling == Decimal("20.00")
    # Union of all 3 participants' dietary requirements:
    assert ctx.normalized_required_tags == {
        "vegetarian",
        "gluten-free",
        "vegan",
        "halal",
        "nut-free",
        "dairy-free",
    }

    res = retrieve_filter_and_rank_for_destination(
        db=db_session,
        destination="Lisbon, Portugal",
        context=ctx,
        query="dinner near castle",
    )
    # Only Jardim Vegetariano do Chiado (v_3392, €19.00, 6 tags) satisfies all 3 members!
    # Taberna da Rua (v_3391, €22 > €20 and missing vegan/halal) and Alfama Kosher (v_3394, €28 > €20) are rejected.
    eligible_ids = [c.venue_id for c in res.ranked_candidates]
    assert eligible_ids == ["v_3392"]


def test_exact_40_30_30_ranking_formula_and_deterministic_tie_breaking() -> None:
    """Verify exact 0.40 * Proximity + 0.30 * Rating + 0.30 * Budget Headroom math and tie-breaking."""
    assert PROXIMITY_WEIGHT == 0.40
    assert RATING_WEIGHT == 0.30
    assert BUDGET_HEADROOM_WEIGHT == 0.30
    assert round(PROXIMITY_WEIGHT + RATING_WEIGHT + BUDGET_HEADROOM_WEIGHT, 6) == 1.0

    # Construct two synthetic venues at known distances, ratings, and prices
    # Anchor at (0.0, 0.0), radius = 2.0 km
    # Venue A: lat=0.0, lng=0.0 -> distance = 0.0 km -> proximity_score = 1.0
    #          rating = 4.0 -> rating_score = 4.0 / 5.0 = 0.80
    #          price = $20.00, ceiling = $40.00 -> headroom_score = (40 - 20) / 40 = 0.50
    #          Expected final_score = 0.40*(1.0) + 0.30*(0.80) + 0.30*(0.50) = 0.40 + 0.24 + 0.15 = 0.79
    venue_a = Venue(
        id="id_a",
        external_id="v_rank_a",
        destination="TestCity",
        name="Venue Alpha",
        category="dinner",
        price_per_person=Decimal("20.00"),
        hours_open=time(10, 0),
        hours_close=time(22, 0),
        lat=0.0,
        lng=0.0,
        rating=4.0,
    )

    ctx = HardConstraintContext(
        budget_ceiling_override=Decimal("40.00"),
        anchor_lat=0.0,
        anchor_lng=0.0,
        radius_km=2.0,
        require_proximity=True,
    )

    scored_a = score_candidate(venue_a, ctx, precomputed_distance_km=0.0)
    assert scored_a.proximity_score == 1.0
    assert scored_a.rating_score == 0.8
    assert scored_a.budget_headroom_score == 0.5
    assert scored_a.final_score == 0.79

    # Test deterministic tie-breaking when two venues have identical scores & prices
    venue_b1 = Venue(
        id="id_b1",
        external_id="v_tie_01",
        destination="TestCity",
        name="Tie Venue One",
        category="dinner",
        price_per_person=Decimal("25.00"),
        hours_open=time(10, 0),
        hours_close=time(22, 0),
        lat=0.0,
        lng=0.0,
        rating=4.5,
    )
    venue_b2 = Venue(
        id="id_b2",
        external_id="v_tie_02",
        destination="TestCity",
        name="Tie Venue Two",
        category="dinner",
        price_per_person=Decimal("25.00"),
        hours_open=time(10, 0),
        hours_close=time(22, 0),
        lat=0.0,
        lng=0.0,
        rating=4.5,
    )

    ranked_order_1 = rank_candidates([venue_b2, venue_b1], ctx)
    ranked_order_2 = rank_candidates([venue_b1, venue_b2], ctx)
    assert [c.venue_id for c in ranked_order_1] == ["v_tie_01", "v_tie_02"]
    assert [c.venue_id for c in ranked_order_2] == ["v_tie_01", "v_tie_02"]


def test_edge_cases_missing_coordinates_missing_ratings_overnight_hours_and_lexical_isolation() -> None:
    """Verify safe handling of missing coordinates/ratings/ceilings, overnight hours, and lexical isolation."""
    # 1. Missing rating and missing budget ceiling return 0.0 safely without raising
    assert compute_rating_score(None) == 0.0
    assert compute_rating_score(-1.0) == 0.0
    assert compute_budget_headroom_score(Decimal("20.00"), None) == 0.0
    assert compute_budget_headroom_score(Decimal("20.00"), Decimal("0.00")) == 0.0

    # 2. Missing coordinates on venue when proximity is active -> rejected with MISSING_VENUE_COORDINATES
    venue_no_coords = Venue(
        id="id_nocoord",
        external_id="v_nocoord",
        destination="TestCity",
        name="No Coords Bistro",
        category="dinner",
        price_per_person=Decimal("15.00"),
        hours_open=time(10, 0),
        hours_close=time(22, 0),
        lat=None,  # type: ignore[arg-type]
        lng=None,  # type: ignore[arg-type]
        rating=None,  # type: ignore[arg-type]
    )
    prox_score, dist = compute_proximity_score(
        venue_no_coords, CASTLE_LAT, CASTLE_LNG, 2.0
    )
    assert prox_score == 0.0
    assert dist is None

    ctx_prox = HardConstraintContext(
        anchor_lat=CASTLE_LAT,
        anchor_lng=CASTLE_LNG,
        radius_km=2.0,
        require_proximity=True,
    )
    res_no_coords = filter_candidates([venue_no_coords], ctx_prox)
    assert len(res_no_coords.eligible_venues) == 0
    assert "MISSING_VENUE_COORDINATES" in res_no_coords.rejected_venues[0].reason_codes

    # 3. Overnight operating hours (e.g. 18:00 to 02:00) contains late slot (23:00 to 01:00)
    overnight_venue = Venue(
        id="id_overnight",
        external_id="v_overnight",
        destination="TestCity",
        name="Late Night Jazz Club",
        category="activity",
        price_per_person=Decimal("20.00"),
        hours_open=time(18, 0),
        hours_close=time(2, 0),
        lat=CASTLE_LAT,
        lng=CASTLE_LNG,
        rating=4.5,
    )
    overnight_venue.dietary_tag_rows = [VenueDietaryTag(tag="vegetarian")]

    ctx_overnight = HardConstraintContext(
        budget_ceiling_override=Decimal("25.00"),
        required_dietary_tags={"vegetarian"},
        requested_start_time=time(23, 0),
        requested_end_time=time(1, 0),
    )
    res_overnight = filter_candidates([overnight_venue], ctx_overnight)
    assert len(res_overnight.eligible_venues) == 1

    # 4. Lexical isolation guarantee: a venue with 100% keyword match that violates a hard
    # constraint (e.g. price $165 > $25 ceiling) must NEVER enter ranked_candidates.
    expensive_exact_match = Venue(
        id="id_exp",
        external_id="v_expensive_match",
        destination="TestCity",
        name="Exact Keyword Match Secret Rooftop Dinner",
        category="dinner",
        price_per_person=Decimal("165.00"),
        hours_open=time(18, 0),
        hours_close=time(23, 0),
        lat=CASTLE_LAT,
        lng=CASTLE_LNG,
        rating=5.0,
        description="Exact Keyword Match Secret Rooftop Dinner",
    )
    expensive_exact_match.dietary_tag_rows = [VenueDietaryTag(tag="vegetarian")]

    pipeline_res = retrieve_filter_and_rank_venues(
        venues=[expensive_exact_match, overnight_venue],
        context=HardConstraintContext(
            budget_ceiling_override=Decimal("25.00"),
            required_dietary_tags={"vegetarian"},
        ),
        query="Exact Keyword Match Secret Rooftop Dinner",
    )
    assert [c.venue_id for c in pipeline_res.ranked_candidates] == ["v_overnight"]
    assert [r.venue_id for r in pipeline_res.rejected_venues] == ["v_expensive_match"]
    assert "BUDGET_CEILING_EXCEEDED" in pipeline_res.rejected_venues[0].reason_codes
