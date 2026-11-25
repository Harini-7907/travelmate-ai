from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException, NotFoundException, PermissionDeniedException
from app.core.security import UserRole
from app.models.collaboration import Interaction
from app.models.destination import Venue
from app.models.enums import InvitationStatus, TripStatus
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.dashboard import (
    CategoryAffinitySchema,
    DashboardSummarySchema,
    DashboardTripSchema,
    InteractionCreateRequest,
    InteractionResponse,
    TravelPreferenceProfileSchema,
    UserDashboardResponse,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def record_interaction(
    db: Session,
    current_user: User,
    req: InteractionCreateRequest,
) -> InteractionResponse:
    """Record a user-venue affinity interaction with strict anti-spoofing and authorization."""
    # 1. Anti-spoofing: never trust a client-supplied userId that mismatches the JWT
    if req.user_id is not None and req.user_id.strip() != current_user.id:
        raise PermissionDeniedException(
            message="Client-provided userId does not match the authenticated user.",
            error_code="USER_IDENTITY_MISMATCH",
        )

    # 2. Trip-scoped authorization & co-traveler validation
    trip_id: Optional[str] = None
    trip: Optional[Trip] = None

    # Audit rule: If coTraveledWith is supplied, strictly require a valid tripId
    if req.co_traveled_with:
        if not req.trip_id or not req.trip_id.strip():
            raise AppException(
                message="A valid tripId is strictly required when coTraveledWith is supplied.",
                error_code="TRIP_REQUIRED_FOR_CO_TRAVELERS",
                status_code=400,
            )

    if req.trip_id is not None and req.trip_id.strip():
        trip_id = req.trip_id.strip()
        trip = db.get(Trip, trip_id)
        if trip is None:
            raise NotFoundException(
                message=f"Trip room '{trip_id}' was not found.",
                error_code="TRIP_NOT_FOUND",
            )

        # Verify current user is a participant of this trip
        is_leader = trip.leader_user_id == current_user.id
        membership = db.scalar(
            select(TripMembership).where(
                TripMembership.trip_id == trip.id,
                TripMembership.user_id == current_user.id,
            )
        )
        if not is_leader and membership is None:
            raise PermissionDeniedException(
                message="User is not an authorized participant of the specified trip.",
                error_code="NOT_A_TRIP_MEMBER",
            )

        # Validate co_traveled_with participants strictly against this trip's active members
        if req.co_traveled_with:
            trip_participant_ids: Set[str] = set(
                db.scalars(
                    select(TripMembership.user_id).where(TripMembership.trip_id == trip.id)
                ).all()
            )
            trip_participant_ids.add(trip.leader_user_id)

            for c_uid in req.co_traveled_with:
                if c_uid == current_user.id:
                    # Self-reference handled deterministically (will be stripped from persisted co_traveled_with)
                    continue
                if c_uid not in trip_participant_ids:
                    raise AppException(
                        message=f"Co-traveler '{c_uid}' is not an active participant of trip '{trip.id}'.",
                        error_code="INVALID_CO_TRAVELER",
                        status_code=400,
                    )

    # 3. Resolve Venue, Destination, and Category
    venue_fk_id: Optional[str] = None
    venue_ext_id: Optional[str] = None
    destination: str
    category: str

    if req.venue_id is not None and req.venue_id.strip():
        raw_vid = req.venue_id.strip()
        venue = db.scalar(
            select(Venue).where((Venue.id == raw_vid) | (Venue.external_id == raw_vid))
        )
        if venue is None:
            raise NotFoundException(
                message=f"Venue '{raw_vid}' was not found in the destination catalog.",
                error_code="VENUE_NOT_FOUND",
            )
        venue_fk_id = venue.id
        venue_ext_id = venue.external_id
        destination = venue.destination

        # Category Integrity: derive category strictly from verified venue record
        category = venue.category.strip().lower()

        # If client supplies a category too, validate that it matches the venue's actual category
        if req.category is not None and req.category.strip():
            client_cat = req.category.strip().lower()
            if client_cat != category:
                raise AppException(
                    message=(
                        f"Supplied category '{req.category.strip()}' does not match "
                        f"venue category '{venue.category}'."
                    ),
                    error_code="CATEGORY_VENUE_MISMATCH",
                    status_code=400,
                )

        # If client supplies destination, validate that it matches the venue's destination
        if req.destination is not None and req.destination.strip():
            client_dest = req.destination.strip().lower()
            venue_dest = venue.destination.strip().lower()
            if client_dest != venue_dest and client_dest not in venue_dest and venue_dest not in client_dest:
                raise AppException(
                    message=(
                        f"Supplied destination '{req.destination.strip()}' does not match "
                        f"venue destination '{venue.destination}'."
                    ),
                    error_code="VENUE_DESTINATION_MISMATCH",
                    status_code=400,
                )

        # Venue-Trip Destination Consistency:
        # When both venueId and tripId are provided, verify the venue belongs to the trip's destination
        if trip is not None:
            venue_dest_norm = venue.destination.strip().lower()
            trip_dest_norm = trip.destination.strip().lower()
            dest_match = (
                venue_dest_norm == trip_dest_norm
                or (trip.destination_id and venue.destination_id and trip.destination_id == venue.destination_id)
                or (venue_dest_norm in trip_dest_norm or trip_dest_norm in venue_dest_norm)
            )
            if not dest_match:
                raise AppException(
                    message=(
                        f"Venue '{raw_vid}' destination ('{venue.destination}') does not match "
                        f"trip destination ('{trip.destination}')."
                    ),
                    error_code="VENUE_DESTINATION_MISMATCH",
                    status_code=400,
                )
    else:
        # Venue ID omitted: preserve valid category-only interactions
        if not req.destination or not req.category:
            raise AppException(
                message="Both destination and category are required when venueId is omitted.",
                error_code="MISSING_INTERACTION_METADATA",
                status_code=400,
            )
        destination = req.destination.strip()
        category = req.category.strip().lower()

        # If tripId is provided, verify destination matches the trip
        if trip is not None:
            trip_dest_norm = trip.destination.strip().lower()
            dest_norm = destination.lower()
            if dest_norm != trip_dest_norm and dest_norm not in trip_dest_norm and trip_dest_norm not in dest_norm:
                raise AppException(
                    message=(
                        f"Interaction destination '{destination}' does not match "
                        f"trip destination '{trip.destination}'."
                    ),
                    error_code="VENUE_DESTINATION_MISMATCH",
                    status_code=400,
                )

    # Filter out current_user from co_traveled_with deterministically (cannot co-travel with oneself)
    cleaned_co_travelers = [uid for uid in req.co_traveled_with if uid != current_user.id]

    interaction = Interaction(
        user_id=current_user.id,
        trip_id=trip_id,
        venue_id=venue_fk_id,
        destination=destination,
        category=category,
        liked=req.liked,
        co_traveled_with=cleaned_co_travelers,
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)

    return InteractionResponse(
        id=interaction.id,
        userId=interaction.user_id,
        tripId=interaction.trip_id,
        venueId=venue_ext_id if venue_ext_id else (req.venue_id.strip() if req.venue_id else None),
        destination=interaction.destination,
        category=interaction.category,
        liked=interaction.liked,
        coTraveledWith=interaction.co_traveled_with,
        createdAt=interaction.created_at,
    )


def get_travel_preference_profile(
    db: Session,
    current_user: User,
) -> TravelPreferenceProfileSchema:
    """Aggregate personal travel preferences deterministically from profile and interaction history."""
    interactions = list(
        db.scalars(
            select(Interaction)
            .where(Interaction.user_id == current_user.id)
            .order_by(Interaction.created_at.desc())
        ).all()
    )

    counts: Dict[str, Dict[str, int]] = {}
    total_pos = 0
    total_neg = 0

    for ix in interactions:
        cat = ix.category.strip().lower()
        if cat not in counts:
            counts[cat] = {"pos": 0, "neg": 0}
        if ix.liked:
            counts[cat]["pos"] += 1
            total_pos += 1
        else:
            counts[cat]["neg"] += 1
            total_neg += 1

    affinities: List[CategoryAffinitySchema] = []
    favored_candidates: List[Tuple[int, int, str]] = []
    disliked_candidates: List[Tuple[int, int, str]] = []

    for cat in sorted(counts.keys()):
        p_count = counts[cat]["pos"]
        n_count = counts[cat]["neg"]
        net = p_count - n_count

        affinities.append(
            CategoryAffinitySchema(
                category=cat,
                positiveCount=p_count,
                negativeCount=n_count,
                netScore=net,
            )
        )
        if net > 0:
            favored_candidates.append((-net, -p_count, cat))
        elif n_count > 0 and net <= 0:
            disliked_candidates.append((net, -n_count, cat))

    # Deterministic tie-breaking:
    # Favored: highest net positive, highest raw positive, alphabetical category
    favored_candidates.sort()
    favored_categories = [c[2] for c in favored_candidates]

    # Disliked: lowest net score, highest raw negative, alphabetical category
    disliked_candidates.sort()
    disliked_categories = [c[2] for c in disliked_candidates]

    # Sort affinities by netScore desc, positiveCount desc, category asc
    affinities.sort(key=lambda a: (-a.net_score, -a.positive_count, a.category))

    return TravelPreferenceProfileSchema(
        userId=current_user.id,
        displayName=current_user.display_name,
        email=current_user.email,
        role=current_user.role,
        budgetCeiling=Decimal(str(current_user.budget_ceiling)),
        currency="EUR",
        dietaryTags=list(current_user.dietary_tags or []),
        favoredCategories=favored_categories,
        dislikedCategories=disliked_categories,
        categoryAffinities=affinities,
        totalInteractions=len(interactions),
        positiveInteractions=total_pos,
        negativeInteractions=total_neg,
    )


def get_user_dashboard(
    db: Session,
    current_user: User,
) -> UserDashboardResponse:
    """Assemble the complete personal dashboard with strict trip classification and cross-user isolation."""
    today = datetime.now(timezone.utc).date()

    # 1. Travel preference profile
    profile = get_travel_preference_profile(db, current_user)

    # 2. Load all trips the user belongs to (leader or member)
    member_trip_ids = set(
        db.scalars(
            select(TripMembership.trip_id).where(TripMembership.user_id == current_user.id)
        ).all()
    )
    led_trip_ids = set(
        db.scalars(
            select(Trip.id).where(Trip.leader_user_id == current_user.id)
        ).all()
    )
    all_user_trip_ids = member_trip_ids | led_trip_ids

    trips: List[Trip] = []
    if all_user_trip_ids:
        trips = list(
            db.scalars(
                select(Trip)
                .options(
                    joinedload(Trip.memberships),
                    joinedload(Trip.invitations),
                )
                .where(Trip.id.in_(all_user_trip_ids))
                .order_by(Trip.created_at.desc())
            )
            .unique()
            .all()
        )

    active_trips: List[DashboardTripSchema] = []
    past_trips: List[DashboardTripSchema] = []
    finalized_trips: List[DashboardTripSchema] = []
    quick_rejoin_trips: List[DashboardTripSchema] = []
    now_utc = datetime.now(timezone.utc)

    for trip in trips:
        is_leader = trip.leader_user_id == current_user.id
        my_role = UserRole.LEADER.value if is_leader else UserRole.VIEWER.value
        for m in trip.memberships:
            if m.user_id == current_user.id:
                my_role = m.room_role
                break

        participant_count = len(trip.memberships) if trip.memberships else 1

        # Trip classification (PRD Section 6.3 & Security Audit):
        # - Finalized: status == 'finalized' (always takes priority, regardless of dates)
        # - Past: end_date < today AND status != 'finalized' (never assumed finalized)
        # - Active: status in ('drafting', 'live', 'leader_disconnected') AND (end_date is None OR end_date >= today)
        is_finalized = trip.status == TripStatus.FINALIZED.value
        is_past = False
        is_active = False

        if not is_finalized:
            if trip.end_date is not None:
                if trip.end_date < today:
                    is_past = True
                elif trip.status in (
                    TripStatus.LIVE.value,
                    TripStatus.DRAFTING.value,
                    TripStatus.LEADER_DISCONNECTED.value,
                ):
                    is_active = True
            else:
                # Handle edge case where end_date is missing
                if trip.status in (
                    TripStatus.LIVE.value,
                    TripStatus.DRAFTING.value,
                    TripStatus.LEADER_DISCONNECTED.value,
                ):
                    is_active = True

        can_rejoin = is_active and not is_finalized
        rejoin_ws_url = f"/api/v1/ws/trips/{trip.id}" if can_rejoin else None

        # Do not expose revoked, expired, or locked invitation codes as usable invitations
        invite_code: Optional[str] = None
        if can_rejoin and not trip.is_locked:
            # Check the invitation corresponding to trip.invite_code
            matching_inv = next(
                (inv for inv in (trip.invitations or []) if inv.token == trip.invite_code),
                None,
            )
            if matching_inv is not None:
                is_revoked = matching_inv.status == InvitationStatus.REVOKED.value
                is_expired = (
                    matching_inv.status == InvitationStatus.EXPIRED.value
                    or (
                        matching_inv.expires_at is not None
                        and _ensure_utc(matching_inv.expires_at) <= now_utc
                    )
                )
                if not is_revoked and not is_expired and matching_inv.status == InvitationStatus.PENDING.value:
                    invite_code = trip.invite_code
            else:
                invite_code = trip.invite_code

        trip_schema = DashboardTripSchema(
            tripId=trip.id,
            name=trip.name,
            destination=trip.destination,
            startDate=trip.start_date,
            endDate=trip.end_date,
            status=trip.status,
            myRoomRole=my_role,
            isLeader=is_leader,
            participantCount=participant_count,
            totalBudget=Decimal(str(trip.total_budget)),
            currency="EUR",
            canRejoin=can_rejoin,
            rejoinWsUrl=rejoin_ws_url,
            inviteCode=invite_code,
            createdAt=trip.created_at,
        )

        if is_finalized:
            finalized_trips.append(trip_schema)
        elif is_active:
            active_trips.append(trip_schema)
            quick_rejoin_trips.append(trip_schema)
        elif is_past:
            past_trips.append(trip_schema)

    summary = DashboardSummarySchema(
        totalTrips=len(trips),
        activeTripCount=len(active_trips),
        pastTripCount=len(past_trips),
        finalizedTripCount=len(finalized_trips),
    )

    return UserDashboardResponse(
        user=profile,
        activeTrips=active_trips,
        pastTrips=past_trips,
        finalizedTrips=finalized_trips,
        quickRejoinTrips=quick_rejoin_trips,
        summary=summary,
    )
