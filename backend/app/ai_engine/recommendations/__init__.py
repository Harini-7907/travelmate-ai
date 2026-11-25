"""Hybrid Content-Based & Collaborative Filtering Recommendation Engine Module (PRD Section 6.3 & FR-3.2)."""

from app.ai_engine.recommendations.hybrid_model import (
    DEFAULT_ALPHA,
    compute_collaborative_score,
    compute_content_score,
    compute_dietary_affinity,
    compute_hybrid_score,
    generate_hybrid_recommendations,
    generate_recommendation_reason,
)

__all__ = [
    "DEFAULT_ALPHA",
    "compute_collaborative_score",
    "compute_content_score",
    "compute_dietary_affinity",
    "compute_hybrid_score",
    "generate_hybrid_recommendations",
    "generate_recommendation_reason",
]
