from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import UserRole
from app.database.base import Base

if TYPE_CHECKING:
    from app.models.budget import BudgetRecord, BudgetSplit
    from app.models.collaboration import ChatMessage, Interaction
    from app.models.itinerary import ItemVote, ItineraryItem
    from app.models.trip import Invitation, Trip, TripMembership


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Registered platform user with 4-tier RBAC role and travel preferences."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('viewer', 'planner', 'leader', 'admin')",
            name="valid_user_role",
        ),
        CheckConstraint("budget_ceiling >= 0", name="non_negative_user_budget_ceiling"),
        Index("ix_users_email_role", "email", "role"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UserRole.PLANNER.value, index=True
    )
    budget_ceiling: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("500.00")
    )
    dietary_tags: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    # Relationships
    led_trips: Mapped[List["Trip"]] = relationship(
        "Trip", back_populates="leader", cascade="all, delete-orphan"
    )
    memberships: Mapped[List["TripMembership"]] = relationship(
        "TripMembership", back_populates="user", cascade="all, delete-orphan"
    )
    sent_invitations: Mapped[List["Invitation"]] = relationship(
        "Invitation",
        foreign_keys="Invitation.invited_by_user_id",
        back_populates="invited_by",
        cascade="all, delete-orphan",
    )
    pinned_items: Mapped[List["ItineraryItem"]] = relationship(
        "ItineraryItem", back_populates="pinned_by"
    )
    votes_cast: Mapped[List["ItemVote"]] = relationship(
        "ItemVote", back_populates="user", cascade="all, delete-orphan"
    )
    budget_records: Mapped[List["BudgetRecord"]] = relationship(
        "BudgetRecord", back_populates="recorded_by"
    )
    budget_splits: Mapped[List["BudgetSplit"]] = relationship(
        "BudgetSplit", back_populates="user", cascade="all, delete-orphan"
    )
    chat_messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage", back_populates="user"
    )
    interactions: Mapped[List["Interaction"]] = relationship(
        "Interaction", back_populates="user", cascade="all, delete-orphan"
    )
