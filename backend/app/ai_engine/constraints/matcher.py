from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal
import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.destination import Venue
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User


def haversine_distance_km(
    lat1: float, lng1: float, lat2: float, lng2: float
) -> float:
    """Compute great-circle distance in kilometers between two (lat, lng) coordinates."""
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return earth_radius_km * c


def _time_to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


@dataclass(frozen=True)
class RejectionReasonDetail:
    """Structured explanation for why a candidate venue failed a hard constraint."""

    code: str
    constraint: str
    message: str
    actual: Any = None
    required: Any = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "constraint": self.constraint,
            "message": self.message,
            "actual": self.actual,
            "required": self.required,
        }


@dataclass
class RejectedVenueRecord:
    """Record of an excluded candidate venue and all hard constraints it violated."""

    venue_id: str
    venue_name: str
    reasons: List[RejectionReasonDetail] = field(default_factory=list)

    @property
    def reason_codes(self) -> List[str]:
        return [r.code for r in self.reasons]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "venueId": self.venue_id,
            "venueName": self.venue_name,
            "reasonCodes": self.reason_codes,
            "reasons": [r.to_dict() for r in self.reasons],
        }


@dataclass
class HardConstraintContext:
    """Active hard constraints for evaluating candidate venues (PRD Section 6.2)."""

    # A. Budget constraint
    budget_ceiling_override: Optional[Decimal] = None
    participant_budget_ceilings: List[Decimal] = field(default_factory=list)
    group_per_person_ceiling: Optional[Decimal] = None

    # B. Dietary compatibility (union of all participating members' dietary tags)
    required_dietary_tags: Set[str] = field(default_factory=set)

    # C. Operating hours & transit buffer
    requested_start_time: Optional[time] = None
    requested_end_time: Optional[time] = None
    apply_transit_buffer: bool = False
    transit_buffer_minutes: int = settings.DEFAULT_TRANSIT_BUFFER_MINUTES

    # D. Geographic proximity
    anchor_lat: Optional[float] = None
    anchor_lng: Optional[float] = None
    radius_km: float = settings.DEFAULT_PROXIMITY_RADIUS_KM
    require_proximity: bool = False

    # Optional category filter (e.g., 'dinner', 'lunch', 'tour')
    category: Optional[str] = None

    @property
    def effective_budget_ceiling(self) -> Optional[Decimal]:
        """Compute the binding per-person budget ceiling across query, participants, and group."""
        ceilings: List[Decimal] = []
        if self.budget_ceiling_override is not None:
            ceilings.append(Decimal(str(self.budget_ceiling_override)))
        for pc in self.participant_budget_ceilings:
            if pc is not None:
                ceilings.append(Decimal(str(pc)))
        if self.group_per_person_ceiling is not None:
            ceilings.append(Decimal(str(self.group_per_person_ceiling)))
        if not ceilings:
            return None
        return min(ceilings)

    @property
    def normalized_required_tags(self) -> Set[str]:
        return {
            tag.strip().lower()
            for tag in self.required_dietary_tags
            if tag and tag.strip()
        }

    @property
    def proximity_active(self) -> bool:
        return self.require_proximity or (
            self.anchor_lat is not None and self.anchor_lng is not None
        )


@dataclass
class ConstraintFilterResult:
    """Output of deterministic hard-constraint filtering."""

    eligible_venues: List[Venue]
    rejected_venues: List[RejectedVenueRecord]
    effective_budget_ceiling: Optional[Decimal]
    required_dietary_tags: List[str]
    distances_km: Dict[str, Optional[float]]


def build_trip_constraint_context(
    db: Session,
    trip: Optional[Trip] = None,
    participants: Optional[Sequence[User]] = None,
    anchor_item: Optional[ItineraryItem] = None,
    budget_ceiling_override: Optional[Decimal | float] = None,
    additional_dietary_tags: Optional[Sequence[str]] = None,
    requested_start_time: Optional[time] = None,
    requested_end_time: Optional[time] = None,
    apply_transit_buffer: Optional[bool] = None,
    transit_buffer_minutes: int = settings.DEFAULT_TRANSIT_BUFFER_MINUTES,
    anchor_lat: Optional[float] = None,
    anchor_lng: Optional[float] = None,
    radius_km: float = settings.DEFAULT_PROXIMITY_RADIUS_KM,
    require_proximity: bool = False,
    category: Optional[str] = None,
) -> HardConstraintContext:
    """Assemble a HardConstraintContext aggregating all active Trip Room participants' constraints."""
    dietary_tags: Set[str] = set()
    participant_ceilings: List[Decimal] = []
    group_per_person: Optional[Decimal] = None

    if additional_dietary_tags:
        for t in additional_dietary_tags:
            if t and t.strip():
                dietary_tags.add(t.strip().lower())

    if participants:
        for user in participants:
            for tag in user.dietary_tags or []:
                if tag and tag.strip():
                    dietary_tags.add(tag.strip().lower())
            if user.budget_ceiling is not None:
                participant_ceilings.append(Decimal(str(user.budget_ceiling)))

    if trip is not None:
        stmt = (
            select(TripMembership, User)
            .join(User, User.id == TripMembership.user_id)
            .where(TripMembership.trip_id == trip.id)
        )
        rows = db.execute(stmt).all()
        for membership, member_user in rows:
            for tag in member_user.dietary_tags or []:
                if tag and tag.strip():
                    dietary_tags.add(tag.strip().lower())
            if membership.personal_budget_ceiling is not None:
                participant_ceilings.append(
                    Decimal(str(membership.personal_budget_ceiling))
                )
            elif member_user.budget_ceiling is not None:
                participant_ceilings.append(Decimal(str(member_user.budget_ceiling)))

        member_count = max(1, len(rows))
        if trip.total_budget is not None and budget_ceiling_override is None and not participant_ceilings:
            group_per_person = (
                Decimal(str(trip.total_budget)) / Decimal(member_count)
            ).quantize(Decimal("0.01"))

    resolved_lat = anchor_lat
    resolved_lng = anchor_lng
    if anchor_item is not None and anchor_item.venue is not None:
        if resolved_lat is None:
            resolved_lat = anchor_item.venue.lat
        if resolved_lng is None:
            resolved_lng = anchor_item.venue.lng

    resolved_buffer_flag = (
        apply_transit_buffer
        if apply_transit_buffer is not None
        else (anchor_item is not None)
    )

    override_dec = (
        Decimal(str(budget_ceiling_override))
        if budget_ceiling_override is not None
        else None
    )

    return HardConstraintContext(
        budget_ceiling_override=override_dec,
        participant_budget_ceilings=participant_ceilings,
        group_per_person_ceiling=group_per_person,
        required_dietary_tags=dietary_tags,
        requested_start_time=requested_start_time,
        requested_end_time=requested_end_time,
        apply_transit_buffer=resolved_buffer_flag,
        transit_buffer_minutes=transit_buffer_minutes,
        anchor_lat=resolved_lat,
        anchor_lng=resolved_lng,
        radius_km=radius_km,
        require_proximity=require_proximity or (resolved_lat is not None and resolved_lng is not None),
        category=category.strip().lower() if category else None,
    )


def _check_operating_hours(
    venue: Venue,
    req_start: Optional[time],
    req_end: Optional[time],
    apply_buffer: bool,
    buffer_minutes: int,
) -> Optional[RejectionReasonDetail]:
    """Verify the requested slot (+ optional transit buffer) fits within venue operating hours."""
    if req_start is None and req_end is None:
        return None

    if venue.hours_open is None or venue.hours_close is None:
        return RejectionReasonDetail(
            code="MISSING_OPERATING_HOURS",
            constraint="operating_hours",
            message="Venue is missing operating hours metadata.",
            actual=None,
            required=f"{req_start} - {req_end}",
        )

    slot_start = req_start or req_end
    slot_end = req_end or req_start
    assert slot_start is not None and slot_end is not None

    open_min = _time_to_minutes(venue.hours_open)
    close_min = _time_to_minutes(venue.hours_close)
    is_overnight_venue = close_min <= open_min
    if is_overnight_venue:
        close_min += 1440

    req_start_min = _time_to_minutes(slot_start)
    req_end_min = _time_to_minutes(slot_end)
    if req_end_min <= req_start_min and slot_start != slot_end:
        req_end_min += 1440

    # If the venue operates overnight (e.g. 18:00 - 02:00) and the request is after midnight (e.g. 00:30 - 01:30)
    if is_overnight_venue and req_start_min < open_min and (req_start_min + 1440) <= close_min:
        req_start_min += 1440
        req_end_min += 1440

    buf = max(0, buffer_minutes) if apply_buffer else 0
    effective_start_min = req_start_min - buf
    effective_end_min = req_end_min + buf

    if effective_start_min < open_min or effective_end_min > close_min:
        return RejectionReasonDetail(
            code="OUTSIDE_OPERATING_HOURS",
            constraint="operating_hours",
            message=(
                f"Requested slot ({slot_start.strftime('%H:%M')}-{slot_end.strftime('%H:%M')}"
                f"{f' +/- {buf}m buffer' if buf else ''}) falls outside venue operating hours "
                f"({venue.hours_open.strftime('%H:%M')}-{venue.hours_close.strftime('%H:%M')})."
            ),
            actual=f"{venue.hours_open.strftime('%H:%M')}-{venue.hours_close.strftime('%H:%M')}",
            required={
                "start": slot_start.strftime("%H:%M"),
                "end": slot_end.strftime("%H:%M"),
                "transitBufferMinutes": buf,
            },
        )
    return None


def filter_candidates(
    venues: Sequence[Venue],
    context: HardConstraintContext,
) -> ConstraintFilterResult:
    """Deterministically filter candidate venues against all active hard constraints (PRD 6.2).

    Enforces:
    1. Category match (if specified)
    2. Budget ceiling (price_per_person <= effective_budget_ceiling)
    3. Dietary compatibility (venue tags must be a superset of all required group dietary tags)
    4. Operating hours (venue open/close window must contain requested slot + transit buffer)
    5. Geographic proximity (Haversine distance <= radius_km from anchor coordinates)
    """
    eligible: List[Venue] = []
    rejected: List[RejectedVenueRecord] = []
    distances_km: Dict[str, Optional[float]] = {}

    ceiling = context.effective_budget_ceiling
    required_tags = context.normalized_required_tags

    for venue in venues:
        vid = venue.external_id or venue.id
        reasons: List[RejectionReasonDetail] = []

        # Optional Category Constraint
        if context.category and (venue.category or "").strip().lower() != context.category:
            reasons.append(
                RejectionReasonDetail(
                    code="CATEGORY_MISMATCH",
                    constraint="category",
                    message=(
                        f"Venue category '{venue.category}' does not match "
                        f"requested category '{context.category}'."
                    ),
                    actual=venue.category,
                    required=context.category,
                )
            )

        # A. Budget Ceiling Hard Constraint
        if ceiling is not None:
            if venue.price_per_person is None:
                reasons.append(
                    RejectionReasonDetail(
                        code="MISSING_VENUE_PRICE",
                        constraint="budget",
                        message="Venue is missing price_per_person metadata.",
                        actual=None,
                        required=float(ceiling),
                    )
                )
            else:
                venue_price = Decimal(str(venue.price_per_person))
                if venue_price > ceiling:
                    reasons.append(
                        RejectionReasonDetail(
                            code="BUDGET_CEILING_EXCEEDED",
                            constraint="budget",
                            message=(
                                f"Venue price ({float(venue_price):.2f}) exceeds "
                                f"effective budget ceiling ({float(ceiling):.2f})."
                            ),
                            actual=float(venue_price),
                            required=float(ceiling),
                        )
                    )

        # B. Dietary Compatibility Hard Constraint (Superset across all participating travelers)
        if required_tags:
            venue_tags = {
                t.strip().lower()
                for t in (venue.dietary_tags or [])
                if t and t.strip()
            }
            if not required_tags.issubset(venue_tags):
                missing_tags = sorted(required_tags - venue_tags)
                reasons.append(
                    RejectionReasonDetail(
                        code="MISSING_DIETARY_TAGS",
                        constraint="dietary",
                        message=(
                            f"Venue is missing required dietary tags: {missing_tags}."
                        ),
                        actual=sorted(venue_tags),
                        required=sorted(required_tags),
                    )
                )

        # C. Operating Hours (+ Configurable Transit Buffer) Hard Constraint
        hours_rejection = _check_operating_hours(
            venue=venue,
            req_start=context.requested_start_time,
            req_end=context.requested_end_time,
            apply_buffer=context.apply_transit_buffer,
            buffer_minutes=context.transit_buffer_minutes,
        )
        if hours_rejection is not None:
            reasons.append(hours_rejection)

        # D. Geographic Proximity Hard Constraint
        dist_val: Optional[float] = None
        if context.proximity_active:
            if context.anchor_lat is None or context.anchor_lng is None:
                reasons.append(
                    RejectionReasonDetail(
                        code="MISSING_ANCHOR_COORDINATES",
                        constraint="proximity",
                        message="Proximity constraint is active but anchor coordinates are missing.",
                        actual=None,
                        required=context.radius_km,
                    )
                )
            elif venue.lat is None or venue.lng is None:
                reasons.append(
                    RejectionReasonDetail(
                        code="MISSING_VENUE_COORDINATES",
                        constraint="proximity",
                        message="Venue is missing geographic coordinates required for proximity filtering.",
                        actual=None,
                        required=context.radius_km,
                    )
                )
            else:
                dist_val = haversine_distance_km(
                    context.anchor_lat, context.anchor_lng, venue.lat, venue.lng
                )
                if dist_val > context.radius_km:
                    reasons.append(
                        RejectionReasonDetail(
                            code="OUTSIDE_PROXIMITY_RADIUS",
                            constraint="proximity",
                            message=(
                                f"Venue is {dist_val:.2f} km from anchor, exceeding "
                                f"the {context.radius_km:.2f} km radius limit."
                            ),
                            actual=round(dist_val, 4),
                            required=float(context.radius_km),
                        )
                    )
        elif (
            context.anchor_lat is not None
            and context.anchor_lng is not None
            and venue.lat is not None
            and venue.lng is not None
        ):
            dist_val = haversine_distance_km(
                context.anchor_lat, context.anchor_lng, venue.lat, venue.lng
            )

        distances_km[vid] = dist_val

        if reasons:
            rejected.append(
                RejectedVenueRecord(
                    venue_id=vid,
                    venue_name=venue.name,
                    reasons=reasons,
                )
            )
        else:
            eligible.append(venue)

    return ConstraintFilterResult(
        eligible_venues=eligible,
        rejected_venues=rejected,
        effective_budget_ceiling=ceiling,
        required_dietary_tags=sorted(required_tags),
        distances_km=distances_km,
    )
