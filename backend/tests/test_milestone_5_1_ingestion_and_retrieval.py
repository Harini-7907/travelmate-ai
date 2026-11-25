from datetime import time
import math
from typing import Dict, List, Tuple

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.rag import (
    LexicalHashingVectorizer,
    RetrievalVectorProvider,
    rank_venues_by_lexical_relevance,
    seed_lisbon_destination,
)
from app.models.destination import Destination, Venue
from app.schemas.auth import ALLOWED_DIETARY_TAGS


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _register_role(
    client: TestClient, email: str, role: str
) -> Tuple[str, Dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "displayName": f"User {role}",
        },
    )
    assert res.status_code == 201
    user_id = res.json()["user"]["id"]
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
        token = res.json()["accessToken"]
    return user_id, {"Authorization": f"Bearer {token}"}


def test_lisbon_dataset_coverage_and_idempotent_seeding(
    db_session: Session,
) -> None:
    """Verify Lisbon dataset covers all required dietary, budget, hours, and geo scenarios and seeds idempotently."""
    # First seed run inserts all 20 Lisbon venues
    first_seed = seed_lisbon_destination(db_session)
    assert first_seed.destination == "Lisbon, Portugal"
    assert first_seed.inserted_venues == 20
    assert first_seed.updated_venues == 0
    assert first_seed.total_venues == 20

    # Second seed run updates existing rows without creating duplicates
    second_seed = seed_lisbon_destination(db_session)
    assert second_seed.inserted_venues == 0
    assert second_seed.updated_venues == 20
    assert second_seed.total_venues == 20

    dest = db_session.scalar(
        select(Destination).where(Destination.slug == "lisbon-portugal")
    )
    assert dest is not None
    assert dest.currency == "EUR"
    assert "season" in dest.weather_metadata
    assert "defaultMode" in dest.transit_metadata

    venues = db_session.scalars(
        select(Venue).where(Venue.destination == "Lisbon, Portugal")
    ).all()
    assert len(venues) == 20

    # 1. Verify all 7 dietary tags are represented + at least one zero-tag venue
    observed_tags = set()
    zero_tag_venues = []
    for v in venues:
        tags = set(v.dietary_tags)
        observed_tags.update(tags)
        if not tags:
            zero_tag_venues.append(v.external_id)
        # Verify 384-dim lexical baseline vector is stored and L2-normalized
        assert v.embedding is not None
        assert len(v.embedding) == 384
        norm = math.sqrt(sum(x * x for x in v.embedding))
        assert 0.99 <= norm <= 1.01

    assert observed_tags == ALLOWED_DIETARY_TAGS
    assert "v_3397" in zero_tag_venues

    # 2. Verify budget tier diversity (low <= 10, mid ~ 20, luxury >= 150)
    prices = [float(v.price_per_person) for v in venues]
    assert any(p <= 10.0 for p in prices)
    assert any(18.0 <= p <= 25.0 for p in prices)
    assert any(p >= 150.0 for p in prices)

    # 3. Verify operating hour window diversity (morning-only, daytime-only, evening-only)
    assert any(v.hours_close <= time(14, 0) for v in venues)
    assert any(v.hours_open >= time(19, 0) for v in venues)
    assert any(
        v.hours_open <= time(11, 0) and v.hours_close >= time(22, 0) for v in venues
    )

    # 4. Verify geographic distance bands from Castelo de Sao Jorge anchor (38.7139, -9.1334)
    anchor_lat, anchor_lng = 38.7139, -9.1334
    distances = [
        _haversine_km(anchor_lat, anchor_lng, v.lat, v.lng) for v in venues
    ]
    assert any(d < 0.8 for d in distances)  # Close neighborhood walk
    assert any(0.8 <= d <= 2.0 for d in distances)  # Inside 2 km default radius
    assert any(2.0 < d <= 3.5 for d in distances)  # Just outside 2 km radius (Estrela)
    assert any(d > 5.5 for d in distances)  # Far districts (Belem / Parque das Nacoes)


def test_modular_lexical_retrieval_baseline_and_provider_extensibility(
    db_session: Session,
) -> None:
    """Verify 384-dim feature-hashing/TF-IDF lexical ranking and extensible provider interface."""
    seed_lisbon_destination(db_session)
    venues = db_session.scalars(
        select(Venue).where(Venue.destination == "Lisbon, Portugal")
    ).all()

    # Query 1: Vegan halal Mediterranean in Chiado
    ranked_vegan = rank_venues_by_lexical_relevance(
        "vegan halal mediterranean tasting plates in chiado", venues
    )
    assert ranked_vegan[0][0].external_id == "v_3392"
    assert ranked_vegan[0][1] > 0.25

    # Query 2: Live Fado performance in Bairro Alto
    ranked_fado = rank_venues_by_lexical_relevance(
        "candlelit live fado performance tasca in bairro alto", venues
    )
    assert ranked_fado[0][0].external_id == "v_3399"

    # Query 3: Moorish castle sunset tour
    ranked_castle = rank_venues_by_lexical_relevance(
        "hilltop moorish castle guided sunset tour", venues
    )
    assert ranked_castle[0][0].external_id == "v_3395"

    # Verify custom RetrievalVectorProvider extensibility
    class CustomMockProvider(RetrievalVectorProvider):
        @property
        def dimension(self) -> int:
            return 16

        def vectorize_text(self, text: str) -> List[float]:
            vec = [1.0 if "fado" in text.lower() else 0.1] * 16
            norm = math.sqrt(sum(x * x for x in vec))
            return [round(x / norm, 4) for x in vec]

    custom_provider = CustomMockProvider()
    custom_ranked = rank_venues_by_lexical_relevance(
        "fado", venues, provider=custom_provider
    )
    assert custom_ranked[0][0].external_id == "v_3399"
    assert LexicalHashingVectorizer().dimension == 384


def test_admin_destination_upload_validation_and_rbac(
    client: TestClient,
) -> None:
    """Verify Admin upload/seed RBAC and strict price, dietary tag, coordinate, and hours validation."""
    _, admin_headers = _register_role(client, "m51_admin@travelmate.ai", "admin")
    _, leader_headers = _register_role(client, "m51_leader@travelmate.ai", "leader")
    _, planner_headers = _register_role(client, "m51_planner@travelmate.ai", "planner")
    _, viewer_headers = _register_role(client, "m51_viewer@travelmate.ai", "viewer")

    # 1. Non-admins cannot call /seed or /upload (403)
    for headers in (viewer_headers, planner_headers, leader_headers):
        assert (
            client.post("/api/v1/admin/destinations/seed", headers=headers).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/admin/destinations/upload",
                headers=headers,
                json={"destination": "Porto, Portugal", "venues": []},
            ).status_code
            == 403
        )

    # 2. Admin can seed Lisbon dataset via endpoint
    seed_res = client.post("/api/v1/admin/destinations/seed", headers=admin_headers)
    assert seed_res.status_code == 200
    assert seed_res.json()["totalVenues"] == 20

    # 3. Invalid uploads are rejected with 422 VALIDATION_ERROR:
    base_venue = {
        "venueId": "v_test_1",
        "name": "Valid Bistro",
        "category": "dinner",
        "pricePerPerson": 25.0,
        "dietaryTags": ["vegetarian"],
        "hours": {"open": "11:00", "close": "22:00"},
        "coordinates": {"lat": 41.1579, "lng": -8.6291},
    }

    # 3a. Negative / zero price
    res_bad_price = client.post(
        "/api/v1/admin/destinations/upload",
        headers=admin_headers,
        json={
            "destination": "Porto, Portugal",
            "venues": [{**base_venue, "pricePerPerson": -5.0}],
        },
    )
    assert res_bad_price.status_code == 422

    # 3b. Unsupported dietary tag
    res_bad_tag = client.post(
        "/api/v1/admin/destinations/upload",
        headers=admin_headers,
        json={
            "destination": "Porto, Portugal",
            "venues": [{**base_venue, "dietaryTags": ["raw-carnivore-only"]}],
        },
    )
    assert res_bad_tag.status_code == 422

    # 3c. Out-of-range latitude/longitude
    res_bad_coords = client.post(
        "/api/v1/admin/destinations/upload",
        headers=admin_headers,
        json={
            "destination": "Porto, Portugal",
            "venues": [
                {**base_venue, "coordinates": {"lat": 105.0, "lng": -8.6291}}
            ],
        },
    )
    assert res_bad_coords.status_code == 422

    # 3d. Inverted operating hours (close <= open)
    res_bad_hours = client.post(
        "/api/v1/admin/destinations/upload",
        headers=admin_headers,
        json={
            "destination": "Porto, Portugal",
            "venues": [
                {**base_venue, "hours": {"open": "22:00", "close": "10:00"}}
            ],
        },
    )
    assert res_bad_hours.status_code == 422

    # 4. Valid Admin dataset upload succeeds (201 Created)
    res_valid = client.post(
        "/api/v1/admin/destinations/upload",
        headers=admin_headers,
        json={
            "destination": "Porto, Portugal",
            "country": "Portugal",
            "currency": "EUR",
            "venues": [base_venue],
        },
    )
    assert res_valid.status_code == 201
    assert res_valid.json()["insertedVenues"] == 1
    assert res_valid.json()["totalVenues"] == 1
