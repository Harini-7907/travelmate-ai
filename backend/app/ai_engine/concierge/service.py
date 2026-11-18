from __future__ import annotations

from datetime import datetime, time, timezone
from decimal import Decimal, ROUND_HALF_UP
import time as time_mod
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.ai_engine.concierge.llm_provider import (
    BaseConciergeSynthesizer,
    ConciergeSynthesisInput,
    DeterministicGroundedSynthesizer,
    get_concierge_synthesizer,
)
from app.ai_engine.concierge.parser import (
    ParsedConciergeQuery,
    SUPPORTED_CURRENCY,
    parse_concierge_question,
)
from app.ai_engine.constraints.matcher import (
    HardConstraintContext,
    build_trip_constraint_context,
)
from app.ai_engine.constraints.ranker import (
    RankedCandidate,
    retrieve_filter_and_rank_venues,
)
from app.ai_engine.rag.retriever import RetrievalVectorProvider
from app.api.deps import verify_trip_room_access
from app.core.config import settings
from app.core.exceptions import NotFoundException, PermissionDeniedException
from app.core.security import UserRole
from app.models.collaboration import ChatMessage
from app.models.destination import Venue
from app.models.enums import MessageType
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.concierge import (
    AIConciergeAskRequest,
    AIConciergeAskResponse,
    AIConciergeConstraintSummarySchema,
    AIConciergeParsedPreferencesSchema,
    AIConciergeRecommendationSchema,
    AIConciergeRejectionHighlightSchema,
    AIConciergeScoreBreakdownSchema,
    AIConciergeSourceSchema,
)


def _format_source_event_id(venue_id: str) -> str:
    """Format venue ID into PRD Section 7.3.3 sourceEvents format (e.g. 'v_3391' -> 'venue_3391')."""
    if venue_id.startswith("venue_"):
        return venue_id
    if venue_id.startswith("v_"):
        return f"venue_{venue_id[2:]}"
    return f"venue_{venue_id}"


def _format_time_str(val: Optional[time]) -> Optional[str]:
    return val.strftime("%H:%M") if val is not None else None


def _quantize_money(value: Decimal | float | int | None) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _load_destination_venues(db: Session, trip: Trip) -> List[Venue]:
    """Load all venues for the trip's destination (strictly scoped to the trip's destination)."""
    venues = list(
        db.scalars(
            select(Venue)
            .options(joinedload(Venue.dietary_tag_rows))
            .where(func.lower(Venue.destination) == trip.destination.strip().lower())
        )
        .unique()
        .all()
    )
    if not venues and trip.destination_id is not None:
        venues = list(
            db.scalars(
                select(Venue)
                .options(joinedload(Venue.dietary_tag_rows))
                .where(Venue.destination_id == trip.destination_id)
            )
            .unique()
            .all()
        )
    return venues


def _resolve_anchor_item(
    db: Session,
    trip_id: str,
    explicit_anchor_id: Optional[str],
    parsed: ParsedConciergeQuery,
) -> Optional[ItineraryItem]:
    """Resolve an anchor ItineraryItem strictly within the target trip (cross-trip isolated)."""
    if explicit_anchor_id is not None and explicit_anchor_id.strip():
        anchor = db.scalar(
            select(ItineraryItem)
            .options(joinedload(ItineraryItem.venue))
            .where(
                ItineraryItem.id == explicit_anchor_id.strip(),
                ItineraryItem.trip_id == trip_id,
            )
        )
        if anchor is None:
            raise NotFoundException(
                message=(
                    f"Anchor itinerary item '{explicit_anchor_id}' was not found "
                    f"in trip '{trip_id}'."
                ),
                error_code="ANCHOR_ITEM_NOT_FOUND",
            )
        return anchor

    # Automatic anchor lookup strictly within this trip's pinned items
    if parsed.anchor_time_hint is None and parsed.anchor_keyword_hint is None:
        return None

    trip_items = list(
        db.scalars(
            select(ItineraryItem)
            .options(joinedload(ItineraryItem.venue))
            .where(ItineraryItem.trip_id == trip_id)
        )
        .unique()
        .all()
    )
    if not trip_items:
        return None

    best_item: Optional[ItineraryItem] = None
    best_score = 0
    keyword = (parsed.anchor_keyword_hint or "").lower()

    for item in trip_items:
        score = 0
        if parsed.anchor_time_hint is not None:
            if item.start_time == parsed.anchor_time_hint:
                score += 4
            elif item.end_time == parsed.anchor_time_hint:
                score += 3
            elif item.start_time <= parsed.anchor_time_hint <= item.end_time:
                score += 2

        if keyword and item.venue is not None:
            v_cat = (item.venue.category or "").lower()
            v_name = (item.venue.name or "").lower()
            if keyword == v_cat or v_cat in keyword or keyword in v_name:
                score += 3
            else:
                # Partial token overlap against venue name/category
                kw_tokens = {tok for tok in keyword.split() if len(tok) >= 3}
                venue_tokens = set(v_name.split()) | {v_cat}
                if kw_tokens & venue_tokens:
                    score += 2

        if score > best_score:
            best_score = score
            best_item = item
        elif score > 0 and score == best_score and best_item is not None:
            if (item.day_index, item.start_time, item.id) < (
                best_item.day_index,
                best_item.start_time,
                best_item.id,
            ):
                best_item = item

    return best_item if best_score > 0 else None


def _build_recommendation_schema(
    candidate: RankedCandidate,
    currency: str,
) -> AIConciergeRecommendationSchema:
    return AIConciergeRecommendationSchema(
        venueId=candidate.venue_id,
        internalVenueId=candidate.venue.id,
        venueName=candidate.venue_name,
        category=candidate.venue.category,
        pricePerPerson=_quantize_money(candidate.venue.price_per_person),
        currency=currency,
        rating=round(float(candidate.venue.rating), 4),
        dietaryTags=list(candidate.venue.dietary_tags),
        openTime=_format_time_str(candidate.venue.hours_open),
        closeTime=_format_time_str(candidate.venue.hours_close),
        distanceKm=(
            round(candidate.distance_km, 4)
            if candidate.distance_km is not None
            else None
        ),
        scores=AIConciergeScoreBreakdownSchema(
            proximity=candidate.proximity_score,
            rating=candidate.rating_score,
            budgetHeadroom=candidate.budget_headroom_score,
            final=candidate.final_score,
            lexicalRelevance=candidate.lexical_relevance,
        ),
    )


def _build_source_schema(
    candidate: RankedCandidate,
    currency: str,
) -> AIConciergeSourceSchema:
    return AIConciergeSourceSchema(
        sourceId=_format_source_event_id(candidate.venue_id),
        venueId=candidate.venue_id,
        venueName=candidate.venue_name,
        destination=candidate.venue.destination,
        category=candidate.venue.category,
        pricePerPerson=_quantize_money(candidate.venue.price_per_person),
        currency=currency,
        rating=round(float(candidate.venue.rating), 4),
        dietaryTags=list(candidate.venue.dietary_tags),
        openTime=_format_time_str(candidate.venue.hours_open),
        closeTime=_format_time_str(candidate.venue.hours_close),
    )


def build_ai_suggestion_ws_payload(
    response: AIConciergeAskResponse,
    *,
    asked_by_user_id: str,
    asked_by_display_name: str,
    question: str,
) -> Dict[str, Any]:
    """Build the standardized privacy-safe payload for `trip.ai.suggestion` WebSocket broadcasts."""
    return {
        "askedByUserId": asked_by_user_id,
        "askedByDisplayName": asked_by_display_name,
        "question": question,
        **response.model_dump(by_alias=True, mode="json"),
    }


def _persist_ai_answer_message(
    db: Session,
    *,
    trip_id: str,
    user_id: str,
    answer: str,
    metadata: Dict[str, Any],
) -> ChatMessage:
    """Persist grounded AI Concierge response in chat_messages before any broadcast."""
    msg = ChatMessage(
        trip_id=trip_id,
        user_id=user_id,
        msg_type=MessageType.AI_ANSWER.value,
        body=answer,
        metadata_json=metadata,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


async def ask_trip_concierge(
    db: Session,
    trip_id: str,
    current_user: User,
    request: AIConciergeAskRequest,
    *,
    synthesizer: Optional[BaseConciergeSynthesizer] = None,
    vector_provider: Optional[RetrievalVectorProvider] = None,
    persist_message: bool = True,
) -> AIConciergeAskResponse:
    """Central grounded AI Concierge orchestration service (shared by REST & WebSocket).

    Strict Pipeline Order:
        1. Verify caller identity, anti-spoofing, and trip-room membership.
        2. Parse natural-language question deterministically (EUR-only currency safety).
        3. Resolve anchor itinerary item strictly within `trip_id`.
        4. Build HardConstraintContext across all active trip members + request/parsed overrides.
        5. Execute RAG lexical retrieval -> deterministic hard-constraint filtering -> 40/30/30 ranking.
        6. Synthesize grounded answer using ONLY eligible candidates (with structured ID grounding guard
           and deterministic fallback on zero candidates, provider error, or grounding failure).
        7. Persist `ChatMessage(msg_type="ai_answer")` BEFORE returning for any broadcast.
    """
    started_perf = time_mod.perf_counter()

    # 1. Anti-spoofing: request payload can NEVER override authenticated user or trip identity.
    if request.user_id is not None and request.user_id.strip() != current_user.id:
        raise PermissionDeniedException(
            message="Request payload 'userId' does not match the authenticated user.",
            error_code="USER_IDENTITY_MISMATCH",
        )
    if request.trip_id is not None and request.trip_id.strip() != trip_id:
        raise PermissionDeniedException(
            message="Request payload 'tripId' does not match the target trip room.",
            error_code="TRIP_IDENTITY_MISMATCH",
        )

    # Enforce trip-level RBAC membership (Viewer+ may query the AI Concierge).
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip room '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    dataset_currency = (
        trip.destination_rel.currency.upper()
        if trip.destination_rel is not None and trip.destination_rel.currency
        else settings.AI_CONCIERGE_DEFAULT_CURRENCY
    )
    if dataset_currency != SUPPORTED_CURRENCY:
        dataset_currency = SUPPORTED_CURRENCY

    # 2. Deterministic parsing
    has_structured_overrides = any(
        [
            request.anchor_item_id is not None,
            request.budget_ceiling_override is not None,
            request.radius_km is not None,
            request.requested_start_time is not None,
            request.requested_end_time is not None,
            request.category is not None,
            bool(request.dietary_tags),
        ]
    )
    parsed = parse_concierge_question(
        request.question,
        has_structured_overrides=has_structured_overrides,
    )
    parsed_schema = AIConciergeParsedPreferencesSchema.model_validate(
        parsed.to_schema_dict()
    )

    # 3. Validate explicit anchorItemId strictly against trip_id even before clarification return
    anchor_item = _resolve_anchor_item(
        db=db,
        trip_id=trip_id,
        explicit_anchor_id=request.anchor_item_id,
        parsed=parsed,
    )

    # Clarification short-circuit (unsupported currency, invalid values, or ambiguous prompt)
    if parsed.needs_clarification:
        clarification_text = (
            parsed.clarification_reason
            or "Please clarify your request with a category, EUR budget, dietary need, or time."
        )
        constraints_summary = AIConciergeConstraintSummarySchema(
            currency=dataset_currency,
            anchorItemId=anchor_item.id if anchor_item is not None else None,
            anchorTitle=(
                anchor_item.venue.name
                if anchor_item is not None and anchor_item.venue is not None
                else None
            ),
            transitBufferMinutes=settings.DEFAULT_TRANSIT_BUFFER_MINUTES,
        )
        latency_ms = round((time_mod.perf_counter() - started_perf) * 1000.0, 3)
        now_utc = datetime.now(timezone.utc)
        message_id: Optional[str] = None
        if persist_message:
            msg = _persist_ai_answer_message(
                db,
                trip_id=trip_id,
                user_id=current_user.id,
                answer=clarification_text,
                metadata={
                    "question": request.question,
                    "suggestedVenueId": None,
                    "recommendedVenueIds": [],
                    "sourceEvents": [],
                    "providerUsed": "deterministic",
                    "fallbackUsed": False,
                    "needsClarification": True,
                    "clarificationReason": clarification_text,
                    "rejectedCount": 0,
                    "latencyMs": latency_ms,
                },
            )
            message_id = msg.id
            now_utc = msg.created_at

        return AIConciergeAskResponse(
            answer=clarification_text,
            suggestedVenueId=None,
            recommendedVenueIds=[],
            sourceEvents=[],
            recommendations=[],
            sources=[],
            constraintsApplied=constraints_summary,
            parsedPreferences=parsed_schema,
            rejectedCount=0,
            rejectionHighlights=[],
            needsClarification=True,
            clarificationReason=clarification_text,
            providerUsed="deterministic",
            fallbackUsed=False,
            fallbackReason=None,
            messageId=message_id,
            generatedAt=now_utc,
            latencyMs=latency_ms,
        )

    # 4. Assemble HardConstraintContext across ALL active trip members + explicit/parsed overrides
    resolved_category = request.category or parsed.category
    resolved_budget_override: Optional[Decimal] = (
        request.budget_ceiling_override
        if request.budget_ceiling_override is not None
        else parsed.budget_ceiling
    )
    combined_additional_dietary: List[str] = []
    for tag in list(request.dietary_tags or []) + list(parsed.dietary_tags):
        if tag not in combined_additional_dietary:
            combined_additional_dietary.append(tag)

    resolved_start_time = request.requested_start_time or parsed.requested_start_time
    resolved_end_time = request.requested_end_time or parsed.requested_end_time
    apply_transit_buffer = False

    # If an activity/tour/meal anchor item is active and no explicit start time was provided,
    # enforce operating hours after the anchor ends + transit buffer (skip 24h lodging anchors).
    if (
        anchor_item is not None
        and resolved_start_time is None
        and (
            anchor_item.venue is None
            or anchor_item.venue.category.lower() != "lodging"
        )
        and anchor_item.end_time < time(23, 30)
    ):
        resolved_start_time = anchor_item.end_time
        apply_transit_buffer = True
    elif anchor_item is not None and resolved_start_time is not None:
        apply_transit_buffer = False

    resolved_radius_km = (
        request.radius_km
        if request.radius_km is not None
        else (
            parsed.radius_km
            if parsed.radius_km is not None
            else settings.DEFAULT_PROXIMITY_RADIUS_KM
        )
    )

    constraint_context: HardConstraintContext = build_trip_constraint_context(
        db=db,
        trip=trip,
        anchor_item=anchor_item,
        budget_ceiling_override=resolved_budget_override,
        additional_dietary_tags=combined_additional_dietary,
        requested_start_time=resolved_start_time,
        requested_end_time=resolved_end_time,
        apply_transit_buffer=apply_transit_buffer,
        transit_buffer_minutes=settings.DEFAULT_TRANSIT_BUFFER_MINUTES,
        radius_km=resolved_radius_km,
        category=resolved_category,
    )

    # Always enforce the group per-person budget limit alongside personal ceilings
    # (prevents User.budget_ceiling's default €500.00 from masking a tighter group trip budget).
    if trip.total_budget is not None and constraint_context.group_per_person_ceiling is None:
        member_count = db.scalar(
            select(func.count(TripMembership.user_id)).where(
                TripMembership.trip_id == trip.id
            )
        ) or 1
        constraint_context.group_per_person_ceiling = (
            Decimal(str(trip.total_budget)) / Decimal(max(1, int(member_count)))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # 5. Execute strict RAG -> Hard-Constraint Filter -> 40/30/30 Ranker pipeline
    destination_venues = _load_destination_venues(db, trip)
    ranking_result = retrieve_filter_and_rank_venues(
        venues=destination_venues,
        context=constraint_context,
        query=request.question,
        provider=vector_provider,
    )

    max_k = min(request.max_recommendations, settings.AI_CONCIERGE_MAX_CANDIDATES)
    top_eligible: List[RankedCandidate] = list(ranking_result.ranked_candidates[:max_k])
    eligible_by_id: Dict[str, RankedCandidate] = {c.venue_id: c for c in top_eligible}

    anchor_title: Optional[str] = (
        anchor_item.venue.name
        if anchor_item is not None and anchor_item.venue is not None
        else None
    )
    requested_time_summary: Optional[str] = None
    if resolved_start_time is not None and resolved_end_time is not None:
        requested_time_summary = (
            f"{resolved_start_time.strftime('%H:%M')}–{resolved_end_time.strftime('%H:%M')}"
        )
    elif resolved_start_time is not None:
        if apply_transit_buffer:
            requested_time_summary = (
                f"after {resolved_start_time.strftime('%H:%M')} "
                f"(+{settings.DEFAULT_TRANSIT_BUFFER_MINUTES} min transit buffer)"
            )
        else:
            requested_time_summary = resolved_start_time.strftime("%H:%M")

    # 6. Grounded Answer Synthesis (ONLY eligible candidates passed; rejected venues used solely
    #    for zero-result explanations and post-generation grounding validation).
    all_catalog_pairs: List[Tuple[str, str]] = [
        (v.external_id or v.id, v.name) for v in destination_venues
    ]
    synthesis_input = ConciergeSynthesisInput(
        question=request.question,
        destination=trip.destination,
        currency=dataset_currency,
        eligible_candidates=top_eligible,
        rejected_venues=ranking_result.rejected_venues,
        all_catalog_venues=all_catalog_pairs,
        effective_budget_ceiling=ranking_result.effective_budget_ceiling,
        required_dietary_tags=ranking_result.required_dietary_tags,
        anchor_description=anchor_title,
        requested_time_summary=requested_time_summary,
        radius_km=resolved_radius_km if constraint_context.proximity_active else None,
    )

    active_synthesizer = synthesizer or get_concierge_synthesizer()
    synthesis_result = await active_synthesizer.synthesize(synthesis_input)

    # Defense-in-depth invariant: verify returned IDs strictly belong to deterministic eligible set
    if top_eligible:
        invalid_returned_ids = [
            vid for vid in synthesis_result.recommended_venue_ids if vid not in eligible_by_id
        ]
        invalid_suggested = (
            synthesis_result.suggested_venue_id is None
            or synthesis_result.suggested_venue_id not in eligible_by_id
        )
        if invalid_returned_ids or invalid_suggested or not synthesis_result.recommended_venue_ids:
            synthesis_result = DeterministicGroundedSynthesizer().synthesize_sync(
                synthesis_input,
                fallback_used=True,
                fallback_reason="service_eligibility_guard_rejected_provider_ids",
            )
    else:
        if synthesis_result.suggested_venue_id is not None or synthesis_result.recommended_venue_ids:
            synthesis_result = DeterministicGroundedSynthesizer().synthesize_sync(
                synthesis_input,
                fallback_used=True,
                fallback_reason="service_zero_candidate_guard_triggered",
            )

    # Preserve exact deterministic 40/30/30 ordering for recommendations and sources
    recommendations = [
        _build_recommendation_schema(c, dataset_currency) for c in top_eligible
    ]
    sources = [_build_source_schema(c, dataset_currency) for c in top_eligible]
    source_events = [_format_source_event_id(c.venue_id) for c in top_eligible]
    recommended_ids = [c.venue_id for c in top_eligible]
    suggested_venue_id = (
        synthesis_result.suggested_venue_id
        if synthesis_result.suggested_venue_id in eligible_by_id
        else (top_eligible[0].venue_id if top_eligible else None)
    )

    rejection_highlights = [
        AIConciergeRejectionHighlightSchema(
            venueId=rej.venue_id,
            venueName=rej.venue_name,
            reasonCodes=rej.reason_codes,
            messages=[r.message for r in rej.reasons],
        )
        for rej in ranking_result.rejected_venues[:5]
    ]

    constraints_summary = AIConciergeConstraintSummarySchema(
        effectiveBudgetCeiling=(
            _quantize_money(ranking_result.effective_budget_ceiling)
            if ranking_result.effective_budget_ceiling is not None
            else None
        ),
        currency=dataset_currency,
        requiredDietaryTags=list(ranking_result.required_dietary_tags),
        category=constraint_context.category,
        requestedStartTime=_format_time_str(constraint_context.requested_start_time),
        requestedEndTime=_format_time_str(constraint_context.requested_end_time),
        anchorItemId=anchor_item.id if anchor_item is not None else None,
        anchorTitle=anchor_title,
        radiusKm=resolved_radius_km if constraint_context.proximity_active else None,
        proximityApplied=constraint_context.proximity_active,
        transitBufferMinutes=constraint_context.transit_buffer_minutes,
        transitBufferApplied=constraint_context.apply_transit_buffer,
    )

    latency_ms = round((time_mod.perf_counter() - started_perf) * 1000.0, 3)
    now_utc = datetime.now(timezone.utc)
    message_id = None

    # 7. Persist AI answer BEFORE returning (and before any Stage 3 WebSocket broadcast)
    if persist_message:
        persisted_msg = _persist_ai_answer_message(
            db,
            trip_id=trip_id,
            user_id=current_user.id,
            answer=synthesis_result.answer,
            metadata={
                "question": request.question,
                "suggestedVenueId": suggested_venue_id,
                "recommendedVenueIds": recommended_ids,
                "sourceEvents": source_events,
                "constraintsApplied": constraints_summary.model_dump(
                    by_alias=True, mode="json"
                ),
                "rejectedCount": len(ranking_result.rejected_venues),
                "providerUsed": synthesis_result.provider_used,
                "fallbackUsed": synthesis_result.fallback_used,
                "fallbackReason": synthesis_result.fallback_reason,
                "needsClarification": False,
                "latencyMs": latency_ms,
            },
        )
        message_id = persisted_msg.id
        now_utc = persisted_msg.created_at

    return AIConciergeAskResponse(
        answer=synthesis_result.answer,
        suggestedVenueId=suggested_venue_id,
        recommendedVenueIds=recommended_ids,
        sourceEvents=source_events,
        recommendations=recommendations,
        sources=sources,
        constraintsApplied=constraints_summary,
        parsedPreferences=parsed_schema,
        rejectedCount=len(ranking_result.rejected_venues),
        rejectionHighlights=rejection_highlights,
        needsClarification=False,
        clarificationReason=None,
        providerUsed=synthesis_result.provider_used,
        fallbackUsed=synthesis_result.fallback_used,
        fallbackReason=synthesis_result.fallback_reason,
        messageId=message_id,
        generatedAt=now_utc,
        latencyMs=latency_ms,
    )
