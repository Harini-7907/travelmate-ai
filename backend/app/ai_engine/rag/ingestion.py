from datetime import time
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai_engine.rag.retriever import (
    RetrievalVectorProvider,
    build_venue_document_text,
    default_lexical_vectorizer,
)
from app.models.destination import Destination, Venue, VenueDietaryTag
from app.schemas.auth import ALLOWED_DIETARY_TAGS
from app.services.spatial_service import build_point_expression, is_postgres_session


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "destination"


class CoordinatesSpec(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class OperatingHoursSpec(BaseModel):
    open: time
    close: time

    @model_validator(mode="after")
    def validate_open_before_close(self) -> "OperatingHoursSpec":
        if self.close <= self.open:
            raise ValueError("Operating hours 'close' must be strictly after 'open'.")
        return self


class VenueDatasetEntry(BaseModel):
    """Validated venue entry inside a destination dataset upload (PRD Section 6.3)."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId", min_length=1, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    category: str = Field(..., min_length=2, max_length=64)
    price_per_person: Decimal = Field(
        ..., alias="pricePerPerson", gt=Decimal("0.00")
    )
    rating: float = Field(default=4.5, ge=0.0, le=5.0)
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    hours: OperatingHoursSpec
    coordinates: CoordinatesSpec
    description: str = Field(default="", max_length=2000)

    @field_validator("dietary_tags")
    @classmethod
    def validate_dietary_tag_vocabulary(cls, tags: List[str]) -> List[str]:
        normalized: List[str] = []
        for tag in tags:
            clean = tag.strip().lower()
            if clean not in ALLOWED_DIETARY_TAGS:
                raise ValueError(
                    f"Unsupported dietary tag '{tag}'. Allowed vocabulary: "
                    f"{sorted(ALLOWED_DIETARY_TAGS)}"
                )
            if clean not in normalized:
                normalized.append(clean)
        return normalized


class DestinationDatasetUploadRequest(BaseModel):
    """Schema for validating and uploading a destination venue/lodging dataset (PRD Section 6.3)."""

    model_config = ConfigDict(populate_by_name=True)

    destination: str = Field(..., min_length=2, max_length=160)
    country: str = Field(default="", max_length=120)
    currency: str = Field(default="EUR", min_length=3, max_length=10)
    default_coordinates: CoordinatesSpec = Field(
        default_factory=lambda: CoordinatesSpec(lat=38.7223, lng=-9.1393),
        alias="defaultCoordinates",
    )
    weather_metadata: Dict[str, Any] = Field(
        default_factory=dict, alias="weatherMetadata"
    )
    transit_metadata: Dict[str, Any] = Field(
        default_factory=dict, alias="transitMetadata"
    )
    description: Optional[str] = Field(default=None, max_length=2000)
    venues: List[VenueDatasetEntry] = Field(..., min_length=1)


class DestinationDatasetUploadResponse(BaseModel):
    """Summary returned after idempotent ingestion of a destination dataset."""

    model_config = ConfigDict(populate_by_name=True)

    destination_id: str = Field(..., alias="destinationId")
    destination: str
    slug: str
    inserted_venues: int = Field(..., alias="insertedVenues")
    updated_venues: int = Field(..., alias="updatedVenues")
    total_venues: int = Field(..., alias="totalVenues")


def ingest_destination_dataset(
    db: Session,
    payload: DestinationDatasetUploadRequest,
    vectorizer: Optional[RetrievalVectorProvider] = None,
) -> DestinationDatasetUploadResponse:
    """Idempotently ingest a destination and its venues into the database with lexical vectors."""
    provider = vectorizer or default_lexical_vectorizer
    dest_name = payload.destination.strip()
    slug = _slugify(dest_name)

    country = payload.country.strip()
    if not country and "," in dest_name:
        country = dest_name.split(",")[-1].strip()

    destination_row = db.scalar(
        select(Destination).where(
            or_(
                func.lower(Destination.name) == dest_name.lower(),
                Destination.slug == slug,
            )
        )
    )
    if destination_row is None:
        destination_row = Destination(
            slug=slug,
            name=dest_name,
            country=country,
            currency=payload.currency.strip().upper(),
            default_lat=payload.default_coordinates.lat,
            default_lng=payload.default_coordinates.lng,
            weather_metadata=payload.weather_metadata,
            transit_metadata=payload.transit_metadata,
            description=payload.description,
        )
        db.add(destination_row)
        db.flush()
    else:
        destination_row.name = dest_name
        destination_row.country = country or destination_row.country
        destination_row.currency = payload.currency.strip().upper()
        destination_row.default_lat = payload.default_coordinates.lat
        destination_row.default_lng = payload.default_coordinates.lng
        destination_row.weather_metadata = payload.weather_metadata
        destination_row.transit_metadata = payload.transit_metadata
        if payload.description is not None:
            destination_row.description = payload.description
        db.add(destination_row)
        db.flush()

    inserted_count = 0
    updated_count = 0
    use_postgis = is_postgres_session(db)

    for entry in payload.venues:
        venue = db.scalar(
            select(Venue).where(
                or_(
                    Venue.external_id == entry.venue_id,
                    (
                        (func.lower(Venue.destination) == dest_name.lower())
                        & (func.lower(Venue.name) == entry.name.strip().lower())
                    ),
                )
            )
        )

        if venue is None:
            venue = Venue(
                external_id=entry.venue_id,
                destination_id=destination_row.id,
                destination=dest_name,
                name=entry.name.strip(),
                category=entry.category.strip().lower(),
                price_per_person=entry.price_per_person,
                hours_open=entry.hours.open,
                hours_close=entry.hours.close,
                lat=entry.coordinates.lat,
                lng=entry.coordinates.lng,
                coordinates=(
                    build_point_expression(entry.coordinates.lng, entry.coordinates.lat)
                    if use_postgis
                    else None
                ),
                rating=entry.rating,
                description=entry.description.strip(),
            )
            venue.dietary_tag_rows = [
                VenueDietaryTag(tag=t) for t in entry.dietary_tags
            ]
            db.add(venue)
            db.flush()
            venue.embedding = provider.vectorize_text(build_venue_document_text(venue))
            inserted_count += 1
        else:
            venue.external_id = entry.venue_id
            venue.destination_id = destination_row.id
            venue.destination = dest_name
            venue.name = entry.name.strip()
            venue.category = entry.category.strip().lower()
            venue.price_per_person = entry.price_per_person
            venue.hours_open = entry.hours.open
            venue.hours_close = entry.hours.close
            venue.lat = entry.coordinates.lat
            venue.lng = entry.coordinates.lng
            if use_postgis:
                venue.coordinates = build_point_expression(
                    entry.coordinates.lng, entry.coordinates.lat
                )
            venue.rating = entry.rating
            venue.description = entry.description.strip()
            venue.dietary_tag_rows.clear()
            db.flush()
            venue.dietary_tag_rows = [
                VenueDietaryTag(tag=t) for t in entry.dietary_tags
            ]
            db.flush()
            venue.embedding = provider.vectorize_text(build_venue_document_text(venue))
            updated_count += 1

    db.commit()
    total_venues = int(
        db.scalar(
            select(func.count())
            .select_from(Venue)
            .where(func.lower(Venue.destination) == dest_name.lower())
        )
        or 0
    )

    return DestinationDatasetUploadResponse(
        destinationId=destination_row.id,
        destination=dest_name,
        slug=destination_row.slug,
        insertedVenues=inserted_count,
        updatedVenues=updated_count,
        totalVenues=total_venues,
    )


def resolve_destinations_data_dir() -> Path:
    """Resolve the repository's data/destinations directory."""
    backend_root = Path(__file__).resolve().parents[3]
    repo_root = backend_root.parent
    candidate = repo_root / "data" / "destinations"
    if candidate.exists():
        return candidate
    # Fallback inside Docker container (/app/data/destinations)
    docker_candidate = backend_root / "data" / "destinations"
    return docker_candidate


def seed_destination_file(
    db: Session,
    file_path: Path,
    vectorizer: Optional[RetrievalVectorProvider] = None,
) -> DestinationDatasetUploadResponse:
    """Load, validate, and idempotently ingest a local JSON destination file."""
    raw_data = json.loads(file_path.read_text(encoding="utf-8"))
    validated = DestinationDatasetUploadRequest.model_validate(raw_data)
    return ingest_destination_dataset(db, validated, vectorizer=vectorizer)


def seed_lisbon_destination(
    db: Session,
    vectorizer: Optional[RetrievalVectorProvider] = None,
) -> DestinationDatasetUploadResponse:
    """Seed the authoritative Lisbon destination dataset idempotently."""
    lisbon_path = resolve_destinations_data_dir() / "lisbon.json"
    return seed_destination_file(db, lisbon_path, vectorizer=vectorizer)
