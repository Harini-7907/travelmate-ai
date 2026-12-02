"""Milestone 8.4.5: Unit & SQLite Fallback Regression Tests for PostGIS Spatial Integration.

Verifies:
- Spatial coordinate and radius validation (bounds, NaN/Inf, zero/negative).
- SQLite Haversine fallback in find_venues_within_radius & list_destination_venues.
- Preserved API response schema (VenueResponse.coordinates == {'lat', 'lng'}).
- Alembic revision 0005_postgis_spatial upgrade/downgrade compatibility on SQLite.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.ai_engine.constraints.matcher import haversine_distance_km
from app.ai_engine.rag.ingestion import seed_lisbon_destination
from app.core.exceptions import AppException
from app.services.collaboration_service import list_destination_venues
from app.services.spatial_service import (
    backfill_venue_coordinates,
    compute_postgis_distance_km,
    find_venues_within_radius,
    is_postgres_session,
    is_valid_coordinate_pair,
    validate_spatial_params,
)


def test_validate_spatial_params_accepts_valid_wgs84() -> None:
    lat, lng, rad = validate_spatial_params(38.7139, -9.1394, 2.0)
    assert lat == pytest.approx(38.7139)
    assert lng == pytest.approx(-9.1394)
    assert rad == pytest.approx(2.0)
    assert is_valid_coordinate_pair(0.0, 0.0) is True
    assert is_valid_coordinate_pair(-90.0, 180.0) is True
    assert is_valid_coordinate_pair(90.0, -180.0) is True


@pytest.mark.parametrize(
    "lat,lng,rad,expected_code",
    [
        (90.1, -9.13, 2.0, "INVALID_COORDINATES"),
        (-90.1, -9.13, 2.0, "INVALID_COORDINATES"),
        (38.71, 180.1, 2.0, "INVALID_COORDINATES"),
        (38.71, -180.1, 2.0, "INVALID_COORDINATES"),
        (float("nan"), -9.13, 2.0, "INVALID_COORDINATES"),
        (38.71, float("inf"), 2.0, "INVALID_COORDINATES"),
        (38.71, -9.13, 0.0, "INVALID_RADIUS"),
        (38.71, -9.13, -1.0, "INVALID_RADIUS"),
        (38.71, -9.13, float("nan"), "INVALID_RADIUS"),
        (38.71, -9.13, float("inf"), "INVALID_RADIUS"),
    ],
)
def test_validate_spatial_params_rejects_invalid_inputs(
    lat: float, lng: float, rad: float, expected_code: str
) -> None:
    with pytest.raises(AppException) as exc_info:
        validate_spatial_params(lat, lng, rad)
    assert exc_info.value.error_code == expected_code


def test_sqlite_fallback_spatial_radius_search_and_ordering(db_session: Session) -> None:
    assert is_postgres_session(db_session) is False
    seed_res = seed_lisbon_destination(db_session)
    assert seed_res.total_venues == 20

    # Backfill is a safe no-op on SQLite
    bf = backfill_venue_coordinates(db_session)
    assert bf["total_venues"] == 20
    assert bf["updated"] == 0

    anchor_lat, anchor_lng = 38.7139, -9.1394  # Taberna da Rua (v_3391)
    matches = find_venues_within_radius(
        db_session,
        latitude=anchor_lat,
        longitude=anchor_lng,
        radius_km=1.0,
        destination="Lisbon, Portugal",
    )
    assert len(matches) > 0
    # Verify sorted ascending by distance and first result is exact anchor venue
    distances = [d for _, d in matches]
    assert distances == sorted(distances)
    assert matches[0][0].external_id == "v_3391"
    assert matches[0][1] == pytest.approx(0.0, abs=1e-6)
    assert all(d <= 1.0 for d in distances)

    # Empty result in mid-Atlantic
    empty = find_venues_within_radius(
        db_session,
        latitude=38.7139,
        longitude=-25.0,
        radius_km=2.0,
        destination="Lisbon, Portugal",
    )
    assert empty == []

    # compute_postgis_distance_km falls back identically to haversine on SQLite
    d_fallback = compute_postgis_distance_km(db_session, 38.7139, -9.1394, 38.6916, -9.2160)
    d_hav = haversine_distance_km(38.7139, -9.1394, 38.6916, -9.2160)
    assert math.isclose(d_fallback, d_hav, rel_tol=1e-12)


def test_list_destination_venues_preserves_api_contract_with_near_filter(
    db_session: Session,
) -> None:
    seed_lisbon_destination(db_session)

    resp = list_destination_venues(
        db_session,
        destination="Lisbon, Portugal",
        near="38.7139,-9.1394",
        radius_km=1.5,
    )
    assert resp.destination == "Lisbon, Portugal"
    assert len(resp.venues) > 0
    first = resp.venues[0]
    assert first.venue_id == "v_3391"
    assert set(first.coordinates.keys()) == {"lat", "lng"}
    assert first.coordinates["lat"] == pytest.approx(38.7139)
    assert first.coordinates["lng"] == pytest.approx(-9.1394)

    # Invalid coordinate range rejected cleanly
    with pytest.raises(AppException) as exc_info:
        list_destination_venues(
            db_session,
            destination="Lisbon, Portugal",
            near="95.0,-9.1394",
            radius_km=2.0,
        )
    assert exc_info.value.error_code == "INVALID_COORDINATES"


def test_alembic_0005_postgis_spatial_sqlite_upgrade_and_downgrade(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config

    db_file = tmp_path / "alembic_0005_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parent.parent

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    engine = create_engine(db_url)
    try:
        command.upgrade(cfg, "0004_core_schema_parity")
        cols_0004 = {c["name"] for c in inspect(engine).get_columns("venue_metadata")}
        assert "coordinates" not in cols_0004

        command.upgrade(cfg, "0005_postgis_spatial")
        cols_0005 = {c["name"] for c in inspect(engine).get_columns("venue_metadata")}
        assert "coordinates" in cols_0005
        assert "lat" in cols_0005 and "lng" in cols_0005 and "embedding" in cols_0005

        command.downgrade(cfg, "0004_core_schema_parity")
        cols_down = {c["name"] for c in inspect(engine).get_columns("venue_metadata")}
        assert "coordinates" not in cols_down
        assert "lat" in cols_down and "lng" in cols_down and "embedding" in cols_down

        command.upgrade(cfg, "0005_postgis_spatial")
        cols_reup = {c["name"] for c in inspect(engine).get_columns("venue_metadata")}
        assert "coordinates" in cols_reup
    finally:
        engine.dispose()
