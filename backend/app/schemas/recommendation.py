from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class CoordinatesSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    lat: float
    lng: float


class OperatingHoursSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    open: str
    close: str


class RecommendationItemSchema(BaseModel):
    """Ranked eligible venue candidate with explicit hybrid scoring breakdown and rationale."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId")
    name: str
    category: str
    price_per_person: Decimal = Field(..., alias="pricePerPerson")
    rating: float
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    content_score: float = Field(..., alias="contentScore")
    collaborative_score: float = Field(..., alias="collaborativeScore")
    hybrid_score: float = Field(..., alias="hybridScore")
    recommendation_reason: str = Field(..., alias="recommendationReason")
    hours: Optional[OperatingHoursSchema] = None
    coordinates: Optional[CoordinatesSchema] = None


class RejectionHighlightSchema(BaseModel):
    """Structured highlight of a venue rejected by deterministic hard constraints."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId")
    venue_name: str = Field(..., alias="venueName")
    reason_codes: List[str] = Field(default_factory=list, alias="reasonCodes")


class RecommendationRailResponse(BaseModel):
    """Complete 'Recommended for Your Group' rail response (PRD Section 6.3 & FR-3.2)."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    destination: str
    total_eligible_count: int = Field(..., alias="totalEligibleCount")
    rejected_count: int = Field(..., alias="rejectedCount")
    alpha: float = Field(default=0.60)
    user_has_interactions: bool = Field(default=False, alias="userHasInteractions")
    items: List[RecommendationItemSchema] = Field(default_factory=list, alias="items")
    recommendations: List[RecommendationItemSchema] = Field(default_factory=list, alias="recommendations")
    rejection_highlights: List[RejectionHighlightSchema] = Field(
        default_factory=list, alias="rejectionHighlights"
    )
