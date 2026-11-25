from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.core.security import UserRole


class SessionMetricsSchema(BaseModel):
    """Planning duration, peak concurrency estimate, and session activity counts."""

    model_config = ConfigDict(populate_by_name=True)

    planning_started_at: datetime = Field(..., alias="planningStartedAt")
    finalized_at: Optional[datetime] = Field(default=None, alias="finalizedAt")
    planning_duration_seconds: int = Field(..., alias="planningDurationSeconds")
    planning_duration_formatted: str = Field(..., alias="planningDurationFormatted")
    is_session_active: bool = Field(..., alias="isSessionActive")
    historical_peak_concurrent_planners: int = Field(
        ..., alias="historicalPeakConcurrentPlanners"
    )
    concurrency_estimate_method: str = Field(
        default="5_minute_sliding_inactivity_window",
        alias="concurrencyEstimateMethod",
    )
    live_active_planners: int = Field(default=0, alias="liveActivePlanners")
    total_participants: int = Field(..., alias="totalParticipants")
    total_itinerary_items: int = Field(..., alias="totalItineraryItems")
    total_chat_messages: int = Field(..., alias="totalChatMessages")


class AIConciergeUsageMetricsSchema(BaseModel):
    """Aggregated volume and performance of actual user-submitted AI Concierge questions."""

    model_config = ConfigDict(populate_by_name=True)

    total_user_questions: int = Field(..., alias="totalUserQuestions")
    unique_question_askers: int = Field(..., alias="uniqueQuestionAskers")
    avg_response_latency_ms: float = Field(..., alias="avgResponseLatencyMs")
    deduplication_method: str = Field(
        default="request_id_or_5s_window_approximation",
        alias="deduplicationMethod",
    )
    categories_queried: Dict[str, int] = Field(
        default_factory=dict, alias="categoriesQueried"
    )


class ConflictTypeCountsSchema(BaseModel):
    """Conflict counts grouped by category (schedule overlaps vs budget breaches)."""

    model_config = ConfigDict(populate_by_name=True)

    flagged: int
    resolved: int
    active: int


class ConflictAnalyticsSchema(BaseModel):
    """Authoritative conflict lifecycle tracking, resolution rates, and completeness check."""

    model_config = ConfigDict(populate_by_name=True)

    total_conflicts_flagged: int = Field(..., alias="totalConflictsFlagged")
    total_conflicts_resolved: int = Field(..., alias="totalConflictsResolved")
    active_conflicts_count: int = Field(..., alias="activeConflictsCount")
    unknown_lifecycle_count: int = Field(default=0, alias="unknownLifecycleCount")
    lifecycle_completeness: str = Field(..., alias="lifecycleCompleteness")
    resolution_rate_pct: float = Field(..., alias="resolutionRatePct")
    avg_resolution_time_seconds: Optional[float] = Field(
        default=None, alias="avgResolutionTimeSeconds"
    )
    by_type: Dict[str, ConflictTypeCountsSchema] = Field(
        default_factory=dict, alias="byType"
    )


class ParticipantBudgetBreakdownSchema(BaseModel):
    """Exact per-person allocation and personal budget headroom."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str = Field(..., alias="userId")
    display_name: str = Field(..., alias="displayName")
    room_role: UserRole = Field(..., alias="roomRole")
    weight_share: Decimal = Field(..., alias="weightShare")
    allocated_amount: Decimal = Field(..., alias="allocatedAmount")
    personal_budget_ceiling: Decimal = Field(..., alias="personalBudgetCeiling")
    remaining_personal_headroom: Decimal = Field(..., alias="remainingPersonalHeadroom")
    over_budget_amount: Decimal = Field(..., alias="overBudgetAmount")
    is_personal_budget_breached: bool = Field(..., alias="isPersonalBudgetBreached")


class BudgetAccountingSchema(BaseModel):
    """Comprehensive budget accounting separating planned, recorded, and allocated expenditure."""

    model_config = ConfigDict(populate_by_name=True)

    total_trip_budget: Decimal = Field(..., alias="totalTripBudget")
    planned_expenditure: Decimal = Field(..., alias="plannedExpenditure")
    recorded_expenditure: Decimal = Field(..., alias="recordedExpenditure")
    allocated_expenditure: Decimal = Field(..., alias="allocatedExpenditure")
    planned_vs_recorded_variance: Decimal = Field(
        ..., alias="plannedVsRecordedVariance"
    )
    remaining_group_budget: Decimal = Field(..., alias="remainingGroupBudget")
    group_over_budget_amount: Decimal = Field(..., alias="groupOverBudgetAmount")
    is_group_budget_breached: bool = Field(..., alias="isGroupBudgetBreached")
    allocation_method: str = Field(..., alias="allocationMethod")
    participant_count: int = Field(..., alias="participantCount")
    participants: List[ParticipantBudgetBreakdownSchema] = Field(default_factory=list)


class LedgerAuditReceiptSchema(BaseModel):
    """Verifiable 100% exact Decimal reconciliation audit ledger receipt."""

    model_config = ConfigDict(populate_by_name=True)

    recorded_expenditure: Decimal = Field(..., alias="recordedExpenditure")
    allocated_expenditure: Decimal = Field(..., alias="allocatedExpenditure")
    participant_allocations_total: Decimal = Field(
        ..., alias="participantAllocationsTotal"
    )
    recorded_allocated_variance: Decimal = Field(
        ..., alias="recordedAllocatedVariance"
    )
    allocated_participant_variance: Decimal = Field(
        ..., alias="allocatedParticipantVariance"
    )
    is_reconciled: bool = Field(..., alias="isReconciled")
    reconciliation_accuracy_pct: float = Field(..., alias="reconciliationAccuracyPct")
    reconciliation_status: str = Field(..., alias="reconciliationStatus")
    unrecorded_item_ids: List[str] = Field(
        default_factory=list, alias="unrecordedItemIds"
    )
    unpriced_item_ids: List[str] = Field(default_factory=list, alias="unpricedItemIds")
    unallocated_record_ids: List[str] = Field(
        default_factory=list, alias="unallocatedRecordIds"
    )
    inconsistent_record_ids: List[str] = Field(
        default_factory=list, alias="inconsistentRecordIds"
    )
    orphaned_split_ids: List[str] = Field(
        default_factory=list, alias="orphanedSplitIds"
    )
    audit_timestamp: datetime = Field(..., alias="auditTimestamp")


class TripAnalyticsResponse(BaseModel):
    """Complete response schema for GET /api/v1/trips/{trip_id}/analytics."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    trip_name: str = Field(..., alias="tripName")
    destination: str
    status: str
    is_locked: bool = Field(..., alias="isLocked")
    currency: str = Field(default="EUR")
    session_metrics: SessionMetricsSchema = Field(..., alias="sessionMetrics")
    ai_usage: AIConciergeUsageMetricsSchema = Field(..., alias="aiUsage")
    conflict_metrics: ConflictAnalyticsSchema = Field(..., alias="conflictMetrics")
    budget_accounting: BudgetAccountingSchema = Field(..., alias="budgetAccounting")
    ledger_audit: LedgerAuditReceiptSchema = Field(..., alias="ledgerAudit")
