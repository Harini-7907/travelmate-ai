from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.ai_engine.constraints.matcher import (
    ConstraintFilterResult,
    HardConstraintContext,
    build_trip_constraint_context,
    filter_candidates,
)
from app.models.collaboration import Interaction
from app.models.destination import Venue
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.recommendation import (
    CoordinatesSchema,
    OperatingHoursSchema,
    RecommendationItemSchema,
    RecommendationRailResponse,
    RejectionHighlightSchema,
)

DEFAULT_ALPHA: float = 0.60


def _sigmoid(x: float) -> float:
    """Stable sigmoid function bounded strictly in (0.0, 1.0)."""
    if x >= 15.0:
        return 1.0
    if x <= -15.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def compute_dietary_affinity(user: User, venue: Venue) -> float:
    """Deterministic dietary affinity for cold-start users.

    - If user has no dietary restrictions: 0.50 (neutral baseline).
    - If user has restrictions: venue already passed hard constraints (UserTags <= VenueTags).
      Measures specialization match ratio in [0.80, 1.00].
    """
    user_tags: Set[str] = {
        t.strip().lower() for t in (user.dietary_tags or []) if t and t.strip()
    }
    if not user_tags:
        return 0.50

    venue_tags: Set[str] = {
        t.strip().lower() for t in (venue.dietary_tags or []) if t and t.strip()
    }
    # Breadth ratio: ratio of user's required tags to total venue tags
    breadth_ratio = len(user_tags) / max(1, len(venue_tags))
    return min(1.0, 0.50 + 0.30 * 1.0 + 0.20 * breadth_ratio)


def compute_content_score(
    venue: Venue,
    user: User,
    user_category_net: Dict[str, int],
    latest_direct_venue_val: Optional[float],
    user_has_interactions: bool,
) -> float:
    """Compute content-based score in [0.0, 1.0] with personal preferences accounting for 75%."""
    # Rating score [0.0, 1.0]
    rating_score = max(0.0, min(1.0, (venue.rating or 4.0) / 5.0))

    # Personal budget headroom [0.0, 1.0]
    ceiling = Decimal(str(user.budget_ceiling)) if user.budget_ceiling else Decimal("500.00")
    venue_price = Decimal(str(venue.price_per_person or "0.00"))
    if ceiling > 0:
        headroom_score = float(max(Decimal("0.0"), min(Decimal("1.0"), Decimal("1.0") - (venue_price / ceiling))))
    else:
        headroom_score = 0.50

    if not user_has_interactions:
        # Cold-start profile fallback
        dietary_score = compute_dietary_affinity(user, venue)
        return round(0.40 * rating_score + 0.35 * headroom_score + 0.25 * dietary_score, 4)

    # Active user scoring
    cat = (venue.category or "").strip().lower()
    net_cat = user_category_net.get(cat, 0)
    # Calibrated category sigmoid: net +3 -> 0.917, net 0 -> 0.50, net -3 -> 0.083
    cat_score = _sigmoid(0.8 * float(net_cat))

    # Direct venue interaction signal: 1.0 if liked, 0.0 if disliked, 0.50 if unvisited
    direct_score = latest_direct_venue_val if latest_direct_venue_val is not None else 0.50

    # 50% category affinity + 25% direct venue + 15% rating + 10% headroom = 100%
    score = 0.50 * cat_score + 0.25 * direct_score + 0.15 * rating_score + 0.10 * headroom_score
    return round(max(0.0, min(1.0, score)), 4)


def compute_collaborative_score(
    venue: Venue,
    co_traveler_venue_vals: Dict[str, float],
    peer_venue_vals: Dict[str, float],
    co_traveler_cat_nets: Dict[str, int],
    peer_cat_nets: Dict[str, int],
) -> Tuple[float, float, int]:
    """Compute collaborative score in [0.0, 1.0], returning (score, raw_signal, total_collab_count).

    - RawSignal = 2.0 * CoNet_v + 1.0 * CoNet_cat + 1.0 * PeerNet_v + 0.5 * PeerNet_cat
    - TotalCollabCount = total actual non-neutral feedback items recorded.
    """
    vid = venue.external_id or venue.id
    cat = (venue.category or "").strip().lower()

    # Direct venue signals
    co_net_v = co_traveler_venue_vals.get(vid, 0.0)
    peer_net_v = peer_venue_vals.get(vid, 0.0)

    # Category signals
    co_net_cat = float(co_traveler_cat_nets.get(cat, 0))
    peer_net_cat = float(peer_cat_nets.get(cat, 0))

    raw_signal = 2.0 * co_net_v + 1.0 * co_net_cat + 1.0 * peer_net_v + 0.5 * peer_net_cat

    # Count actual non-neutral feedback items
    total_count = (
        (1 if vid in co_traveler_venue_vals else 0)
        + (1 if vid in peer_venue_vals else 0)
        + (1 if cat in co_traveler_cat_nets else 0)
        + (1 if cat in peer_cat_nets else 0)
    )

    # Normalization: neutral midpoint 0.50 when raw_signal == 0
    score = _sigmoid(0.5 * raw_signal)
    return round(score, 4), round(raw_signal, 4), total_count


def compute_hybrid_score(
    content_score: float,
    collaborative_score: float,
    alpha: float = DEFAULT_ALPHA,
) -> float:
    """Combine content-based and collaborative scores via alpha interpolation."""
    clamped_alpha = max(0.0, min(1.0, alpha))
    score = clamped_alpha * content_score + (1.0 - clamped_alpha) * collaborative_score
    return round(score, 4)


def generate_recommendation_reason(
    content_score: float,
    collaborative_score: float,
    total_collab_count: int,
    raw_signal: float,
    user_has_interactions: bool,
    venue: Venue,
    user_category_net: Dict[str, int],
    latest_direct_val: Optional[float],
) -> str:
    """Generate a transparent, truthful user-facing rationale distinguishing cold-starts from feedback."""
    cat = (venue.category or "").strip().lower()
    net_cat = user_category_net.get(cat, 0)
    reasons: List[str] = []

    # 1. Content component rationale
    if user_has_interactions:
        if latest_direct_val == 1.0:
            reasons.append("You previously liked this venue")
        elif net_cat > 0:
            reasons.append(f"Matches your preference for {venue.category} (+{net_cat} net likes)")
        elif net_cat < 0:
            reasons.append(f"In your lower-affinity category {venue.category}")
        else:
            reasons.append(f"Solid option in {venue.category}")
    else:
        reasons.append(f"Highly rated {venue.category} fitting your profile")

    # 2. Collaborative component rationale
    if total_collab_count == 0:
        reasons.append("fits your group's constraints; no collaborative feedback is available yet.")
    elif raw_signal > 1.0:
        reasons.append("endorsed by your Lisbon travel group and peers.")
    elif raw_signal < -1.0:
        reasons.append("received mixed or negative peer feedback.")
    else:
        reasons.append("mixed reviews across your travel group and peers.")

    return "; ".join(reasons)


def generate_hybrid_recommendations(
    db: Session,
    trip: Trip,
    requesting_user: User,
    limit: int = 5,
    category: Optional[str] = None,
    alpha: float = DEFAULT_ALPHA,
) -> RecommendationRailResponse:
    """Central orchestration service for the Hybrid Recommendation Engine (PRD Section 6.3 & FR-3.2)."""
    # 1. Load active participants for the trip
    participants: List[User] = []
    member_user_ids: Set[str] = set()

    leader = db.get(User, trip.leader_user_id)
    if leader:
        participants.append(leader)
        member_user_ids.add(leader.id)

    memberships = db.scalars(
        select(TripMembership)
        .options(joinedload(TripMembership.user))
        .where(TripMembership.trip_id == trip.id)
    ).all()

    for m in memberships:
        if m.user and m.user.id not in member_user_ids:
            participants.append(m.user)
            member_user_ids.add(m.user.id)

    # 2. Build hard constraint context from trip, participants, and category filter
    constraint_context = build_trip_constraint_context(
        db=db,
        trip=trip,
        participants=participants,
        category=category,
    )

    # 3. Load candidate venues for destination
    dest_name = trip.destination.strip()
    all_venues = list(
        db.scalars(
            select(Venue)
            .options(joinedload(Venue.dietary_tag_rows))
            .where(func.lower(Venue.destination) == dest_name.lower())
        )
        .unique()
        .all()
    )

    # 4. HARD CONSTRAINTS MUST ALWAYS WIN: filter candidates before scoring
    filter_result: ConstraintFilterResult = filter_candidates(all_venues, constraint_context)

    # Format rejection highlights
    rejection_highlights: List[RejectionHighlightSchema] = [
        RejectionHighlightSchema(
            venueId=r.venue_id,
            venueName=r.venue_name,
            reasonCodes=r.reason_codes,
        )
        for r in filter_result.rejected_venues
    ]

    # If zero candidates survive hard constraints, return empty list immediately
    if not filter_result.eligible_venues:
        return RecommendationRailResponse(
            tripId=trip.id,
            destination=dest_name,
            totalEligibleCount=0,
            rejectedCount=len(filter_result.rejected_venues),
            alpha=alpha,
            userHasInteractions=False,
            items=[],
            recommendations=[],
            rejectionHighlights=rejection_highlights,
        )

    # Map internal venue ID to external_id for robust interaction resolution
    venue_id_map: Dict[str, str] = {}
    for v in all_venues:
        ext = v.external_id or v.id
        venue_id_map[v.id] = ext
        if v.external_id:
            venue_id_map[v.external_id] = ext

    # 5. Extract requesting user's historical interactions
    user_interactions = list(
        db.scalars(
            select(Interaction)
            .where(Interaction.user_id == requesting_user.id)
            .order_by(Interaction.created_at.desc())
        ).all()
    )

    # User category net affinity & latest direct venue interactions
    user_category_net: Dict[str, int] = {}
    latest_direct_venue_val: Dict[str, float] = {}

    for ix in user_interactions:
        cat_norm = ix.category.strip().lower()
        if cat_norm not in user_category_net:
            user_category_net[cat_norm] = 0
        user_category_net[cat_norm] += 1 if ix.liked else -1

        if ix.venue_id:
            resolved_vid = venue_id_map.get(ix.venue_id, ix.venue_id)
            if resolved_vid not in latest_direct_venue_val:
                latest_direct_venue_val[resolved_vid] = 1.0 if ix.liked else 0.0
            if ix.venue_id not in latest_direct_venue_val:
                latest_direct_venue_val[ix.venue_id] = 1.0 if ix.liked else 0.0

    user_has_interactions = len(user_interactions) > 0

    # 6. Extract collaborative interactions within trip destination (EXCLUDING requesting user)
    # Identify co-travelers: current trip participants (minus requesting user)
    co_traveler_ids: Set[str] = {uid for uid in member_user_ids if uid != requesting_user.id}

    # Verify historical co-traveler provenance strictly against legitimate shared trip history in the database.
    # Arbitrary or client-supplied IDs cannot be elevated to co-traveler weighting (W_co = 2.0).
    user_trip_ids = set(
        db.scalars(
            select(TripMembership.trip_id).where(TripMembership.user_id == requesting_user.id)
        ).all()
    )
    user_trip_ids.update(
        db.scalars(
            select(Trip.id).where(Trip.leader_user_id == requesting_user.id)
        ).all()
    )

    if user_trip_ids:
        verified_co_traveler_ids = set(
            db.scalars(
                select(TripMembership.user_id).where(
                    TripMembership.trip_id.in_(user_trip_ids),
                    TripMembership.user_id != requesting_user.id,
                )
            ).all()
        )
        verified_co_traveler_ids.update(
            db.scalars(
                select(Trip.leader_user_id).where(
                    Trip.id.in_(user_trip_ids),
                    Trip.leader_user_id != requesting_user.id,
                )
            ).all()
        )

        for ix in user_interactions:
            for ct in ix.co_traveled_with or []:
                if ct != requesting_user.id and ct in verified_co_traveler_ids:
                    co_traveler_ids.add(ct)

    # Query all destination interactions excluding requesting user
    collab_interactions = list(
        db.scalars(
            select(Interaction)
            .where(
                func.lower(Interaction.destination) == dest_name.lower(),
                Interaction.user_id != requesting_user.id,
            )
            .order_by(Interaction.created_at.desc())
        ).all()
    )

    # Latest direct interaction per (user, venue) and category counts per user
    co_user_venue_latest: Dict[Tuple[str, str], float] = {}
    peer_user_venue_latest: Dict[Tuple[str, str], float] = {}

    co_user_cat_net: Dict[Tuple[str, str], int] = {}
    peer_user_cat_net: Dict[Tuple[str, str], int] = {}

    for ix in collab_interactions:
        uid = ix.user_id
        is_co = uid in co_traveler_ids
        vid = venue_id_map.get(ix.venue_id, ix.venue_id) if ix.venue_id else None
        cat_norm = ix.category.strip().lower()

        if vid:
            key = (uid, vid)
            if is_co:
                if key not in co_user_venue_latest:
                    co_user_venue_latest[key] = 1.0 if ix.liked else -1.0
            else:
                if key not in peer_user_venue_latest:
                    peer_user_venue_latest[key] = 1.0 if ix.liked else -1.0

        cat_key = (uid, cat_norm)
        if is_co:
            co_user_cat_net[cat_key] = co_user_cat_net.get(cat_key, 0) + (1 if ix.liked else -1)
        else:
            peer_user_cat_net[cat_key] = peer_user_cat_net.get(cat_key, 0) + (1 if ix.liked else -1)

    # Sum up into CoNet_v, PeerNet_v, CoNet_cat, PeerNet_cat
    co_traveler_venue_vals: Dict[str, float] = {}
    for (u_id, v_id), val in co_user_venue_latest.items():
        co_traveler_venue_vals[v_id] = co_traveler_venue_vals.get(v_id, 0.0) + val

    peer_venue_vals: Dict[str, float] = {}
    for (u_id, v_id), val in peer_user_venue_latest.items():
        peer_venue_vals[v_id] = peer_venue_vals.get(v_id, 0.0) + val

    co_traveler_cat_nets: Dict[str, int] = {}
    for (u_id, c_norm), val in co_user_cat_net.items():
        clamped_val = max(-3, min(3, val))
        co_traveler_cat_nets[c_norm] = co_traveler_cat_nets.get(c_norm, 0) + clamped_val

    peer_cat_nets: Dict[str, int] = {}
    for (u_id, c_norm), val in peer_user_cat_net.items():
        clamped_val = max(-3, min(3, val))
        peer_cat_nets[c_norm] = peer_cat_nets.get(c_norm, 0) + clamped_val

    # 7. Score all eligible venues
    candidate_items: List[RecommendationItemSchema] = []

    for v in filter_result.eligible_venues:
        vid = v.external_id or v.id
        direct_val = latest_direct_venue_val.get(v.id) or latest_direct_venue_val.get(v.external_id)

        c_score = compute_content_score(
            venue=v,
            user=requesting_user,
            user_category_net=user_category_net,
            latest_direct_venue_val=direct_val,
            user_has_interactions=user_has_interactions,
        )

        collab_score, raw_signal, total_count = compute_collaborative_score(
            venue=v,
            co_traveler_venue_vals=co_traveler_venue_vals,
            peer_venue_vals=peer_venue_vals,
            co_traveler_cat_nets=co_traveler_cat_nets,
            peer_cat_nets=peer_cat_nets,
        )

        h_score = compute_hybrid_score(c_score, collab_score, alpha=alpha)

        reason = generate_recommendation_reason(
            content_score=c_score,
            collaborative_score=collab_score,
            total_collab_count=total_count,
            raw_signal=raw_signal,
            user_has_interactions=user_has_interactions,
            venue=v,
            user_category_net=user_category_net,
            latest_direct_val=direct_val,
        )

        hours_schema = None
        if v.hours_open and v.hours_close:
            hours_schema = OperatingHoursSchema(
                open=v.hours_open.strftime("%H:%M:%S"),
                close=v.hours_close.strftime("%H:%M:%S"),
            )

        coords_schema = None
        if v.lat is not None and v.lng is not None:
            coords_schema = CoordinatesSchema(lat=v.lat, lng=v.lng)

        candidate_items.append(
            RecommendationItemSchema(
                venueId=vid,
                name=v.name,
                category=v.category,
                pricePerPerson=Decimal(str(v.price_per_person)),
                rating=v.rating,
                dietaryTags=list(v.dietary_tags),
                contentScore=c_score,
                collaborativeScore=collab_score,
                hybridScore=h_score,
                recommendationReason=reason,
                hours=hours_schema,
                coordinates=coords_schema,
            )
        )

    # 8. Deterministic sort:
    # 1) hybridScore DESC
    # 2) contentScore DESC
    # 3) rating DESC
    # 4) pricePerPerson ASC
    # 5) venueId ASC
    candidate_items.sort(
        key=lambda item: (
            -item.hybrid_score,
            -item.content_score,
            -item.rating,
            item.price_per_person,
            item.venue_id,
        )
    )

    # Slice top-k results
    top_recommendations = candidate_items[: max(1, limit)]

    return RecommendationRailResponse(
        tripId=trip.id,
        destination=dest_name,
        totalEligibleCount=len(filter_result.eligible_venues),
        rejectedCount=len(filter_result.rejected_venues),
        alpha=alpha,
        userHasInteractions=user_has_interactions,
        items=top_recommendations,
        recommendations=top_recommendations,
        rejectionHighlights=rejection_highlights,
    )
