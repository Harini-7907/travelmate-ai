from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any, Dict, List, Mapping, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import verify_trip_room_access
from app.core.exceptions import AppException, NotFoundException
from app.core.security import UserRole, normalize_role
from app.models.budget import BudgetRecord, BudgetSplit
from app.models.enums import BudgetRecordType, SplitType
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User

CENTS_QUANT = Decimal("0.01")
ZERO_DEC = Decimal("0.00")
HUNDRED_DEC = Decimal("100")


def _to_decimal(value: Decimal | int | str, field_name: str = "amount") -> Decimal:
    """Convert a monetary or weight value to Decimal without binary float imprecision."""
    if isinstance(value, float):
        # Convert via string representation if a caller passed a float
        value = f"{value:.6f}"
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise AppException(
            message=f"Invalid decimal value for '{field_name}': {value}",
            error_code="INVALID_DECIMAL_VALUE",
        ) from exc
    if not dec.is_finite():
        raise AppException(
            message=f"Non-finite decimal value for '{field_name}'.",
            error_code="INVALID_DECIMAL_VALUE",
        )
    return dec


def quantize_currency(amount: Decimal | int | str) -> Decimal:
    """Quantize a monetary amount to two decimal places using ROUND_HALF_UP."""
    dec = _to_decimal(amount, "amount")
    return dec.quantize(CENTS_QUANT, rounding=ROUND_HALF_UP)


# =============================================================================
# Core Deterministic Allocation Algorithms (Even, Weighted, Custom)
# =============================================================================
def allocate_even_split(
    total_amount: Decimal | int | str,
    participant_ids: Sequence[str],
) -> Dict[str, Decimal]:
    """Divide total_amount equally among participant_ids using exact integer-cent math.

    Distributes 1-cent remainders deterministically to the first `remainder`
    participants (in the provided sequence order) so the sum of allocations
    always equals `quantize_currency(total_amount)` 100% of the time.
    """
    if not participant_ids:
        raise AppException(
            message="At least one participant is required for an even budget split.",
            error_code="EMPTY_SPLIT_PARTICIPANTS",
        )

    unique_ids = list(dict.fromkeys(participant_ids))
    total_dec = quantize_currency(total_amount)
    if total_dec < ZERO_DEC:
        raise AppException(
            message="Total split amount cannot be negative.",
            error_code="NEGATIVE_SPLIT_AMOUNT",
        )

    total_cents = int((total_dec * HUNDRED_DEC).to_integral_value(rounding=ROUND_HALF_UP))
    count = len(unique_ids)
    base_cents, remainder_cents = divmod(total_cents, count)

    allocations: Dict[str, Decimal] = {}
    for idx, uid in enumerate(unique_ids):
        cents = base_cents + (1 if idx < remainder_cents else 0)
        allocations[uid] = (Decimal(cents) / HUNDRED_DEC).quantize(CENTS_QUANT)

    # Hard reconciliation assertion
    assert sum(allocations.values(), ZERO_DEC) == total_dec
    return allocations


def allocate_weighted_split(
    total_amount: Decimal | int | str,
    participant_weights: Mapping[str, Decimal | int | str],
) -> Dict[str, Decimal]:
    """Allocate total_amount proportionally to participant_weights using Hamilton's method.

    - Rejects empty participants or any weight <= 0.
    - Uses exact Decimal arithmetic and largest-remainder cent distribution.
    - Guarantees sum(allocations.values()) == quantize_currency(total_amount).
    """
    if not participant_weights:
        raise AppException(
            message="At least one participant weight is required for a weighted split.",
            error_code="EMPTY_SPLIT_PARTICIPANTS",
        )

    total_dec = quantize_currency(total_amount)
    if total_dec < ZERO_DEC:
        raise AppException(
            message="Total split amount cannot be negative.",
            error_code="NEGATIVE_SPLIT_AMOUNT",
        )

    validated_weights: Dict[str, Decimal] = {}
    for uid, raw_weight in participant_weights.items():
        w = _to_decimal(raw_weight, f"weight[{uid}]")
        if w <= ZERO_DEC:
            raise AppException(
                message=f"Weight for participant '{uid}' must be strictly positive (got {w}).",
                error_code="INVALID_SPLIT_WEIGHT",
            )
        validated_weights[uid] = w

    total_weight = sum(validated_weights.values(), ZERO_DEC)
    if total_weight <= ZERO_DEC:
        raise AppException(
            message="Sum of participant weights must be strictly positive.",
            error_code="INVALID_SPLIT_WEIGHT",
        )

    total_cents = int((total_dec * HUNDRED_DEC).to_integral_value(rounding=ROUND_HALF_UP))

    floor_cents_map: Dict[str, int] = {}
    remainders: List[tuple[Decimal, Decimal, str]] = []

    for uid, w in validated_weights.items():
        exact_cents = (Decimal(total_cents) * w) / total_weight
        floored = int(exact_cents.to_integral_value(rounding=ROUND_FLOOR))
        rem = exact_cents - Decimal(floored)
        floor_cents_map[uid] = floored
        remainders.append((rem, w, uid))

    missing_cents = total_cents - sum(floor_cents_map.values())
    # Deterministic tie-breaking: largest fractional remainder -> largest weight -> ascending user_id
    remainders.sort(key=lambda item: (-item[0], -item[1], item[2]))

    for i in range(missing_cents):
        winner_uid = remainders[i][2]
        floor_cents_map[winner_uid] += 1

    allocations: Dict[str, Decimal] = {
        uid: (Decimal(cents) / HUNDRED_DEC).quantize(CENTS_QUANT)
        for uid, cents in floor_cents_map.items()
    }

    assert sum(allocations.values(), ZERO_DEC) == total_dec
    return allocations


def allocate_custom_split(
    total_amount: Decimal | int | str,
    custom_allocations: Mapping[str, Decimal | int | str],
) -> Dict[str, Decimal]:
    """Validate and normalize explicit per-participant custom allocations.

    - Rejects negative allocations.
    - Requires the exact Decimal sum of allocations to equal total_amount.
    """
    if not custom_allocations:
        raise AppException(
            message="Custom allocations cannot be empty.",
            error_code="EMPTY_SPLIT_PARTICIPANTS",
        )

    total_dec = quantize_currency(total_amount)
    if total_dec < ZERO_DEC:
        raise AppException(
            message="Total split amount cannot be negative.",
            error_code="NEGATIVE_SPLIT_AMOUNT",
        )

    normalized: Dict[str, Decimal] = {}
    for uid, raw_val in custom_allocations.items():
        val_dec = quantize_currency(raw_val)
        if val_dec < ZERO_DEC:
            raise AppException(
                message=f"Custom allocation for participant '{uid}' cannot be negative ({val_dec}).",
                error_code="NEGATIVE_CUSTOM_ALLOCATION",
            )
        normalized[uid] = val_dec

    allocated_sum = sum(normalized.values(), ZERO_DEC)
    if allocated_sum != total_dec:
        raise AppException(
            message=(
                f"Sum of custom allocations ({allocated_sum:.2f}) does not equal "
                f"total cost ({total_dec:.2f})."
            ),
            error_code="CUSTOM_SPLIT_SUM_MISMATCH",
            details={
                "expectedTotal": str(total_dec),
                "actualSum": str(allocated_sum),
            },
        )

    return normalized


# =============================================================================
# Trip Budget Summary & Reconciliation Service
# =============================================================================
class ParticipantBudgetSchema(BaseModel):
    """Per-participant budget allocation and headroom breakdown."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str = Field(..., alias="userId")
    display_name: str = Field(..., alias="displayName")
    room_role: UserRole = Field(..., alias="roomRole")
    weight_share: Decimal = Field(..., alias="weightShare")
    allocated_amount: Decimal = Field(..., alias="allocatedAmount")
    personal_budget_ceiling: Decimal = Field(..., alias="personalBudgetCeiling")
    remaining_personal_headroom: Decimal = Field(..., alias="remainingPersonalHeadroom")
    over_budget_amount: Decimal = Field(..., alias="overBudgetAmount")
    is_personal_budget_breached: bool = Field(..., alias="isPersonalBudgetBreached")


class ItemBudgetBreakdownSchema(BaseModel):
    """Per-itinerary-item cost and participant split breakdown."""

    model_config = ConfigDict(populate_by_name=True)

    item_id: str = Field(..., alias="itemId")
    venue_id: str = Field(..., alias="venueId")
    venue_name: str = Field(..., alias="venueName")
    day_index: int = Field(..., alias="dayIndex")
    split_type: SplitType = Field(..., alias="splitType")
    total_item_cost: Decimal = Field(..., alias="totalItemCost")
    allocations: Dict[str, Decimal]


class TripBudgetSummaryResponse(BaseModel):
    """Complete deterministic budget reconciliation report for a Trip Room."""

    model_config = ConfigDict(populate_by_name=True)

    trip_id: str = Field(..., alias="tripId")
    currency: str = Field(default="EUR")
    total_budget: Decimal = Field(..., alias="totalBudget")
    total_scheduled_expenditure: Decimal = Field(
        ..., alias="totalScheduledExpenditure"
    )
    remaining_group_budget: Decimal = Field(..., alias="remainingGroupBudget")
    group_over_budget_amount: Decimal = Field(..., alias="groupOverBudgetAmount")
    is_group_budget_breached: bool = Field(..., alias="isGroupBudgetBreached")
    allocation_method: str = Field(..., alias="allocationMethod")
    participant_count: int = Field(..., alias="participantCount")
    participants: List[ParticipantBudgetSchema]
    item_breakdowns: List[ItemBudgetBreakdownSchema] = Field(
        default_factory=list, alias="itemBreakdowns"
    )


class CustomBudgetSplitInput(BaseModel):
    """Request schema for recording or overriding custom/weighted/even splits on an item."""

    model_config = ConfigDict(populate_by_name=True)

    itinerary_item_id: Optional[str] = Field(default=None, alias="itineraryItemId")
    category: str = Field(default="activity")
    split_type: SplitType = Field(default=SplitType.EVEN, alias="splitType")
    total_amount: Decimal = Field(..., alias="totalAmount", ge=ZERO_DEC)
    custom_allocations: Optional[Dict[str, Decimal]] = Field(
        default=None, alias="customAllocations"
    )
    description: Optional[str] = Field(default=None, max_length=500)


@dataclass
class InternalParticipantContext:
    user_id: str
    display_name: str
    room_role: UserRole
    weight_share: Decimal
    personal_ceiling: Decimal
    allocated_amount: Decimal = field(default_factory=lambda: ZERO_DEC)


def compute_item_total_and_splits(
    item: ItineraryItem,
    participants: Sequence[InternalParticipantContext],
    existing_record: Optional[BudgetRecord] = None,
) -> tuple[Decimal, SplitType, Dict[str, Decimal]]:
    """Compute exact Decimal total cost and per-participant splits for an ItineraryItem."""
    participant_ids = [p.user_id for p in participants]
    weights_map = {p.user_id: p.weight_share for p in participants}
    n_members = len(participant_ids)

    if existing_record is not None and existing_record.splits:
        total_cost = quantize_currency(existing_record.total_amount)
        split_map = {
            s.user_id: quantize_currency(s.allocated_amount)
            for s in existing_record.splits
        }
        if sum(split_map.values(), ZERO_DEC) == total_cost:
            return total_cost, SplitType(existing_record.split_type), split_map

    # Determine total cost for the scheduled item:
    # - If custom_cost_override is set on the item, treat it as the total cost for the slot
    # - Otherwise, venue.price_per_person * number_of_participants
    if item.custom_cost_override is not None:
        total_cost = quantize_currency(item.custom_cost_override)
    elif item.venue is not None and item.venue.price_per_person is not None:
        per_person = quantize_currency(item.venue.price_per_person)
        total_cost = quantize_currency(per_person * Decimal(n_members))
    else:
        total_cost = ZERO_DEC

    split_mode = SplitType(item.split_type) if item.split_type else SplitType.EVEN
    if split_mode == SplitType.WEIGHTED:
        allocations = allocate_weighted_split(total_cost, weights_map)
    else:
        allocations = allocate_even_split(total_cost, participant_ids)

    return total_cost, split_mode, allocations


def record_budget_allocation(
    db: Session,
    trip_id: str,
    current_user: User,
    payload: CustomBudgetSplitInput,
) -> BudgetRecord:
    """Persist an explicit BudgetRecord and its exact Decimal BudgetSplits for a trip or item."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.PLANNER)
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    stmt = (
        select(TripMembership, User)
        .join(User, User.id == TripMembership.user_id)
        .where(TripMembership.trip_id == trip_id)
        .order_by(TripMembership.joined_at.asc(), User.id.asc())
    )
    rows = db.execute(stmt).all()
    if not rows:
        raise AppException(
            message="Trip has no participants to allocate budget across.",
            error_code="EMPTY_SPLIT_PARTICIPANTS",
        )

    member_ids = [u.id for _, u in rows]
    weights_map = {u.id: Decimal(str(m.weight_share)) for m, u in rows}

    total_dec = quantize_currency(payload.total_amount)
    if payload.split_type == SplitType.CUSTOM:
        if not payload.custom_allocations:
            raise AppException(
                message="customAllocations map is required when splitType is 'custom'.",
                error_code="MISSING_CUSTOM_ALLOCATIONS",
            )
        unknown = set(payload.custom_allocations.keys()) - set(member_ids)
        if unknown:
            raise AppException(
                message=f"Custom split includes non-member user IDs: {sorted(unknown)}",
                error_code="NON_MEMBER_IN_SPLIT",
            )
        allocations = allocate_custom_split(total_dec, payload.custom_allocations)
    elif payload.split_type == SplitType.WEIGHTED:
        allocations = allocate_weighted_split(total_dec, weights_map)
    else:
        allocations = allocate_even_split(total_dec, member_ids)

    item: Optional[ItineraryItem] = None
    if payload.itinerary_item_id:
        item = db.scalar(
            select(ItineraryItem).where(
                ItineraryItem.id == payload.itinerary_item_id,
                ItineraryItem.trip_id == trip_id,
            )
        )
        if item is None:
            raise NotFoundException(
                message=f"Itinerary item '{payload.itinerary_item_id}' was not found.",
                error_code="ITEM_NOT_FOUND",
            )
        # Remove previous budget records for this item before replacing
        old_records = db.scalars(
            select(BudgetRecord).where(
                BudgetRecord.itinerary_item_id == item.id,
                BudgetRecord.trip_id == trip_id,
            )
        ).all()
        for old_rec in old_records:
            db.delete(old_rec)
        item.split_type = payload.split_type.value
        item.custom_cost_override = total_dec
        db.add(item)
        db.flush()

    record = BudgetRecord(
        trip_id=trip_id,
        itinerary_item_id=item.id if item else None,
        recorded_by_user_id=current_user.id,
        category=payload.category.strip().lower(),
        record_type=BudgetRecordType.EXPENSE.value,
        split_type=payload.split_type.value,
        total_amount=total_dec,
        currency="EUR",
        description=payload.description,
    )
    db.add(record)
    db.flush()

    for uid, amount in allocations.items():
        w_used = weights_map.get(uid, Decimal("1.0000"))
        split_row = BudgetSplit(
            budget_record_id=record.id,
            itinerary_item_id=item.id if item else None,
            user_id=uid,
            allocated_amount=amount,
            weight_used=w_used,
        )
        db.add(split_row)

    db.commit()
    db.refresh(record)
    return record


def calculate_trip_budget_summary(
    db: Session,
    trip_id: str,
    current_user: Optional[User] = None,
) -> TripBudgetSummaryResponse:
    """Compute 100%-accurate Decimal budget reconciliation for a Trip Room."""
    if current_user is not None:
        verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)

    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundException(
            message=f"Trip '{trip_id}' was not found.",
            error_code="TRIP_NOT_FOUND",
        )

    stmt = (
        select(TripMembership, User)
        .join(User, User.id == TripMembership.user_id)
        .where(TripMembership.trip_id == trip_id)
        .order_by(TripMembership.joined_at.asc(), User.id.asc())
    )
    member_rows = db.execute(stmt).all()

    participants: List[InternalParticipantContext] = []
    participants_by_id: Dict[str, InternalParticipantContext] = {}

    for membership, user in member_rows:
        ceiling = (
            quantize_currency(membership.personal_budget_ceiling)
            if membership.personal_budget_ceiling is not None
            else quantize_currency(user.budget_ceiling)
        )
        ctx = InternalParticipantContext(
            user_id=user.id,
            display_name=user.display_name,
            room_role=normalize_role(membership.room_role),
            weight_share=Decimal(str(membership.weight_share)),
            personal_ceiling=ceiling,
            allocated_amount=ZERO_DEC,
        )
        participants.append(ctx)
        participants_by_id[user.id] = ctx

    items = db.scalars(
        select(ItineraryItem)
        .where(ItineraryItem.trip_id == trip_id)
        .order_by(
            ItineraryItem.day_index.asc(),
            ItineraryItem.start_time.asc(),
            ItineraryItem.id.asc(),
        )
    ).all()

    records_by_item: Dict[str, BudgetRecord] = {}
    standalone_records: List[BudgetRecord] = []
    all_records = db.scalars(
        select(BudgetRecord)
        .where(BudgetRecord.trip_id == trip_id)
        .order_by(BudgetRecord.created_at.asc())
    ).all()
    for rec in all_records:
        if rec.itinerary_item_id:
            records_by_item[rec.itinerary_item_id] = rec
        else:
            standalone_records.append(rec)

    total_scheduled = ZERO_DEC
    item_breakdowns: List[ItemBudgetBreakdownSchema] = []
    observed_methods: set[str] = set()

    if participants:
        for item in items:
            item_total, split_mode, split_map = compute_item_total_and_splits(
                item=item,
                participants=participants,
                existing_record=records_by_item.get(item.id),
            )
            observed_methods.add(split_mode.value)
            total_scheduled += item_total

            for uid, share in split_map.items():
                if uid in participants_by_id:
                    participants_by_id[uid].allocated_amount += share

            venue_name = item.venue.name if item.venue else "Activity"
            venue_id = (
                (item.venue.external_id or item.venue.id)
                if item.venue
                else item.venue_id
            )
            item_breakdowns.append(
                ItemBudgetBreakdownSchema(
                    itemId=item.id,
                    venueId=venue_id,
                    venueName=venue_name,
                    dayIndex=item.day_index,
                    splitType=split_mode,
                    totalItemCost=item_total,
                    allocations=split_map,
                )
            )

        for st_rec in standalone_records:
            rec_total = quantize_currency(st_rec.total_amount)
            observed_methods.add(st_rec.split_type)
            total_scheduled += rec_total
            for sp in st_rec.splits:
                if sp.user_id in participants_by_id:
                    participants_by_id[sp.user_id].allocated_amount += quantize_currency(
                        sp.allocated_amount
                    )

    total_budget_dec = quantize_currency(trip.total_budget)

    # Hard reconciliation guarantee: sum of participant allocations == total_scheduled
    participant_sum = sum((p.allocated_amount for p in participants), ZERO_DEC)
    assert participant_sum == total_scheduled

    # Avoid negative remaining balances being misrepresented as available funds
    if total_scheduled <= total_budget_dec:
        remaining_group = total_budget_dec - total_scheduled
        group_over = ZERO_DEC
        group_breached = False
    else:
        remaining_group = ZERO_DEC
        group_over = total_scheduled - total_budget_dec
        group_breached = True

    participant_schemas: List[ParticipantBudgetSchema] = []
    for p in participants:
        if p.allocated_amount <= p.personal_ceiling:
            rem_personal = p.personal_ceiling - p.allocated_amount
            over_personal = ZERO_DEC
            personal_breached = False
        else:
            rem_personal = ZERO_DEC
            over_personal = p.allocated_amount - p.personal_ceiling
            personal_breached = True

        participant_schemas.append(
            ParticipantBudgetSchema(
                userId=p.user_id,
                displayName=p.display_name,
                roomRole=p.room_role,
                weightShare=p.weight_share,
                allocatedAmount=p.allocated_amount,
                personalBudgetCeiling=p.personal_ceiling,
                remainingPersonalHeadroom=rem_personal,
                overBudgetAmount=over_personal,
                isPersonalBudgetBreached=personal_breached,
            )
        )

    if not observed_methods:
        method_label = SplitType.EVEN.value
    elif len(observed_methods) == 1:
        method_label = next(iter(observed_methods))
    else:
        method_label = "mixed"

    currency = (
        trip.destination_rel.currency
        if trip.destination_rel and trip.destination_rel.currency
        else "EUR"
    )

    return TripBudgetSummaryResponse(
        tripId=trip.id,
        currency=currency,
        totalBudget=total_budget_dec,
        totalScheduledExpenditure=total_scheduled,
        remainingGroupBudget=remaining_group,
        groupOverBudgetAmount=group_over,
        isGroupBudgetBreached=group_breached,
        allocationMethod=method_label,
        participantCount=len(participants),
        participants=participant_schemas,
        itemBreakdowns=item_breakdowns,
    )
