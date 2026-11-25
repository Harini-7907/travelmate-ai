from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
import statistics
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import verify_trip_room_access
from app.core.exceptions import NotFoundException
from app.core.security import UserRole, normalize_role
from app.models.budget import BudgetRecord, BudgetSplit
from app.models.collaboration import ChatMessage, Interaction
from app.models.enums import MessageType, TripStatus
from app.models.itinerary import ItineraryItem, ItemVote
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.analytics import (
    AIConciergeUsageMetricsSchema,
    BudgetAccountingSchema,
    ConflictAnalyticsSchema,
    ConflictTypeCountsSchema,
    LedgerAuditReceiptSchema,
    ParticipantBudgetBreakdownSchema,
    SessionMetricsSchema,
    TripAnalyticsResponse,
)
from app.services.budget_service import ZERO_DEC, quantize_currency
from app.websocket.manager import ws_manager


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure a datetime is timezone-aware in UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_duration(seconds: int) -> str:
    """Format total seconds into human-readable compact duration."""
    if seconds < 60:
        return "< 1m"
    if seconds < 3600:
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes}m {secs}s" if secs > 0 else f"{minutes}m"
    if seconds < 86400:
        hours = seconds // 3600
        mins = (seconds % 3600) // 60
        return f"{hours}h {mins}m"
    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    mins = ((seconds % 86400) % 3600) // 60
    return f"{days}d {hours}h {mins}m"


def compute_planning_duration(
    db: Session,
    trip: Trip,
) -> Tuple[datetime, Optional[datetime], int, str, bool]:
    """Calculate planning duration distinguishing active vs finalized trips."""
    planning_started_at = _ensure_utc(trip.created_at) or datetime.now(timezone.utc)
    is_active = trip.status not in (TripStatus.FINALIZED.value, "finalized")

    if not is_active:
        if trip.finalized_at is not None:
            ended_at: Optional[datetime] = _ensure_utc(trip.finalized_at)
        else:
            # Legacy finalized trip fallback: maximum timestamp of planning activity events
            max_chat = db.scalar(
                select(func.max(ChatMessage.created_at)).where(
                    ChatMessage.trip_id == trip.id
                )
            )
            max_item = db.scalar(
                select(func.max(ItineraryItem.updated_at)).where(
                    ItineraryItem.trip_id == trip.id
                )
            )
            max_budget = db.scalar(
                select(func.max(BudgetRecord.created_at)).where(
                    BudgetRecord.trip_id == trip.id
                )
            )
            max_vote = db.scalar(
                select(func.max(ItemVote.cast_at))
                .join(ItineraryItem, ItineraryItem.id == ItemVote.itinerary_item_id)
                .where(ItineraryItem.trip_id == trip.id)
            )
            max_interaction = db.scalar(
                select(func.max(Interaction.created_at)).where(
                    Interaction.trip_id == trip.id
                )
            )
            candidates = [
                _ensure_utc(t)
                for t in (max_chat, max_item, max_budget, max_vote, max_interaction, trip.created_at)
                if t is not None
            ]
            ended_at = max(candidates)

        assert ended_at is not None
        duration_seconds = max(
            0, int((ended_at - planning_started_at).total_seconds())
        )
    else:
        ended_at = None
        now_utc = datetime.now(timezone.utc)
        duration_seconds = max(
            0, int((now_utc - planning_started_at).total_seconds())
        )

    formatted = _format_duration(duration_seconds)
    return planning_started_at, ended_at, duration_seconds, formatted, is_active


def compute_peak_concurrency_estimate(
    db: Session,
    trip_id: str,
    total_members: int,
    window_seconds: int = 300,
) -> Tuple[int, int]:
    """Calculate historical peak concurrency using a 5-minute inactivity window,

    and separately query current live WebSocket presence.
    """
    # 1. Collect all timestamped events with associated user_id
    events: List[Tuple[str, datetime]] = []

    chat_rows = db.execute(
        select(ChatMessage.user_id, ChatMessage.created_at).where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.user_id.isnot(None),
        )
    ).all()
    for uid, ts in chat_rows:
        if uid and ts:
            events.append((uid, ts))

    item_rows = db.execute(
        select(ItineraryItem.pinned_by_user_id, ItineraryItem.updated_at).where(
            ItineraryItem.trip_id == trip_id,
            ItineraryItem.pinned_by_user_id.isnot(None),
        )
    ).all()
    for uid, ts in item_rows:
        if uid and ts:
            events.append((uid, ts))

    budget_rows = db.execute(
        select(BudgetRecord.recorded_by_user_id, BudgetRecord.created_at).where(
            BudgetRecord.trip_id == trip_id,
            BudgetRecord.recorded_by_user_id.isnot(None),
        )
    ).all()
    for uid, ts in budget_rows:
        if uid and ts:
            events.append((uid, ts))

    vote_rows = db.execute(
        select(ItemVote.user_id, ItemVote.cast_at)
        .join(ItineraryItem, ItineraryItem.id == ItemVote.itinerary_item_id)
        .where(
            ItineraryItem.trip_id == trip_id,
            ItemVote.user_id.isnot(None),
        )
    ).all()
    for uid, ts in vote_rows:
        if uid and ts:
            events.append((uid, ts))

    interaction_rows = db.execute(
        select(Interaction.user_id, Interaction.created_at).where(
            Interaction.trip_id == trip_id,
            Interaction.user_id.isnot(None),
        )
    ).all()
    for uid, ts in interaction_rows:
        if uid and ts:
            events.append((uid, ts))

    if not events:
        historical_peak = 0
    else:
        # Group by user and merge overlapping 5-minute intervals
        user_intervals: Dict[str, List[Tuple[float, float]]] = {}
        for uid, dt in events:
            utc_dt = _ensure_utc(dt)
            t = utc_dt.timestamp() if utc_dt else 0.0
            user_intervals.setdefault(uid, []).append((t, t + window_seconds))

        merged_intervals: List[Tuple[float, float, str]] = []
        for uid, intervals in user_intervals.items():
            intervals.sort(key=lambda x: x[0])
            cur_start, cur_end = intervals[0]
            for nxt_start, nxt_end in intervals[1:]:
                if nxt_start <= cur_end:
                    cur_end = max(cur_end, nxt_end)
                else:
                    merged_intervals.append((cur_start, cur_end, uid))
                    cur_start, cur_end = nxt_start, nxt_end
            merged_intervals.append((cur_start, cur_end, uid))

        # Sweep-line across interval boundaries
        boundary_events: List[Tuple[float, int, str]] = []
        for start_t, end_t, uid in merged_intervals:
            boundary_events.append((start_t, 1, uid))
            boundary_events.append((end_t, -1, uid))

        # In case of tie, start (+1) comes before end (-1)
        boundary_events.sort(key=lambda x: (x[0], -x[1]))

        active_set: Set[str] = set()
        max_active = 0
        for _, delta, uid in boundary_events:
            if delta == 1:
                active_set.add(uid)
            else:
                active_set.discard(uid)
            if len(active_set) > max_active:
                max_active = len(active_set)

        historical_peak = max_active

    # 2. Separately query current live WebSocket presence (never conflate with historical peak)
    live_active = ws_manager.get_online_user_count(trip_id)

    return historical_peak, live_active


def compute_ai_concierge_metrics(
    db: Session,
    trip_id: str,
) -> AIConciergeUsageMetricsSchema:
    """Aggregate volume and performance of actual user-submitted questions to the AI Concierge.

    Excludes AI answers, system notices, and collapses 5-second rapid retries.
    """
    ai_msgs = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.msg_type == MessageType.AI_ANSWER.value,
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    ).all()

    unique_askers: Set[str] = set()
    categories_queried: Dict[str, int] = {}
    latencies: List[float] = []
    counted_questions = 0

    seen_request_ids: Set[str] = set()
    recent_user_questions: Dict[Tuple[str, str], float] = {}

    for msg in ai_msgs:
        meta = msg.metadata_json or {}
        q_raw = meta.get("question")
        if not q_raw or not isinstance(q_raw, str):
            continue

        q_cleaned = q_raw.strip()
        if not q_cleaned:
            continue

        asker_id = msg.user_id or "anonymous"
        created_utc = _ensure_utc(msg.created_at)
        ts_sec = created_utc.timestamp() if created_utc else 0.0

        # Check persistent request ID or idempotency key first if available
        req_id = meta.get("requestId") or meta.get("clientMessageId")
        if req_id and isinstance(req_id, str):
            if req_id in seen_request_ids:
                continue
            seen_request_ids.add(req_id)
        else:
            # Documented 5-second same-user/same-question approximation fallback
            user_q_key = (asker_id, q_cleaned.lower())
            prev_ts = recent_user_questions.get(user_q_key)
            if prev_ts is not None and abs(ts_sec - prev_ts) < 5.0:
                continue
            recent_user_questions[user_q_key] = ts_sec

        counted_questions += 1
        if msg.user_id:
            unique_askers.add(msg.user_id)

        lat = meta.get("latencyMs")
        if lat is not None and isinstance(lat, (int, float)):
            latencies.append(float(lat))

        constraints = meta.get("constraintsApplied")
        if isinstance(constraints, dict):
            cat = constraints.get("category")
            if cat and isinstance(cat, str) and cat.strip():
                c_key = cat.strip().lower()
                categories_queried[c_key] = categories_queried.get(c_key, 0) + 1

    avg_lat = round(statistics.mean(latencies), 2) if latencies else 0.0

    return AIConciergeUsageMetricsSchema(
        totalUserQuestions=counted_questions,
        uniqueQuestionAskers=len(unique_askers),
        avgResponseLatencyMs=avg_lat,
        deduplicationMethod="request_id_or_5s_window_approximation",
        categoriesQueried=categories_queried,
    )


def compute_conflict_analytics(
    db: Session,
    trip_id: str,
) -> ConflictAnalyticsSchema:
    """Calculate conflict lifecycle statistics, distinguishing unique flagged,

    unique resolved, currently active, and incomplete/unknown lifecycle records.
    """
    conflict_msgs = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.trip_id == trip_id,
            ChatMessage.msg_type == MessageType.CONFLICT.value,
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    ).all()

    latest_by_fingerprint: Dict[
        str, Tuple[str, str, Optional[str], Optional[str]]
    ] = {}
    unknown_lifecycle_count = 0
    resolution_durations: List[float] = []

    for msg in conflict_msgs:
        meta = msg.metadata_json or {}
        fp = meta.get("fingerprint")
        st = meta.get("status")
        c_type = meta.get("conflictType") or "scheduleOverlap"
        det_at = meta.get("detectedAt")
        res_at = meta.get("resolvedAt")

        if not fp or not isinstance(fp, str) or not st or not isinstance(st, str):
            unknown_lifecycle_count += 1
            continue

        clean_fp = fp.strip()
        clean_st = st.strip().lower()

        if clean_st not in ("active", "resolved"):
            unknown_lifecycle_count += 1
            continue

        latest_by_fingerprint[clean_fp] = (
            clean_st,
            str(c_type),
            det_at if isinstance(det_at, str) else None,
            res_at if isinstance(res_at, str) else None,
        )

    resolved_count = 0
    active_count = 0
    by_type_map: Dict[str, Dict[str, int]] = {
        "scheduleOverlap": {"flagged": 0, "resolved": 0, "active": 0},
        "budgetBreach": {"flagged": 0, "resolved": 0, "active": 0},
    }

    for fp, (clean_st, c_type, det_at, res_at) in latest_by_fingerprint.items():
        type_key = (
            "budgetBreach" if "budget" in c_type.lower() else "scheduleOverlap"
        )
        by_type_map[type_key]["flagged"] += 1

        if clean_st == "resolved":
            resolved_count += 1
            by_type_map[type_key]["resolved"] += 1
            if det_at and res_at:
                try:
                    d_dt = _ensure_utc(datetime.fromisoformat(det_at.replace("Z", "+00:00")))
                    r_dt = _ensure_utc(datetime.fromisoformat(res_at.replace("Z", "+00:00")))
                    if d_dt and r_dt:
                        diff = max(0.0, (r_dt - d_dt).total_seconds())
                        resolution_durations.append(diff)
                except (ValueError, TypeError):
                    pass
        elif clean_st == "active":
            active_count += 1
            by_type_map[type_key]["active"] += 1

    total_unique_flagged = len(latest_by_fingerprint) + unknown_lifecycle_count

    # Determine lifecycle completeness
    if unknown_lifecycle_count == 0:
        lifecycle_completeness = "COMPLETE"
    else:
        lifecycle_completeness = "INCOMPLETE"

    if total_unique_flagged > 0:
        resolution_rate = round(
            (resolved_count / total_unique_flagged) * 100.0, 2
        )
    else:
        resolution_rate = 100.0

    avg_res_time = (
        round(statistics.mean(resolution_durations), 2)
        if resolution_durations
        else None
    )

    by_type_schemas: Dict[str, ConflictTypeCountsSchema] = {
        k: ConflictTypeCountsSchema(
            flagged=v["flagged"], resolved=v["resolved"], active=v["active"]
        )
        for k, v in by_type_map.items()
    }

    return ConflictAnalyticsSchema(
        totalConflictsFlagged=total_unique_flagged,
        totalConflictsResolved=resolved_count,
        activeConflictsCount=active_count,
        unknownLifecycleCount=unknown_lifecycle_count,
        lifecycleCompleteness=lifecycle_completeness,
        resolutionRatePct=resolution_rate,
        avgResolutionTimeSeconds=avg_res_time,
        byType=by_type_schemas,
    )


def compute_budget_accounting_and_audit(
    db: Session,
    trip: Trip,
    memberships: List[TripMembership],
) -> Tuple[BudgetAccountingSchema, LedgerAuditReceiptSchema]:
    """Perform authoritative budget accounting and exact 100% Decimal ledger reconciliation.

    Strictly read-only; never silently modifies or repairs financial rows.
    """
    total_budget_dec = quantize_currency(trip.total_budget)
    num_members = len(memberships)
    num_members_dec = Decimal(str(max(1, num_members)))

    # Build participant map
    participant_contexts: Dict[str, Dict[str, Any]] = {}
    for m in memberships:
        p_user = m.user
        ceiling_raw = (
            m.personal_budget_ceiling
            if m.personal_budget_ceiling is not None
            else (p_user.budget_ceiling if p_user else None)
        )
        ceiling_dec = (
            quantize_currency(ceiling_raw) if ceiling_raw is not None else Decimal("500.00")
        )
        participant_contexts[m.user_id] = {
            "displayName": p_user.display_name if p_user else "Participant",
            "roomRole": normalize_role(m.room_role),
            "weightShare": Decimal(str(m.weight_share)),
            "personalCeiling": ceiling_dec,
            "allocated": ZERO_DEC,
        }

    # 1. Planned Expenditure from Itinerary Items
    items = db.scalars(
        select(ItineraryItem)
        .options(joinedload(ItineraryItem.venue))
        .where(ItineraryItem.trip_id == trip.id)
        .order_by(ItineraryItem.day_index.asc(), ItineraryItem.start_time.asc())
    ).all()

    planned_expenditure = ZERO_DEC
    unrecorded_item_ids: List[str] = []
    unpriced_item_ids: List[str] = []
    items_by_id: Dict[str, ItineraryItem] = {i.id: i for i in items}

    for item in items:
        if item.custom_cost_override is not None:
            cost = quantize_currency(item.custom_cost_override)
        elif item.venue and item.venue.price_per_person is not None:
            cost = quantize_currency(item.venue.price_per_person * num_members_dec)
        else:
            cost = ZERO_DEC
            unpriced_item_ids.append(item.id)
        planned_expenditure += cost

    # 2. Recorded Expenditure from Authoritative BudgetRecords
    records = db.scalars(
        select(BudgetRecord)
        .options(joinedload(BudgetRecord.splits))
        .where(BudgetRecord.trip_id == trip.id)
        .order_by(BudgetRecord.created_at.asc())
    ).unique().all()

    recorded_expenditure = ZERO_DEC
    item_linked_recorded_expenditure = ZERO_DEC
    unallocated_record_ids: List[str] = []
    inconsistent_record_ids: List[str] = []
    recorded_item_ids: Set[str] = set()
    observed_methods: Set[str] = set()

    for rec in records:
        rec_amount = quantize_currency(rec.total_amount)
        recorded_expenditure += rec_amount
        if rec.split_type:
            observed_methods.add(rec.split_type)

        if rec.itinerary_item_id:
            recorded_item_ids.add(rec.itinerary_item_id)
            item_linked_recorded_expenditure += rec_amount

        # Check record's splits
        splits = rec.splits or []
        if not splits:
            unallocated_record_ids.append(rec.id)
        else:
            rec_split_sum = sum(
                (quantize_currency(s.allocated_amount) for s in splits), ZERO_DEC
            )
            if rec_split_sum != rec_amount:
                inconsistent_record_ids.append(rec.id)

    # Check unrecorded itinerary items
    for item_id in items_by_id.keys():
        if item_id not in recorded_item_ids:
            unrecorded_item_ids.append(item_id)

    # 3. Allocated Expenditure from BudgetSplits
    # Query 1: Splits linked to BudgetRecord belonging to this trip
    splits_via_record = db.scalars(
        select(BudgetSplit)
        .join(BudgetRecord, BudgetRecord.id == BudgetSplit.budget_record_id)
        .where(BudgetRecord.trip_id == trip.id)
    ).all()

    # Query 2: Splits linked to ItineraryItem belonging to this trip where budget_record_id IS NULL
    splits_via_item = db.scalars(
        select(BudgetSplit)
        .join(ItineraryItem, ItineraryItem.id == BudgetSplit.itinerary_item_id)
        .where(
            ItineraryItem.trip_id == trip.id,
            BudgetSplit.budget_record_id.is_(None),
        )
    ).all()

    # Combine and deduplicate by BudgetSplit.id
    seen_split_ids: Set[str] = set()
    all_splits: List[BudgetSplit] = []
    for sp in list(splits_via_record) + list(splits_via_item):
        if sp.id not in seen_split_ids:
            seen_split_ids.add(sp.id)
            all_splits.append(sp)

    all_splits.sort(key=lambda s: s.id)

    allocated_expenditure = ZERO_DEC
    orphaned_split_ids: List[str] = []

    for sp in all_splits:
        sp_amount = quantize_currency(sp.allocated_amount)
        allocated_expenditure += sp_amount
        if sp.budget_record_id is None or sp.user_id not in participant_contexts:
            orphaned_split_ids.append(sp.id)
        if sp.user_id in participant_contexts and sp.budget_record_id is not None:
            participant_contexts[sp.user_id]["allocated"] += sp_amount

    # Participant Allocation Totals
    participant_allocations_total = sum(
        (ctx["allocated"] for ctx in participant_contexts.values()), ZERO_DEC
    )

    # Variances
    planned_vs_recorded_variance = quantize_currency(
        planned_expenditure - item_linked_recorded_expenditure
    )
    rec_alloc_variance = quantize_currency(
        abs(recorded_expenditure - allocated_expenditure)
    )
    alloc_part_variance = quantize_currency(
        abs(allocated_expenditure - participant_allocations_total)
    )

    # Determine Ledger Reconciliation Status
    has_variances = (
        rec_alloc_variance != ZERO_DEC or alloc_part_variance != ZERO_DEC
    )
    has_record_inconsistencies = bool(inconsistent_record_ids)
    has_missing_records = (
        bool(unrecorded_item_ids)
        or bool(unpriced_item_ids)
        or bool(unallocated_record_ids)
        or bool(orphaned_split_ids)
    )

    if not has_variances and not has_record_inconsistencies and not has_missing_records:
        reconciliation_status = "RECONCILED"
        is_reconciled = True
        reconciliation_accuracy_pct = 100.0
    elif has_variances or has_record_inconsistencies:
        reconciliation_status = "VARIANCE_DETECTED"
        is_reconciled = False
        reconciliation_accuracy_pct = 0.0
    else:
        reconciliation_status = "INCOMPLETE_RECORDS"
        is_reconciled = False
        reconciliation_accuracy_pct = 100.0 if not has_variances else 0.0

    # Group Headroom
    if recorded_expenditure <= total_budget_dec:
        rem_group = total_budget_dec - recorded_expenditure
        over_group = ZERO_DEC
        group_breached = False
    else:
        rem_group = ZERO_DEC
        over_group = recorded_expenditure - total_budget_dec
        group_breached = True

    # Participant Breakdown
    participant_breakdown: List[ParticipantBudgetBreakdownSchema] = []
    for uid, ctx in participant_contexts.items():
        alloc = ctx["allocated"]
        ceil = ctx["personalCeiling"]
        if alloc <= ceil:
            rem_p = ceil - alloc
            over_p = ZERO_DEC
            p_breached = False
        else:
            rem_p = ZERO_DEC
            over_p = alloc - ceil
            p_breached = True

        participant_breakdown.append(
            ParticipantBudgetBreakdownSchema(
                userId=uid,
                displayName=ctx["displayName"],
                roomRole=ctx["roomRole"],
                weightShare=ctx["weightShare"],
                allocatedAmount=alloc,
                personalBudgetCeiling=ceil,
                remainingPersonalHeadroom=rem_p,
                overBudgetAmount=over_p,
                isPersonalBudgetBreached=p_breached,
            )
        )

    if not observed_methods:
        allocation_method = "even"
    elif len(observed_methods) == 1:
        allocation_method = next(iter(observed_methods))
    else:
        allocation_method = "mixed"

    now_utc = datetime.now(timezone.utc)

    accounting_schema = BudgetAccountingSchema(
        totalTripBudget=total_budget_dec,
        plannedExpenditure=planned_expenditure,
        recordedExpenditure=recorded_expenditure,
        allocatedExpenditure=allocated_expenditure,
        plannedVsRecordedVariance=planned_vs_recorded_variance,
        remainingGroupBudget=rem_group,
        groupOverBudgetAmount=over_group,
        isGroupBudgetBreached=group_breached,
        allocationMethod=allocation_method,
        participantCount=num_members,
        participants=participant_breakdown,
    )

    audit_schema = LedgerAuditReceiptSchema(
        recordedExpenditure=recorded_expenditure,
        allocatedExpenditure=allocated_expenditure,
        participantAllocationsTotal=participant_allocations_total,
        recordedAllocatedVariance=rec_alloc_variance,
        allocatedParticipantVariance=alloc_part_variance,
        isReconciled=is_reconciled,
        reconciliationAccuracyPct=reconciliation_accuracy_pct,
        reconciliationStatus=reconciliation_status,
        unrecordedItemIds=unrecorded_item_ids,
        unpricedItemIds=unpriced_item_ids,
        unallocatedRecordIds=unallocated_record_ids,
        inconsistentRecordIds=inconsistent_record_ids,
        orphanedSplitIds=orphaned_split_ids,
        auditTimestamp=now_utc,
    )

    return accounting_schema, audit_schema


def get_trip_analytics_report(
    db: Session,
    trip_id: str,
    current_user: User,
) -> TripAnalyticsResponse:
    """Retrieve full planning session analytics and verifiable 100% budget ledger audit.

    - Requires authenticated caller to be a verified Trip Room participant.
    - Strictly isolates all analytics queries to trip_id.
    - Read-only; never mutates persisted records.
    """
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    # 1. Memberships
    memberships = db.scalars(
        select(TripMembership)
        .options(joinedload(TripMembership.user))
        .where(TripMembership.trip_id == trip_id)
        .order_by(TripMembership.joined_at.asc(), TripMembership.user_id.asc())
    ).all()
    total_participants = len(memberships)

    # 2. Activity counts
    total_items = db.scalar(
        select(func.count()).select_from(ItineraryItem).where(
            ItineraryItem.trip_id == trip_id
        )
    ) or 0

    total_chat_msgs = db.scalar(
        select(func.count()).select_from(ChatMessage).where(
            ChatMessage.trip_id == trip_id
        )
    ) or 0

    # 3. Session Metrics
    (
        started_at,
        ended_at,
        duration_sec,
        duration_fmt,
        is_active,
    ) = compute_planning_duration(db, trip)

    hist_peak, live_planners = compute_peak_concurrency_estimate(
        db, trip_id, total_members=total_participants
    )

    session_metrics = SessionMetricsSchema(
        planningStartedAt=started_at,
        finalizedAt=ended_at,
        planningDurationSeconds=duration_sec,
        planningDurationFormatted=duration_fmt,
        isSessionActive=is_active,
        historicalPeakConcurrentPlanners=hist_peak,
        concurrencyEstimateMethod="5_minute_sliding_inactivity_window",
        liveActivePlanners=live_planners,
        totalParticipants=total_participants,
        totalItineraryItems=int(total_items),
        totalChatMessages=int(total_chat_msgs),
    )

    # 4. AI Concierge Usage Metrics
    ai_metrics = compute_ai_concierge_metrics(db, trip_id)

    # 5. Conflict Analytics
    conflict_metrics = compute_conflict_analytics(db, trip_id)

    # 6. Budget Accounting & Ledger Audit Receipt
    budget_accounting, ledger_audit = compute_budget_accounting_and_audit(
        db, trip, list(memberships)
    )

    currency = (
        trip.destination_rel.currency
        if trip.destination_rel and trip.destination_rel.currency
        else "EUR"
    )

    return TripAnalyticsResponse(
        tripId=trip.id,
        tripName=trip.name,
        destination=trip.destination,
        status=trip.status,
        isLocked=trip.is_locked,
        currency=currency,
        sessionMetrics=session_metrics,
        aiUsage=ai_metrics,
        conflictMetrics=conflict_metrics,
        budgetAccounting=budget_accounting,
        ledgerAudit=ledger_audit,
    )
