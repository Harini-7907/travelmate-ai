from __future__ import annotations

import uuid
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import LifecycleStage, SplitType

if TYPE_CHECKING:
    from app.models.budget import BudgetRecord, BudgetSplit
    from app.models.destination import Venue
    from app.models.trip import Trip
    from app.models.user import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ItineraryItem(Base):
    """Pinned activity/lodging card on the Trip War Room canvas with optimistic concurrency."""

    __tablename__ = "itinerary_items"
    __table_args__ = (
        CheckConstraint(
            "lifecycle_stage IN ('drafting', 'voting', 'locked')",
            name="valid_item_lifecycle_stage",
        ),
        CheckConstraint(
            "split_type IN ('even', 'weighted', 'custom')",
            name="valid_item_split_type",
        ),
        CheckConstraint("day_index >= 0", name="non_negative_day_index"),
        CheckConstraint("position_version >= 1", name="positive_position_version"),
        CheckConstraint("start_time < end_time", name="valid_item_time_slot"),
        Index("idx_itinerary_trip_day", "trip_id", "day_index", "start_time"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    venue_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("venue_metadata.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pinned_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    day_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    lifecycle_stage: Mapped[str] = mapped_column(
        String(32), nullable=False, default=LifecycleStage.DRAFTING.value, index=True
    )
    position_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    split_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SplitType.EVEN.value
    )
    custom_cost_override: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    vote_closes_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="itinerary_items")
    venue: Mapped["Venue"] = relationship("Venue", back_populates="itinerary_items")
    pinned_by: Mapped[Optional["User"]] = relationship("User", back_populates="pinned_items")
    votes: Mapped[List["ItemVote"]] = relationship(
        "ItemVote", back_populates="itinerary_item", cascade="all, delete-orphan"
    )
    budget_records: Mapped[List["BudgetRecord"]] = relationship(
        "BudgetRecord", back_populates="itinerary_item", cascade="all, delete-orphan"
    )
    budget_splits: Mapped[List["BudgetSplit"]] = relationship(
        "BudgetSplit", back_populates="itinerary_item", cascade="all, delete-orphan"
    )


class ItemVote(Base):
    """Single vote per user per contested itinerary item (composite PK per PRD Section 7.2.2)."""

    __tablename__ = "item_votes"

    itinerary_item_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("itinerary_items.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    choice_venue_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("venue_metadata.id", ondelete="CASCADE"),
        nullable=True,
    )
    cast_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    itinerary_item: Mapped["ItineraryItem"] = relationship(
        "ItineraryItem", back_populates="votes"
    )
    user: Mapped["User"] = relationship("User", back_populates="votes_cast")
    choice_venue: Mapped[Optional["Venue"]] = relationship(
        "Venue", back_populates="item_votes"
    )
