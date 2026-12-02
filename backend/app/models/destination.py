from __future__ import annotations

import uuid
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from geoalchemy2 import Geometry
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.collaboration import Interaction
    from app.models.itinerary import ItemVote, ItineraryItem
    from app.models.trip import Trip


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Destination(Base):
    """Curated travel destination with default coordinates, weather, and transit metadata."""

    __tablename__ = "destinations"
    __table_args__ = (
        CheckConstraint("default_lat >= -90 AND default_lat <= 90", name="valid_dest_lat"),
        CheckConstraint("default_lng >= -180 AND default_lng <= 180", name="valid_dest_lng"),
        Index("ix_destinations_name_country", "name", "country"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    default_lat: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    default_lng: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weather_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    transit_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    venues: Mapped[List["Venue"]] = relationship(
        "Venue", back_populates="destination_rel", cascade="all, delete-orphan"
    )
    trips: Mapped[List["Trip"]] = relationship(
        "Trip", back_populates="destination_rel"
    )


class Venue(Base):
    """Destination venue/activity/lodging metadata for RAG & hard-constraint filtering (PRD 7.2.2)."""

    __tablename__ = "venue_metadata"
    __table_args__ = (
        CheckConstraint("price_per_person >= 0", name="non_negative_venue_price"),
        CheckConstraint("lat >= -90 AND lat <= 90", name="valid_venue_lat"),
        CheckConstraint("lng >= -180 AND lng <= 180", name="valid_venue_lng"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="valid_venue_rating"),
        CheckConstraint("hours_open < hours_close", name="valid_venue_operating_hours"),
        Index("idx_venue_dest_coords", "destination", "lat", "lng"),
        Index("idx_venue_dest_category", "destination", "category"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    external_id: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    destination_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("destinations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    destination: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    price_per_person: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    hours_open: Mapped[time] = mapped_column(Time, nullable=False)
    hours_close: Mapped[time] = mapped_column(Time, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    coordinates: Mapped[Optional[Any]] = mapped_column(
        Text().with_variant(
            Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
            "postgresql",
        ),
        nullable=True,
        deferred=True,
    )
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=4.5)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    embedding: Mapped[Optional[List[float]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    destination_rel: Mapped[Optional["Destination"]] = relationship(
        "Destination", back_populates="venues"
    )
    dietary_tag_rows: Mapped[List["VenueDietaryTag"]] = relationship(
        "VenueDietaryTag", back_populates="venue", cascade="all, delete-orphan"
    )
    itinerary_items: Mapped[List["ItineraryItem"]] = relationship(
        "ItineraryItem", back_populates="venue"
    )
    item_votes: Mapped[List["ItemVote"]] = relationship(
        "ItemVote", back_populates="choice_venue"
    )
    interactions: Mapped[List["Interaction"]] = relationship(
        "Interaction", back_populates="venue"
    )

    @property
    def dietary_tags(self) -> List[str]:
        return [row.tag for row in self.dietary_tag_rows]


class VenueDietaryTag(Base):
    """Many-to-many dietary tag mapping for a venue (PRD Section 7.2.2)."""

    __tablename__ = "venue_dietary_tags"

    venue_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("venue_metadata.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)

    venue: Mapped["Venue"] = relationship("Venue", back_populates="dietary_tag_rows")
