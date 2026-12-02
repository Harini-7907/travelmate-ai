"""PostGIS spatial query, coordinate backfill, and SQLite Haversine fallback service.

Milestone 8.4.5:
- Executes database-level PostGIS ST_DWithin radius filtering on PostgreSQL using
  SRID 4326 Point geometries cast to geography for accurate meter-based distances
  accelerated by the GiST index `idx_venue_metadata_coordinates_geog_gist`.
- Uses longitude as X and latitude as Y in ST_MakePoint(longitude, latitude).
- Preserves Haversine distance calculation as the reference implementation and
  automatic fallback for SQLite sessions.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from geoalchemy2 import Geography
from sqlalchemy import bindparam, cast, func, select, text
from sqlalchemy.orm import Session

from app.ai_engine.constraints.matcher import haversine_distance_km
from app.core.exceptions import AppException
from app.models.destination import Venue

MAX_RADIUS_KM = 20_050.0  # Half Earth circumference upper sanity bound


def is_postgres_session(db: Session) -> bool:
    """Return True if the active SQLAlchemy session is bound to PostgreSQL."""
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def is_valid_coordinate_pair(latitude: Optional[float], longitude: Optional[float]) -> bool:
    """Return True if latitude and longitude are finite WGS84 coordinates."""
    if latitude is None or longitude is None:
        return False
    try:
        lat_f = float(latitude)
        lng_f = float(longitude)
    except (TypeError, ValueError):
        return False
    return (
        math.isfinite(lat_f)
        and math.isfinite(lng_f)
        and -90.0 <= lat_f <= 90.0
        and -180.0 <= lng_f <= 180.0
    )


def validate_spatial_params(
    latitude: float,
    longitude: float,
    radius_km: float,
) -> Tuple[float, float, float]:
    """Validate WGS84 anchor coordinates and radius in kilometers."""
    try:
        lat_f = float(latitude)
        lng_f = float(longitude)
    except (TypeError, ValueError) as exc:
        raise AppException(
            message="Latitude and longitude must be valid numeric values.",
            error_code="INVALID_COORDINATES",
        ) from exc

    if not (math.isfinite(lat_f) and -90.0 <= lat_f <= 90.0):
        raise AppException(
            message=f"Invalid latitude '{latitude}'. Must be a finite number between -90 and 90.",
            error_code="INVALID_COORDINATES",
        )
    if not (math.isfinite(lng_f) and -180.0 <= lng_f <= 180.0):
        raise AppException(
            message=f"Invalid longitude '{longitude}'. Must be a finite number between -180 and 180.",
            error_code="INVALID_COORDINATES",
        )

    try:
        rad_f = float(radius_km)
    except (TypeError, ValueError) as exc:
        raise AppException(
            message="Radius must be a valid numeric value in kilometers.",
            error_code="INVALID_RADIUS",
        ) from exc

    if not (math.isfinite(rad_f) and 0.0 < rad_f <= MAX_RADIUS_KM):
        raise AppException(
            message=(
                f"Invalid radius '{radius_km}'. Must be a finite number strictly greater than 0 "
                f"and at most {MAX_RADIUS_KM:.0f} km."
            ),
            error_code="INVALID_RADIUS",
        )

    return lat_f, lng_f, rad_f


def build_point_expression(longitude: float, latitude: float) -> Any:
    """Build a parameterized PostGIS ST_SetSRID(ST_MakePoint(lng, lat), 4326) expression."""
    if not is_valid_coordinate_pair(latitude, longitude):
        raise AppException(
            message="Cannot construct spatial Point from invalid coordinates.",
            error_code="INVALID_COORDINATES",
        )
    return func.ST_SetSRID(func.ST_MakePoint(float(longitude), float(latitude)), 4326)


def backfill_venue_coordinates(
    db: Session,
    *,
    only_missing: bool = True,
    commit: bool = True,
) -> Dict[str, int]:
    """Idempotently backfill `venue_metadata.coordinates` from `lng` and `lat` on PostgreSQL.

    Uses `ST_SetSRID(ST_MakePoint(lng, lat), 4326)` and safely skips rows with NULL or
    out-of-range coordinates.
    """
    if not is_postgres_session(db):
        total = int(db.scalar(select(func.count()).select_from(Venue)) or 0)
        return {
            "total_venues": total,
            "updated": 0,
            "skipped_existing": 0,
            "skipped_invalid": 0,
            "total_with_coordinates": 0,
        }

    total_venues = int(db.scalar(select(func.count()).select_from(Venue)) or 0)
    skipped_invalid = int(
        db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM venue_metadata
                WHERE lat IS NULL
                   OR lng IS NULL
                   OR lat < -90 OR lat > 90
                   OR lng < -180 OR lng > 180
                """
            )
        ).scalar_one()
    )
    already_populated = int(
        db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM venue_metadata
                WHERE coordinates IS NOT NULL
                """
            )
        ).scalar_one()
    )

    where_missing = "AND coordinates IS NULL" if only_missing else ""
    update_sql = text(
        f"""
        UPDATE venue_metadata
        SET coordinates = ST_SetSRID(ST_MakePoint(lng, lat), 4326)
        WHERE lat IS NOT NULL
          AND lng IS NOT NULL
          AND lat >= -90 AND lat <= 90
          AND lng >= -180 AND lng <= 180
          {where_missing}
        """
    )
    res = db.execute(update_sql)
    updated_count = int(res.rowcount or 0)

    if commit:
        db.commit()

    total_with_coordinates = int(
        db.execute(
            text("SELECT COUNT(*) FROM venue_metadata WHERE coordinates IS NOT NULL")
        ).scalar_one()
    )
    return {
        "total_venues": total_venues,
        "updated": updated_count,
        "skipped_existing": already_populated if only_missing else 0,
        "skipped_invalid": skipped_invalid,
        "total_with_coordinates": total_with_coordinates,
    }


def find_venues_within_radius(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    radius_km: float,
    destination: Optional[str] = None,
    category: Optional[str] = None,
) -> List[Tuple[Venue, float]]:
    """Find venues within `radius_km` of `(latitude, longitude)`, sorted by ascending distance.

    - On PostgreSQL: executes database-level PostGIS filtering using
      `ST_DWithin(coordinates::geography, ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography, :radius_meters)`
      so the full venue catalog is never loaded into Python for radius filtering.
    - On SQLite: falls back cleanly to Python Haversine distance filtering.
    """
    lat_f, lng_f, rad_km = validate_spatial_params(latitude, longitude, radius_km)
    radius_meters = rad_km * 1000.0

    if is_postgres_session(db):
        # Parameterized PostGIS geography expressions matching idx_venue_metadata_coordinates_geog_gist
        anchor_geog = cast(
            func.ST_SetSRID(
                func.ST_MakePoint(
                    bindparam("longitude", lng_f),
                    bindparam("latitude", lat_f),
                ),
                4326,
            ),
            Geography,
        )
        venue_geog = cast(Venue.coordinates, Geography)
        distance_km_expr = (func.ST_Distance(venue_geog, anchor_geog) / 1000.0).label(
            "distance_km"
        )

        stmt = (
            select(Venue, distance_km_expr)
            .where(Venue.coordinates.is_not(None))
            .where(
                func.ST_DWithin(
                    venue_geog,
                    anchor_geog,
                    bindparam("radius_meters", radius_meters),
                )
            )
            .order_by(distance_km_expr.asc(), Venue.id.asc())
        )
        if destination and destination.strip():
            stmt = stmt.where(
                func.lower(Venue.destination) == destination.strip().lower()
            )
        if category and category.strip():
            stmt = stmt.where(func.lower(Venue.category) == category.strip().lower())

        rows = db.execute(stmt).all()
        return [(venue, float(dist_km)) for venue, dist_km in rows]

    # SQLite fallback: Haversine distance filtering
    stmt = select(Venue)
    if destination and destination.strip():
        stmt = stmt.where(func.lower(Venue.destination) == destination.strip().lower())
    if category and category.strip():
        stmt = stmt.where(func.lower(Venue.category) == category.strip().lower())

    venues = db.scalars(stmt).all()
    matches: List[Tuple[Venue, float]] = []
    for v in venues:
        if not is_valid_coordinate_pair(v.lat, v.lng):
            continue
        dist_km = haversine_distance_km(lat_f, lng_f, v.lat, v.lng)
        if dist_km <= rad_km:
            matches.append((v, dist_km))
    matches.sort(key=lambda pair: (pair[1], pair[0].id))
    return matches


def compute_postgis_distance_km(
    db: Session,
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    """Compute spheroidal distance in kilometers via PostGIS ST_Distance(::geography)."""
    if not is_valid_coordinate_pair(lat1, lng1) or not is_valid_coordinate_pair(lat2, lng2):
        raise AppException(
            message="Invalid coordinates supplied for distance computation.",
            error_code="INVALID_COORDINATES",
        )
    if not is_postgres_session(db):
        return haversine_distance_km(lat1, lng1, lat2, lng2)

    dist_m = db.execute(
        text(
            """
            SELECT ST_Distance(
                ST_SetSRID(ST_MakePoint(:lng1, :lat1), 4326)::geography,
                ST_SetSRID(ST_MakePoint(:lng2, :lat2), 4326)::geography
            )
            """
        ),
        {"lat1": float(lat1), "lng1": float(lng1), "lat2": float(lat2), "lng2": float(lng2)},
    ).scalar_one()
    return float(dist_m) / 1000.0
