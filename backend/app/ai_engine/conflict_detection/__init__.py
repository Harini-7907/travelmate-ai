"""Proactive Schedule Overlap & Budget Breach Conflict Detector Module."""

from app.ai_engine.conflict_detection.detector import (
    ConflictRecordResponse,
    ConflictSyncResult,
    DetectedConflict,
    TripConflictsResponse,
    broadcast_conflict_deltas,
    detect_budget_breaches,
    detect_schedule_overlaps,
    evaluate_and_sync_trip_conflicts,
    get_trip_conflicts_report,
)

__all__ = [
    "DetectedConflict",
    "ConflictRecordResponse",
    "TripConflictsResponse",
    "ConflictSyncResult",
    "detect_schedule_overlaps",
    "detect_budget_breaches",
    "evaluate_and_sync_trip_conflicts",
    "broadcast_conflict_deltas",
    "get_trip_conflicts_report",
]
