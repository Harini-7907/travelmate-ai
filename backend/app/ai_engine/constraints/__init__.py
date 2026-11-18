"""Deterministic Hard-Constraint Matcher & Weighted Candidate Ranker Module."""

from app.ai_engine.constraints.matcher import (
    ConstraintFilterResult,
    HardConstraintContext,
    RejectedVenueRecord,
    RejectionReasonDetail,
    build_trip_constraint_context,
    filter_candidates,
    haversine_distance_km,
)
from app.ai_engine.constraints.ranker import (
    BUDGET_HEADROOM_WEIGHT,
    PROXIMITY_WEIGHT,
    RATING_WEIGHT,
    RankedCandidate,
    RankedRecommendationResult,
    compute_budget_headroom_score,
    compute_proximity_score,
    compute_rating_score,
    rank_candidates,
    retrieve_filter_and_rank_for_destination,
    retrieve_filter_and_rank_venues,
    score_candidate,
)

__all__ = [
    "haversine_distance_km",
    "RejectionReasonDetail",
    "RejectedVenueRecord",
    "HardConstraintContext",
    "ConstraintFilterResult",
    "build_trip_constraint_context",
    "filter_candidates",
    "PROXIMITY_WEIGHT",
    "RATING_WEIGHT",
    "BUDGET_HEADROOM_WEIGHT",
    "RankedCandidate",
    "RankedRecommendationResult",
    "compute_proximity_score",
    "compute_rating_score",
    "compute_budget_headroom_score",
    "score_candidate",
    "rank_candidates",
    "retrieve_filter_and_rank_venues",
    "retrieve_filter_and_rank_for_destination",
]
