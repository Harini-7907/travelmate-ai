from __future__ import annotations

import secrets
import string
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import UserRole
from app.database.base import Base
from app.models.enums import InvitationStatus, TripStatus

if TYPE_CHECKING:
    from app.models.budget import BudgetRecord
    from app.models.collaboration import ChatMessage, Interaction
    from app.models.destination import Destination
    from app.models.itinerary import ItineraryItem
    from app.models.user import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def generate_invite_code() -> str:
    """Generate a unique PRD-formatted room invite code such as 'AB-7Q2K'."""
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"AB-{suffix}"


class Trip(Base):
    """Collaborative Trip War Room entity (PRD Section 7.2.2)."""

    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint(
            "status IN ('drafting', 'live', 'finalized', 'leader_disconnected')",
            name="valid_trip_status",
        ),
        CheckConstraint("total_budget >= 0", name="non_negative_trip_budget"),
        CheckConstraint("max_participants >= 1 AND max_participants <= 50", name="valid_room_capacity"),
        CheckConstraint("start_date <= end_date", name="valid_trip_date_range"),
        Index("ix_trips_leader_status", "leader_user_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Group Trip"
    )
    invite_code: Mapped[str] = mapped_column(
        String(16), unique=True, nullable=False, default=generate_invite_code, index=True
    )
    leader_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    destination_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("destinations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    destination: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TripStatus.DRAFTING.value, index=True
    )
    max_participants: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    # Relationships
    leader: Mapped["User"] = relationship("User", back_populates="led_trips")
    destination_rel: Mapped[Optional["Destination"]] = relationship(
        "Destination", back_populates="trips"
    )
    memberships: Mapped[List["TripMembership"]] = relationship(
        "TripMembership", back_populates="trip", cascade="all, delete-orphan"
    )
    invitations: Mapped[List["Invitation"]] = relationship(
        "Invitation", back_populates="trip", cascade="all, delete-orphan"
    )
    itinerary_items: Mapped[List["ItineraryItem"]] = relationship(
        "ItineraryItem", back_populates="trip", cascade="all, delete-orphan"
    )
    budget_records: Mapped[List["BudgetRecord"]] = relationship(
        "BudgetRecord", back_populates="trip", cascade="all, delete-orphan"
    )
    chat_messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage", back_populates="trip", cascade="all, delete-orphan"
    )
    interactions: Mapped[List["Interaction"]] = relationship(
        "Interaction", back_populates="trip", cascade="all, delete-orphan"
    )


class TripMembership(Base):
    """Trip participant membership, room-scoped RBAC role, and budget weight share."""

    __tablename__ = "trip_participants"
    __table_args__ = (
        CheckConstraint(
            "room_role IN ('viewer', 'planner', 'leader', 'admin')",
            name="valid_trip_room_role",
        ),
        CheckConstraint("weight_share > 0", name="positive_weight_share"),
        CheckConstraint(
            "personal_budget_ceiling IS NULL OR personal_budget_ceiling >= 0",
            name="non_negative_personal_ceiling",
        ),
        Index("ix_trip_participants_role", "trip_id", "room_role"),
    )

    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    room_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UserRole.PLANNER.value
    )
    personal_budget_ceiling: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    weight_share: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("1.0000")
    )
    is_muted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="memberships")
    user: Mapped["User"] = relationship("User", back_populates="memberships")


class Invitation(Base):
    """Trip Room invitation link/code record with assigned initial role (PRD Section 5.1 & 6.1)."""

    __tablename__ = "trip_invitations"
    __table_args__ = (
        CheckConstraint(
            "assigned_role IN ('viewer', 'planner', 'leader')",
            name="valid_invitation_assigned_role",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'expired', 'revoked')",
            name="valid_invitation_status",
        ),
        Index("ix_trip_invitations_trip_status", "trip_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invited_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    invitee_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    token: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, default=lambda: secrets.token_urlsafe(24), index=True
    )
    assigned_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UserRole.PLANNER.value
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=InvitationStatus.PENDING.value
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="invitations")
    invited_by: Mapped["User"] = relationship(
        "User", foreign_keys=[invited_by_user_id], back_populates="sent_invitations"
    )
