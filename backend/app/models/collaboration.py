from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import MessageType

if TYPE_CHECKING:
    from app.models.destination import Venue
    from app.models.trip import Trip
    from app.models.user import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ChatMessage(Base):
    """Trip Room chat, AI answer, system event, and conflict log (PRD Section 7.2.2)."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint(
            "msg_type IN ('chat', 'ai_answer', 'system', 'conflict')",
            name="valid_chat_msg_type",
        ),
        Index("idx_chat_trip_ts", "trip_id", "ts"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    msg_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=MessageType.CHAT.value
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(
        "metadata", JSON, nullable=False, default=dict
    )
    ts: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=lambda: int(time.time() * 1000)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="chat_messages")
    user: Mapped[Optional["User"]] = relationship("User", back_populates="chat_messages")


class Interaction(Base):
    """User-venue affinity interaction log feeding the hybrid recommendation engine (PRD Section 7.2.2)."""

    __tablename__ = "interactions"
    __table_args__ = (
        Index("idx_interactions_user_dest", "user_id", "destination", "category"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trip_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=True, index=True
    )
    venue_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("venue_metadata.id", ondelete="SET NULL"), nullable=True, index=True
    )
    destination: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    liked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    co_traveled_with: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="interactions")
    trip: Mapped[Optional["Trip"]] = relationship("Trip", back_populates="interactions")
    venue: Mapped[Optional["Venue"]] = relationship("Venue", back_populates="interactions")
