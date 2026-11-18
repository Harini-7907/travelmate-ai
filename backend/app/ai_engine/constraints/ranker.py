from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai_engine.constraints.matcher import (
    ConstraintFilterResult,
    HardConstraintContext,
    RejectedVenueRecord,
    filter_candidates,
    haversine_distance_km,
)
from app.ai_engine.rag.retriever import (
    RetrievalVectorProvider,
    compute_lexical_relevance,
    default_lexical_vectorizer,
)
from app.models.destination import Venue

# Mandatory PRD Section 6.2 weights (DO NOT MODIFY)
PROXIMITY_WEIGHT: float = 0.40
RATING_WEIGHT: float = 0.30
BUDGET_HEADROOM_WEIGHT: float = 0.30


@dataclass(frozen=True)
class RankedCandidate:
    """Eligible candidate venue scored via the PRD 40/30/30 weighted formula."""

    venue: Venue
    venue_id: str
    venue_name: str
    proximity_score: float
    rating_score: float
    budget_headroom_score: float
    final_score: float
    distance_km: Optional[float] = None
    lexical_relevance: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "venueId": self.venue_id,
            "venueName": self.venue_name,
            "category": self.venue.category,
            "pricePerPerson": (
                float(self.venue.price_per_person)
                if self.venue.price_per_person is not None
                else 0.0
            ),
            "rating": self.venue.rating,
            "dietaryTags": list(self.venue.dietary_tags),
            "distanceKm": (
                round(self.distance_km, 4)
                if self.distance_km is not None
                else None
            ),
            "scores": {
                "proximity": self.proximity_score,
                "rating": self.rating_score,
                "budgetHeadroom": self.budget_headroom_score,
                "final": self.final_score,
                "lexicalRelevance": self.lexical_relevance,
            },
        }


@dataclass
class RankedRecommendationResult:
    """Complete result of retrieval, hard-constraint filtering, and 40/30/30 ranking."""

    ranked_candidates: List[RankedCandidate] = field(default_factory=list)
    rejected_venues: List[RejectedVenueRecord] = field(default_factory=list)
    effective_budget_ceiling: Optional[Decimal] = None
    required_dietary_tags: List[str] = field(default_factory=list)

    @property
    def top_candidate(self) -> Optional[RankedCandidate]:
        return self.ranked_candidates[0] if self.ranked_candidates else None


def compute_proximity_score(
    venue: Venue,
    anchor_lat: Optional[float],
    anchor_lng: Optional[float],
    radius_km: float,
    precomputed_distance_km: Optional[float] = None,
) -> Tuple[float, Optional[float]]:
    """Compute normalized proximity score in [0.0, 1.0] and distance in km.

    - If no anchor is specified, returns (1.0, None).
    - If anchor is specified but venue coordinates or radius are invalid/missing, returns (0.0, None).
    - Otherwise returns (clamp(1 - d / radius_km, 0, 1), d).
    """
    if anchor_lat is None or anchor_lng is None:
        return 1.0, None

    if venue.lat is None or venue.lng is None or radius_km <= 0.0:
        return 0.0, None

    dist_km = (
        precomputed_distance_km
        if precomputed_distance_km is not None
        else haversine_distance_km(anchor_lat, anchor_lng, venue.lat, venue.lng)
    )
    raw = 1.0 - (dist_km / float(radius_km))
    normalized = round(max(0.0, min(1.0, raw)), 6)
    return normalized, dist_km


def compute_rating_score(rating: Optional[float]) -> float:
    """Normalize a 0..5 venue rating to [0.0, 1.0]; missing ratings safely yield 0.0."""
    if rating is None:
        return 0.0
    try:
        val = float(rating)
    except (TypeError, ValueError):
        return 0.0
    if val <= 0.0:
        return 0.0
    return round(max(0.0, min(1.0, val / 5.0)), 6)


def compute_budget_headroom_score(
    price_per_person: Optional[Decimal | float],
    budget_ceiling: Optional[Decimal | float],
) -> float:
    """Normalize budget headroom ((ceiling - price) / ceiling) to [0.0, 1.0].

    Safely returns 0.0 when budget_ceiling is missing, zero, or non-positive,
    or when price_per_person is missing.
    """
    if budget_ceiling is None or price_per_person is None:
        return 0.0
    try:
        ceiling_dec = Decimal(str(budget_ceiling))
        price_dec = Decimal(str(price_per_person))
    except Exception:
        return 0.0

    if ceiling_dec <= Decimal("0.00"):
        return 0.0

    margin = ceiling_dec - price_dec
    if margin <= Decimal("0.00"):
        return 0.0

    raw = float(margin / ceiling_dec)
    return round(max(0.0, min(1.0, raw)), 6)


def score_candidate(
    venue: Venue,
    context: HardConstraintContext,
    precomputed_distance_km: Optional[float] = None,
    lexical_relevance: float = 0.0,
) -> RankedCandidate:
    """Compute component scores and exact 40/30/30 final score for a single eligible venue."""
    vid = venue.external_id or venue.id
    prox_score, dist_km = compute_proximity_score(
        venue=venue,
        anchor_lat=context.anchor_lat,
        anchor_lng=context.anchor_lng,
        radius_km=context.radius_km,
        precomputed_distance_km=precomputed_distance_km,
    )
    rat_score = compute_rating_score(venue.rating)
    headroom_score = compute_budget_headroom_score(
        price_per_person=venue.price_per_person,
        budget_ceiling=context.effective_budget_ceiling,
    )

    final = round(
        (PROXIMITY_WEIGHT * prox_score)
        + (RATING_WEIGHT * rat_score)
        + (BUDGET_HEADROOM_WEIGHT * headroom_score),
        6,
    )

    return RankedCandidate(
        venue=venue,
        venue_id=vid,
        venue_name=venue.name,
        proximity_score=prox_score,
        rating_score=rat_score,
        budget_headroom_score=headroom_score,
        final_score=final,
        distance_km=dist_km,
        lexical_relevance=round(max(0.0, min(1.0, lexical_relevance)), 6),
    )


def rank_candidates(
    eligible_venues: Sequence[Venue],
    context: HardConstraintContext,
    distances_km: Optional[Dict[str, Optional[float]]] = None,
    lexical_scores: Optional[Dict[str, float]] = None,
) -> List[RankedCandidate]:
    """Score and deterministically rank already-filtered eligible candidate venues.

    Formula:
        Score = 0.40 * Proximity + 0.30 * Rating + 0.30 * Budget Headroom

    Deterministic Tie-Breaking Order:
        1. Higher final_score
        2. Higher proximity_score
        3. Higher rating_score
        4. Higher budget_headroom_score
        5. Lower price_per_person
        6. Higher lexical_relevance
        7. Ascending venue_id (lexicographical)
    """
    dist_map = distances_km or {}
    lex_map = lexical_scores or {}

    scored: List[RankedCandidate] = []
    for venue in eligible_venues:
        vid = venue.external_id or venue.id
        candidate = score_candidate(
            venue=venue,
            context=context,
            precomputed_distance_km=dist_map.get(vid),
            lexical_relevance=lex_map.get(vid, 0.0),
        )
        scored.append(candidate)

    scored.sort(
        key=lambda c: (
            -c.final_score,
            -c.proximity_score,
            -c.rating_score,
            -c.budget_headroom_score,
            float(c.venue.price_per_person)
            if c.venue.price_per_person is not None
            else float("inf"),
            -c.lexical_relevance,
            c.venue_id,
        )
    )
    return scored


def retrieve_filter_and_rank_venues(
    venues: Sequence[Venue],
    context: HardConstraintContext,
    query: str = "",
    provider: Optional[RetrievalVectorProvider] = None,
) -> RankedRecommendationResult:
    """Execute the strict 4-step pipeline:
    1. Compute lexical retrieval relevance over candidate destination venues.
    2. Apply all deterministic hard constraints (filter_candidates).
    3. Score and rank ONLY eligible venues using the exact 40/30/30 PRD formula.
    4. Return ranked eligible candidates and structured rejection reasons.

    Guarantee: Retrieval relevance can NEVER cause a venue that violates any hard
    constraint to enter ranked_candidates.
    """
    vectorizer = provider or default_lexical_vectorizer

    # Step 1: Lexical retrieval relevance computation
    lexical_scores: Dict[str, float] = {}
    if query and query.strip():
        for v in venues:
            vid = v.external_id or v.id
            lexical_scores[vid] = compute_lexical_relevance(
                query, v, provider=vectorizer
            )
    else:
        for v in venues:
            vid = v.external_id or v.id
            lexical_scores[vid] = 0.0

    # Step 2: Deterministic hard-constraint filtering
    filter_res: ConstraintFilterResult = filter_candidates(venues, context)

    # Step 3: 40/30/30 ranking over ONLY eligible venues
    ranked = rank_candidates(
        eligible_venues=filter_res.eligible_venues,
        context=context,
        distances_km=filter_res.distances_km,
        lexical_scores=lexical_scores,
    )

    # Step 4: Return eligible ranked candidates and structured rejections
    return RankedRecommendationResult(
        ranked_candidates=ranked,
        rejected_venues=filter_res.rejected_venues,
        effective_budget_ceiling=filter_res.effective_budget_ceiling,
        required_dietary_tags=filter_res.required_dietary_tags,
    )


def retrieve_filter_and_rank_for_destination(
    db: Session,
    destination: str,
    context: HardConstraintContext,
    query: str = "",
    provider: Optional[RetrievalVectorProvider] = None,
) -> RankedRecommendationResult:
    """Query destination venues from the database, apply hard constraints, and rank."""
    venues = db.scalars(
        select(Venue).where(
            func.lower(Venue.destination) == destination.strip().lower()
        )
    ).all()
    return retrieve_filter_and_rank_venues(
        venues=venues,
        context=context,
        query=query,
        provider=provider,
    )
