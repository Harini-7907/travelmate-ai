from datetime import datetime, time
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.auth import ALLOWED_DIETARY_TAGS

SUPPORTED_DATASET_CURRENCIES = frozenset({"EUR"})
ALLOWED_CONCIERGE_CATEGORIES = frozenset(
    {
        "dinner",
        "lunch",
        "breakfast",
        "tour",
        "activity",
        "lodging",
        "transit",
    }
)


class AIConciergeAskRequest(BaseModel):
    """Grounded AI Concierge Q&A request payload (PRD Section 7.3.3)."""

    model_config = ConfigDict(populate_by_name=True)

    question: str = Field(..., min_length=1, max_length=2000)
    anchor_item_id: Optional[str] = Field(default=None, alias="anchorItemId", max_length=64)
    budget_ceiling_override: Optional[Decimal] = Field(
        default=None, alias="budgetCeilingOverride", gt=Decimal("0.00")
    )
    currency: Optional[str] = Field(default=None, max_length=12)
    radius_km: Optional[float] = Field(default=None, alias="radiusKm", gt=0.0, le=50.0)
    requested_start_time: Optional[time] = Field(default=None, alias="requestedStartTime")
    requested_end_time: Optional[time] = Field(default=None, alias="requestedEndTime")
    category: Optional[str] = Field(default=None, max_length=64)
    dietary_tags: Optional[List[str]] = Field(default=None, alias="dietaryTags")
    max_recommendations: int = Field(
        default=5, alias="maxRecommendations", ge=1, le=10
    )
    # Optional PRD compatibility fields — NEVER trusted for authorization;
    # verified in service layer so callers cannot spoof user or trip identity.
    user_id: Optional[str] = Field(default=None, alias="userId", max_length=64)
    trip_id: Optional[str] = Field(default=None, alias="tripId", max_length=64)

    @field_validator("question")
    @classmethod
    def validate_question_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be blank.")
        return cleaned

    @field_validator("budget_ceiling_override")
    @classmethod
    def quantize_budget(cls, value: Optional[Decimal]) -> Optional[Decimal]:
        if value is None:
            return None
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @field_validator("currency")
    @classmethod
    def validate_supported_currency(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if cleaned not in SUPPORTED_DATASET_CURRENCIES:
            raise ValueError(
                f"Unsupported currency '{cleaned}'. The venue catalog is priced in EUR "
                "and automatic currency conversion is not supported. Please specify your budget in EUR."
            )
        return cleaned

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if cleaned not in ALLOWED_CONCIERGE_CATEGORIES:
            raise ValueError(
                f"Unsupported category '{cleaned}'. Allowed categories: "
                f"{sorted(ALLOWED_CONCIERGE_CATEGORIES)}."
            )
        return cleaned

    @field_validator("dietary_tags")
    @classmethod
    def validate_dietary_tags(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        normalized: List[str] = []
        seen = set()
        for raw_tag in value:
            tag = raw_tag.strip().lower()
            if not tag:
                continue
            if tag not in ALLOWED_DIETARY_TAGS:
                raise ValueError(
                    f"Unsupported dietary tag '{raw_tag}'. Allowed tags: "
                    f"{sorted(ALLOWED_DIETARY_TAGS)}."
                )
            if tag not in seen:
                seen.add(tag)
                normalized.append(tag)
        return normalized

    @model_validator(mode="after")
    def validate_time_window(self) -> "AIConciergeAskRequest":
        if (
            self.requested_start_time is not None
            and self.requested_end_time is not None
            and self.requested_end_time <= self.requested_start_time
        ):
            raise ValueError(
                "requestedEndTime must be strictly after requestedStartTime."
            )
        return self


class AIConciergeScoreBreakdownSchema(BaseModel):
    """Exact 40/30/30 PRD ranking breakdown plus lexical retrieval signal."""

    model_config = ConfigDict(populate_by_name=True)

    proximity: float
    rating: float
    budget_headroom: float = Field(..., alias="budgetHeadroom")
    final: float
    lexical_relevance: float = Field(..., alias="lexicalRelevance")


class AIConciergeRecommendationSchema(BaseModel):
    """Validated eligible candidate venue returned by the deterministic pipeline."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId")
    internal_venue_id: str = Field(..., alias="internalVenueId")
    venue_name: str = Field(..., alias="venueName")
    category: str
    price_per_person: Decimal = Field(..., alias="pricePerPerson")
    currency: str = Field(default="EUR")
    rating: float
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    open_time: Optional[str] = Field(default=None, alias="openTime")
    close_time: Optional[str] = Field(default=None, alias="closeTime")
    distance_km: Optional[float] = Field(default=None, alias="distanceKm")
    scores: AIConciergeScoreBreakdownSchema


class AIConciergeSourceSchema(BaseModel):
    """Grounded venue source attribution metadata."""

    model_config = ConfigDict(populate_by_name=True)

    source_id: str = Field(..., alias="sourceId")
    venue_id: str = Field(..., alias="venueId")
    venue_name: str = Field(..., alias="venueName")
    destination: str
    category: str
    price_per_person: Decimal = Field(..., alias="pricePerPerson")
    currency: str = Field(default="EUR")
    rating: float
    dietary_tags: List[str] = Field(default_factory=list, alias="dietaryTags")
    open_time: Optional[str] = Field(default=None, alias="openTime")
    close_time: Optional[str] = Field(default=None, alias="closeTime")


class AIConciergeParsedPreferencesSchema(BaseModel):
    """Transparent record of explicitly parsed preferences vs. unprovided fields."""

    model_config = ConfigDict(populate_by_name=True)

    explicit_fields: List[str] = Field(default_factory=list, alias="explicitFields")
    extracted_category: Optional[str] = Field(default=None, alias="extractedCategory")
    extracted_budget_ceiling: Optional[Decimal] = Field(
        default=None, alias="extractedBudgetCeiling"
    )
    extracted_currency: Optional[str] = Field(default=None, alias="extractedCurrency")
    currency_explicitly_specified: bool = Field(
        default=False, alias="currencyExplicitlySpecified"
    )
    unsupported_currency_detected: Optional[str] = Field(
        default=None, alias="unsupportedCurrencyDetected"
    )
    unsupported_currency_amount: Optional[Decimal] = Field(
        default=None, alias="unsupportedCurrencyAmount"
    )
    extracted_dietary_tags: List[str] = Field(
        default_factory=list, alias="extractedDietaryTags"
    )
    extracted_start_time: Optional[str] = Field(default=None, alias="extractedStartTime")
    extracted_end_time: Optional[str] = Field(default=None, alias="extractedEndTime")
    time_of_day_hint: Optional[str] = Field(default=None, alias="timeOfDayHint")
    extracted_radius_km: Optional[float] = Field(default=None, alias="extractedRadiusKm")
    anchor_time_hint: Optional[str] = Field(default=None, alias="anchorTimeHint")
    anchor_keyword_hint: Optional[str] = Field(default=None, alias="anchorKeywordHint")
    needs_clarification: bool = Field(default=False, alias="needsClarification")
    clarification_reason: Optional[str] = Field(default=None, alias="clarificationReason")


class AIConciergeConstraintSummarySchema(BaseModel):
    """Summary of the exact hard constraints enforced during candidate filtering."""

    model_config = ConfigDict(populate_by_name=True)

    effective_budget_ceiling: Optional[Decimal] = Field(
        default=None, alias="effectiveBudgetCeiling"
    )
    currency: str = Field(default="EUR")
    required_dietary_tags: List[str] = Field(
        default_factory=list, alias="requiredDietaryTags"
    )
    category: Optional[str] = None
    requested_start_time: Optional[str] = Field(default=None, alias="requestedStartTime")
    requested_end_time: Optional[str] = Field(default=None, alias="requestedEndTime")
    anchor_item_id: Optional[str] = Field(default=None, alias="anchorItemId")
    anchor_title: Optional[str] = Field(default=None, alias="anchorTitle")
    radius_km: Optional[float] = Field(default=None, alias="radiusKm")
    proximity_applied: bool = Field(default=False, alias="proximityApplied")
    transit_buffer_minutes: int = Field(default=30, alias="transitBufferMinutes")
    transit_buffer_applied: bool = Field(default=False, alias="transitBufferApplied")


class AIConciergeRejectionHighlightSchema(BaseModel):
    """Structured explanation of why a candidate venue was excluded by hard constraints."""

    model_config = ConfigDict(populate_by_name=True)

    venue_id: str = Field(..., alias="venueId")
    venue_name: str = Field(..., alias="venueName")
    reason_codes: List[str] = Field(default_factory=list, alias="reasonCodes")
    messages: List[str] = Field(default_factory=list)


class AIConciergeAskResponse(BaseModel):
    """Grounded AI Concierge response contract (PRD Section 7.3.3 + Milestone 5.4)."""

    model_config = ConfigDict(populate_by_name=True)

    answer: str
    suggested_venue_id: Optional[str] = Field(default=None, alias="suggestedVenueId")
    recommended_venue_ids: List[str] = Field(
        default_factory=list, alias="recommendedVenueIds"
    )
    source_events: List[str] = Field(default_factory=list, alias="sourceEvents")
    recommendations: List[AIConciergeRecommendationSchema] = Field(default_factory=list)
    sources: List[AIConciergeSourceSchema] = Field(default_factory=list)
    constraints_applied: AIConciergeConstraintSummarySchema = Field(
        ..., alias="constraintsApplied"
    )
    parsed_preferences: AIConciergeParsedPreferencesSchema = Field(
        ..., alias="parsedPreferences"
    )
    rejected_count: int = Field(default=0, alias="rejectedCount")
    rejection_highlights: List[AIConciergeRejectionHighlightSchema] = Field(
        default_factory=list, alias="rejectionHighlights"
    )
    needs_clarification: bool = Field(default=False, alias="needsClarification")
    clarification_reason: Optional[str] = Field(default=None, alias="clarificationReason")
    provider_used: str = Field(..., alias="providerUsed")
    fallback_used: bool = Field(default=False, alias="fallbackUsed")
    fallback_reason: Optional[str] = Field(default=None, alias="fallbackReason")
    message_id: Optional[str] = Field(default=None, alias="messageId")
    generated_at: datetime = Field(..., alias="generatedAt")
    latency_ms: float = Field(..., alias="latencyMs")
