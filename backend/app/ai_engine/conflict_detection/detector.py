from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import time
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import verify_trip_room_access
from app.core.exceptions import NotFoundException
from app.core.security import UserRole
from app.models.collaboration import ChatMessage
from app.models.enums import MessageType
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip
from app.models.user import User
from app.services.budget_service import ZERO_DEC, calculate_trip_budget_summary
from app.websocket.manager import ws_manager


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class DetectedConflict:
    """Raw conflict identified during schedule and budget evaluation."""

    fingerprint: str
    conflict_type: str  # "overlap" | "budgetBreach"
    item_ids: List[str]
    participant_ids: List[str]
    message: str
    day_index: Optional[int] = None
    details: Dict[str, Any] = field(default_factory=dict)


class ConflictRecordResponse(BaseModel):
    """Serialized active or resolved Trip Room conflict record."""

    model_config = ConfigDict(populate_by_name=True)

    conflict_id: str = Field(..., alias="conflictId")
    fingerprint: str
    conflict_type: str = Field(..., alias="conflictType")
    status: str  # "active" | "resolved"
    item_ids: List[str] = Field(default_factory=list, alias="itemIds")
    participant_ids: List[str] = Field(default_factory=list, alias="participantIds")
    day_index: Optional[int] = Field(default=None, alias="dayIndex")
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)
    detected_at: str = Field(..., alias="detectedAt")
    resolved_at: Optional[str] = Field(default=None, alias="resolvedAt")


class TripConflictsResponse(BaseModel):
    """Response for GET /api/v1/trips/{trip_id}/conflicts."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    active_conflict_count: int = Field(..., alias="activeConflictCount")
    resolved_conflict_count: int = Field(..., alias="resolvedConflictCount")
    active_conflicts: List[ConflictRecordResponse] = Field(
        default_factory=list, alias="activeConflicts"
    )
    resolved_conflicts: List[ConflictRecordResponse] = Field(
        default_factory=list, alias="resolvedConflicts"
    )
    detection_latency_ms: float = Field(..., alias="detectionLatencyMs")


@dataclass
class ConflictSyncResult:
    """Result of evaluating and reconciling active/resolved conflicts for a Trip Room."""

    trip_id: str
    active_conflicts: List[ConflictRecordResponse]
    resolved_conflicts: List[ConflictRecordResponse]
    newly_activated: List[ConflictRecordResponse]
    newly_resolved: List[ConflictRecordResponse]
    detection_latency_ms: float


def detect_schedule_overlaps(
    trip_id: str,
    items: List[ItineraryItem],
) -> List[DetectedConflict]:
    """Detect all overlapping time slots on the same trip day.

    - Uses strict interval intersection: start_a < end_b and start_b < end_a.
    - Ignores adjacent non-overlapping slots where end_a == start_b.
    - Never reports an item as conflicting with itself.
    """
    by_day: Dict[int, List[ItineraryItem]] = {}
    for item in items:
        by_day.setdefault(item.day_index, []).append(item)

    conflicts: List[DetectedConflict] = []

    for day_idx, day_items in sorted(by_day.items()):
        sorted_items = sorted(
            day_items, key=lambda it: (it.start_time, it.end_time, it.id)
        )
        n = len(sorted_items)
        for i in range(n):
            item_a = sorted_items[i]
            for j in range(i + 1, n):
                item_b = sorted_items[j]
                if item_a.id == item_b.id:
                    continue

                # Strict interval overlap check (adjacent slots end_a == start_b do NOT overlap)
                if item_a.start_time < item_b.end_time and item_b.start_time < item_a.end_time:
                    pair_ids = sorted([item_a.id, item_b.id])
                    fingerprint = f"overlap:{trip_id}:day{day_idx}:{pair_ids[0]}:{pair_ids[1]}"
                    name_a = item_a.venue.name if item_a.venue else item_a.id
                    name_b = item_b.venue.name if item_b.venue else item_b.id
                    message = (
                        f"Schedule overlap on Day {day_idx}: '{name_a}' "
                        f"({item_a.start_time.strftime('%H:%M')}-{item_a.end_time.strftime('%H:%M')}) "
                        f"overlaps with '{name_b}' "
                        f"({item_b.start_time.strftime('%H:%M')}-{item_b.end_time.strftime('%H:%M')})."
                    )
                    conflicts.append(
                        DetectedConflict(
                            fingerprint=fingerprint,
                            conflict_type="overlap",
                            item_ids=pair_ids,
                            participant_ids=[],
                            message=message,
                            day_index=day_idx,
                            details={
                                "dayIndex": day_idx,
                                "items": [
                                    {
                                        "itemId": item_a.id,
                                        "venueName": name_a,
                                        "startTime": item_a.start_time.strftime("%H:%M"),
                                        "endTime": item_a.end_time.strftime("%H:%M"),
                                    },
                                    {
                                        "itemId": item_b.id,
                                        "venueName": name_b,
                                        "startTime": item_b.start_time.strftime("%H:%M"),
                                        "endTime": item_b.end_time.strftime("%H:%M"),
                                    },
                                ],
                            },
                        )
                    )

    return conflicts


def detect_budget_breaches(
    db: Session,
    trip_id: str,
) -> List[DetectedConflict]:
    """Detect group budget ceiling breaches and per-participant personal budget breaches."""
    summary = calculate_trip_budget_summary(db, trip_id)
    conflicts: List[DetectedConflict] = []

    all_item_ids = [b.item_id for b in summary.item_breakdowns]
    all_participant_ids = [p.user_id for p in summary.participants]

    # 1. Group-level budget breach
    if summary.is_group_budget_breached:
        fingerprint = f"budgetBreach:group:{trip_id}"
        message = (
            f"Group budget breach: total scheduled expenditure "
            f"({summary.total_scheduled_expenditure:.2f} {summary.currency}) exceeds "
            f"trip budget ({summary.total_budget:.2f} {summary.currency}) by "
            f"{summary.group_over_budget_amount:.2f} {summary.currency}."
        )
        conflicts.append(
            DetectedConflict(
                fingerprint=fingerprint,
                conflict_type="budgetBreach",
                item_ids=all_item_ids,
                participant_ids=all_participant_ids,
                message=message,
                day_index=None,
                details={
                    "scope": "group",
                    "currency": summary.currency,
                    "totalBudget": str(summary.total_budget),
                    "totalScheduledExpenditure": str(summary.total_scheduled_expenditure),
                    "overBudgetAmount": str(summary.group_over_budget_amount),
                },
            )
        )

    # 2. Per-participant personal budget ceiling breaches
    for participant in summary.participants:
        if participant.is_personal_budget_breached:
            affected_items = [
                b.item_id
                for b in summary.item_breakdowns
                if b.allocations.get(participant.user_id, ZERO_DEC) > ZERO_DEC
            ]
            fingerprint = f"budgetBreach:user:{trip_id}:{participant.user_id}"
            message = (
                f"Personal budget breach for {participant.display_name}: allocated share "
                f"({participant.allocated_amount:.2f} {summary.currency}) exceeds personal ceiling "
                f"({participant.personal_budget_ceiling:.2f} {summary.currency}) by "
                f"{participant.over_budget_amount:.2f} {summary.currency}."
            )
            conflicts.append(
                DetectedConflict(
                    fingerprint=fingerprint,
                    conflict_type="budgetBreach",
                    item_ids=affected_items,
                    participant_ids=[participant.user_id],
                    message=message,
                    day_index=None,
                    details={
                        "scope": "personal",
                        "userId": participant.user_id,
                        "displayName": participant.display_name,
                        "currency": summary.currency,
                        "personalBudgetCeiling": str(participant.personal_budget_ceiling),
                        "allocatedAmount": str(participant.allocated_amount),
                        "overBudgetAmount": str(participant.over_budget_amount),
                    },
                )
            )

    return conflicts


def _chat_message_to_conflict_response(msg: ChatMessage) -> ConflictRecordResponse:
    meta = msg.metadata_json or {}
    return ConflictRecordResponse(
        conflictId=str(meta.get("conflictId") or msg.id),
        fingerprint=str(meta.get("fingerprint") or ""),
        conflictType=str(meta.get("conflictType") or "overlap"),
        status=str(meta.get("status") or "active"),
        itemIds=list(meta.get("itemIds") or []),
        participantIds=list(meta.get("participantIds") or []),
        dayIndex=meta.get("dayIndex"),
        message=msg.body,
        details=dict(meta.get("details") or {}),
        detectedAt=str(meta.get("detectedAt") or msg.created_at.isoformat()),
        resolvedAt=meta.get("resolvedAt"),
    )


def evaluate_and_sync_trip_conflicts(
    db: Session,
    trip_id: str,
) -> ConflictSyncResult:
    """Evaluate schedule overlaps and budget breaches, deduplicating against persisted active conflicts.

    - Unchanged active conflicts do NOT create duplicate ChatMessage rows or broadcast events.
    - Newly detected conflicts are persisted in ChatMessage (msg_type='conflict') and returned in `newly_activated`.
    - Previously active conflicts that no longer exist are marked `status='resolved'` (preserving history)
      and returned in `newly_resolved`.
    """
    started_perf = time.perf_counter()

    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    items = db.scalars(
        select(ItineraryItem)
        .where(ItineraryItem.trip_id == trip_id)
        .order_by(ItineraryItem.day_index.asc(), ItineraryItem.start_time.asc())
    ).all()

    detected_list: List[DetectedConflict] = []
    detected_list.extend(detect_schedule_overlaps(trip_id, list(items)))
    detected_list.extend(detect_budget_breaches(db, trip_id))
    detected_by_fp: Dict[str, DetectedConflict] = {
        c.fingerprint: c for c in detected_list
    }

    # Load persisted conflict ChatMessages for this trip
    persisted_msgs = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.msg_type == MessageType.CONFLICT.value,
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.ts.asc())
    ).all()

    active_by_fp: Dict[str, ChatMessage] = {}
    resolved_responses: List[ConflictRecordResponse] = []

    for msg in persisted_msgs:
        meta = msg.metadata_json or {}
        fp = str(meta.get("fingerprint") or "")
        st = str(meta.get("status") or "active")
        if st == "active" and fp:
            active_by_fp[fp] = msg
        elif st == "resolved":
            resolved_responses.append(_chat_message_to_conflict_response(msg))

    now = _utc_now()
    now_iso = now.isoformat()
    now_ms = int(time.time() * 1000)

    newly_activated: List[ConflictRecordResponse] = []
    newly_resolved: List[ConflictRecordResponse] = []
    active_responses: List[ConflictRecordResponse] = []
    dirty = False

    # 1. Reconcile newly detected vs existing active conflicts
    for fp, detected in detected_by_fp.items():
        if fp in active_by_fp:
            existing_msg = active_by_fp[fp]
            existing_meta = dict(existing_msg.metadata_json or {})
            # Keep existing conflictId & detectedAt; update mutable metadata silently without duplicating
            if (
                existing_msg.body != detected.message
                or existing_meta.get("itemIds") != detected.item_ids
                or existing_meta.get("details") != detected.details
            ):
                existing_msg.body = detected.message
                existing_meta["itemIds"] = detected.item_ids
                existing_meta["participantIds"] = detected.participant_ids
                existing_meta["details"] = detected.details
                existing_msg.metadata_json = existing_meta
                db.add(existing_msg)
                dirty = True
            active_responses.append(_chat_message_to_conflict_response(existing_msg))
        else:
            conflict_id = f"conf_{uuid.uuid4().hex[:12]}"
            meta_payload: Dict[str, Any] = {
                "conflictId": conflict_id,
                "fingerprint": fp,
                "conflictType": detected.conflict_type,
                "status": "active",
                "itemIds": detected.item_ids,
                "participantIds": detected.participant_ids,
                "dayIndex": detected.day_index,
                "details": detected.details,
                "detectedAt": now_iso,
                "resolvedAt": None,
                "senderName": "AI Concierge",
            }
            new_msg = ChatMessage(
                trip_id=trip_id,
                user_id=None,
                msg_type=MessageType.CONFLICT.value,
                body=detected.message,
                metadata_json=meta_payload,
                ts=now_ms,
            )
            db.add(new_msg)
            dirty = True
            resp_obj = ConflictRecordResponse(
                conflictId=conflict_id,
                fingerprint=fp,
                conflictType=detected.conflict_type,
                status="active",
                itemIds=detected.item_ids,
                participantIds=detected.participant_ids,
                dayIndex=detected.day_index,
                message=detected.message,
                details=detected.details,
                detectedAt=now_iso,
                resolvedAt=None,
            )
            newly_activated.append(resp_obj)
            active_responses.append(resp_obj)

    # 2. Mark previously active conflicts that no longer exist as resolved (preserving history)
    for fp, existing_msg in active_by_fp.items():
        if fp not in detected_by_fp:
            updated_meta = dict(existing_msg.metadata_json or {})
            updated_meta["status"] = "resolved"
            updated_meta["resolvedAt"] = now_iso
            existing_msg.metadata_json = updated_meta
            db.add(existing_msg)
            dirty = True
            resolved_obj = _chat_message_to_conflict_response(existing_msg)
            newly_resolved.append(resolved_obj)
            resolved_responses.append(resolved_obj)

    if dirty:
        db.commit()

    elapsed_ms = round((time.perf_counter() - started_perf) * 1000.0, 3)

    return ConflictSyncResult(
        trip_id=trip_id,
        active_conflicts=active_responses,
        resolved_conflicts=resolved_responses,
        newly_activated=newly_activated,
        newly_resolved=newly_resolved,
        detection_latency_ms=elapsed_ms,
    )


async def broadcast_conflict_deltas(
    sync_result: ConflictSyncResult,
) -> int:
    """Broadcast `trip.board.conflict` WebSocket events only for newly activated or resolved conflicts.

    Must be called ONLY after the triggering database transaction has committed.
    Returns the number of conflict events broadcast.
    """
    broadcast_count = 0
    for conflict in sync_result.newly_activated:
        await ws_manager.broadcast_to_room(
            trip_id=sync_result.trip_id,
            event_name="trip.board.conflict",
            payload=conflict.model_dump(by_alias=True, mode="json"),
        )
        broadcast_count += 1

    for resolved in sync_result.newly_resolved:
        await ws_manager.broadcast_to_room(
            trip_id=sync_result.trip_id,
            event_name="trip.board.conflict",
            payload=resolved.model_dump(by_alias=True, mode="json"),
        )
        broadcast_count += 1

    return broadcast_count


def get_trip_conflicts_report(
    db: Session,
    trip_id: str,
    current_user: User,
) -> TripConflictsResponse:
    """Authorized service entrypoint for GET /api/v1/trips/{trip_id}/conflicts."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    result = evaluate_and_sync_trip_conflicts(db, trip_id)
    return TripConflictsResponse(
        tripId=trip_id,
        activeConflictCount=len(result.active_conflicts),
        resolvedConflictCount=len(result.resolved_conflicts),
        activeConflicts=result.active_conflicts,
        resolvedConflicts=result.resolved_conflicts,
        detectionLatencyMs=result.detection_latency_ms,
    )
