from enum import Enum

from app.core.security import UserRole


class TripStatus(str, Enum):
    """Trip Room lifecycle states per PRD Section 6.1 & 7.2.2."""

    DRAFTING = "drafting"
    LIVE = "live"
    FINALIZED = "finalized"
    LEADER_DISCONNECTED = "leader_disconnected"


class LifecycleStage(str, Enum):
    """Per-item board state machine stages per PRD Section 6.1."""

    DRAFTING = "drafting"
    VOTING = "voting"
    LOCKED = "locked"


class InvitationStatus(str, Enum):
    """Invitation lifecycle states for Trip Room invites."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    REVOKED = "revoked"


class SplitType(str, Enum):
    """Budget split calculation modes per PRD Section 3 & 6.2."""

    EVEN = "even"
    WEIGHTED = "weighted"
    CUSTOM = "custom"


class BudgetRecordType(str, Enum):
    """Types of trip budget ledger records."""

    ALLOCATION = "allocation"
    EXPENSE = "expense"
    ADJUSTMENT = "adjustment"


class MessageType(str, Enum):
    """Chat and system event discriminators per PRD Section 7.2.2."""

    CHAT = "chat"
    AI_ANSWER = "ai_answer"
    SYSTEM = "system"
    CONFLICT = "conflict"


__all__ = [
    "UserRole",
    "TripStatus",
    "LifecycleStage",
    "InvitationStatus",
    "SplitType",
    "BudgetRecordType",
    "MessageType",
]
