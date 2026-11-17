from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import BudgetRecordType, SplitType

if TYPE_CHECKING:
    from app.models.itinerary import ItineraryItem
    from app.models.trip import Trip
    from app.models.user import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BudgetRecord(Base):
    """Authoritative trip budget ledger record for deterministic reconciliation (PRD Section 1.3 & 6.2)."""

    __tablename__ = "budget_records"
    __table_args__ = (
        CheckConstraint(
            "record_type IN ('allocation', 'expense', 'adjustment')",
            name="valid_budget_record_type",
        ),
        CheckConstraint(
            "split_type IN ('even', 'weighted', 'custom')",
            name="valid_budget_record_split_type",
        ),
        CheckConstraint("total_amount >= 0", name="non_negative_budget_record_amount"),
        Index("ix_budget_records_trip_category", "trip_id", "category"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    itinerary_item_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("itinerary_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    recorded_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    record_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=BudgetRecordType.EXPENSE.value
    )
    split_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SplitType.EVEN.value
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="budget_records")
    itinerary_item: Mapped[Optional["ItineraryItem"]] = relationship(
        "ItineraryItem", back_populates="budget_records"
    )
    recorded_by: Mapped[Optional["User"]] = relationship(
        "User", back_populates="budget_records"
    )
    splits: Mapped[List["BudgetSplit"]] = relationship(
        "BudgetSplit", back_populates="budget_record", cascade="all, delete-orphan"
    )


class BudgetSplit(Base):
    """Per-person exact Decimal allocation for an itinerary item or budget record."""

    __tablename__ = "budget_splits"
    __table_args__ = (
        CheckConstraint("allocated_amount >= 0", name="non_negative_split_amount"),
        CheckConstraint("weight_used > 0", name="positive_split_weight"),
        Index("ix_budget_splits_user_item", "user_id", "itinerary_item_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    budget_record_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("budget_records.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    itinerary_item_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("itinerary_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    weight_used: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("1.0000")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    budget_record: Mapped[Optional["BudgetRecord"]] = relationship(
        "BudgetRecord", back_populates="splits"
    )
    itinerary_item: Mapped[Optional["ItineraryItem"]] = relationship(
        "ItineraryItem", back_populates="budget_splits"
    )
    user: Mapped["User"] = relationship("User", back_populates="budget_splits")
