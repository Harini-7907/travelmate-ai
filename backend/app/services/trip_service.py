from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import verify_trip_room_access
from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, has_minimum_role, normalize_role
from app.models.destination import Destination
from app.models.enums import InvitationStatus, TripStatus
from app.models.trip import Invitation, Trip, TripMembership, generate_invite_code
from app.models.user import User
from app.schemas.trip import (
    InvitationCreateRequest,
    InvitationListResponse,
    InvitationResponse,
    JoinTripResponse,
    MemberListResponse,
    MemberRemoveResponse,
    MemberUpdateRequest,
    TripCreateRequest,
    TripDeleteResponse,
    TripListResponse,
    TripMemberResponse,
    TripResponse,
    TripUpdateRequest,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_unique_invite_code(db: Session) -> str:
    """Generate a unique PRD-style invitation code verified against Trips and Invitations."""
    for _ in range(30):
        candidate = generate_invite_code()
        trip_exists = db.scalar(select(Trip.id).where(Trip.invite_code == candidate))
        inv_exists = db.scalar(select(Invitation.id).where(Invitation.token == candidate))
        if trip_exists is None and inv_exists is None:
            return candidate
    raise ConflictException(
        message="Unable to generate a unique invitation code; please retry.",
        error_code="INVITE_CODE_GENERATION_FAILED",
    )


def _count_trip_members(db: Session, trip_id: str) -> int:
    count = db.scalar(
        select(func.count()).select_from(TripMembership).where(TripMembership.trip_id == trip_id)
    )
    return int(count or 0)


def _build_trip_response(
    db: Session,
    trip: Trip,
    my_room_role: Optional[UserRole] = None,
) -> TripResponse:
    participant_count = _count_trip_members(db, trip.id)
    return TripResponse(
        id=trip.id,
        tripId=trip.id,
        name=trip.name,
        destination=trip.destination,
        startDate=trip.start_date,
        endDate=trip.end_date,
        totalBudget=float(trip.total_budget),
        maxParticipants=trip.max_participants,
        participantCount=participant_count,
        inviteCode=trip.invite_code,
        status=TripStatus(trip.status),
        isLocked=trip.is_locked,
        leaderUserId=trip.leader_user_id,
        myRoomRole=my_room_role,
        finalizedAt=trip.finalized_at,
        createdAt=trip.created_at,
        updatedAt=trip.updated_at,
    )


def _build_member_response(
    membership: TripMembership,
    user: User,
    leader_user_id: str,
) -> TripMemberResponse:
    return TripMemberResponse(
        tripId=membership.trip_id,
        userId=user.id,
        email=user.email,
        displayName=user.display_name,
        roomRole=normalize_role(membership.room_role),
        personalBudgetCeiling=(
            float(membership.personal_budget_ceiling)
            if membership.personal_budget_ceiling is not None
            else None
        ),
        weightShare=float(membership.weight_share),
        isMuted=membership.is_muted,
        isLeader=(user.id == leader_user_id),
        joinedAt=membership.joined_at,
    )


def _build_invitation_response(
    invitation: Invitation,
    include_sensitive: bool,
) -> InvitationResponse:
    if include_sensitive:
        code_value: Optional[str] = invitation.token
        email_value: Optional[str] = invitation.invitee_email
    else:
        code_value = f"{invitation.token[:3]}****" if invitation.token else None
        email_value = None

    return InvitationResponse(
        id=invitation.id,
        tripId=invitation.trip_id,
        code=code_value,
        assignedRole=normalize_role(invitation.assigned_role),
        status=InvitationStatus(invitation.status),
        inviteeEmail=email_value,
        invitedByUserId=invitation.invited_by_user_id,
        expiresAt=invitation.expires_at,
        createdAt=invitation.created_at,
    )


def create_trip(db: Session, current_user: User, payload: TripCreateRequest) -> TripResponse:
    """Create a Trip Room, assign creator as Leader, and issue initial invitation code."""
    invite_code = generate_unique_invite_code(db)

    matched_dest = db.scalar(
        select(Destination).where(
            or_(
                func.lower(Destination.name) == payload.destination.lower(),
                func.lower(Destination.slug) == payload.destination.lower(),
            )
        )
    )

    trip = Trip(
        name=payload.name or f"{payload.destination} Trip",
        invite_code=invite_code,
        leader_user_id=current_user.id,
        destination_id=matched_dest.id if matched_dest else None,
        destination=payload.destination,
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_budget=payload.total_budget,
        status=TripStatus.DRAFTING.value,
        max_participants=payload.max_participants,
        is_locked=False,
    )
    db.add(trip)
    db.flush()

    leader_membership = TripMembership(
        trip_id=trip.id,
        user_id=current_user.id,
        room_role=UserRole.LEADER.value,
        personal_budget_ceiling=current_user.budget_ceiling,
    )
    initial_invitation = Invitation(
        trip_id=trip.id,
        invited_by_user_id=current_user.id,
        token=invite_code,
        assigned_role=UserRole.PLANNER.value,
        status=InvitationStatus.PENDING.value,
        expires_at=_utc_now() + timedelta(days=7),
    )
    db.add_all([leader_membership, initial_invitation])
    db.commit()
    db.refresh(trip)

    return _build_trip_response(db, trip, my_room_role=UserRole.LEADER)


def list_user_trips(db: Session, current_user: User) -> TripListResponse:
    """Return all trips the current user belongs to as leader or participant."""
    stmt = (
        select(Trip, TripMembership.room_role)
        .join(TripMembership, TripMembership.trip_id == Trip.id)
        .where(TripMembership.user_id == current_user.id)
        .order_by(Trip.created_at.desc())
    )
    rows = db.execute(stmt).all()
    items = [
        _build_trip_response(db, trip, my_room_role=normalize_role(room_role))
        for trip, room_role in rows
    ]
    return TripListResponse(trips=items, total=len(items))


def get_trip_details(db: Session, trip_id: str, current_user: User) -> TripResponse:
    """Retrieve Trip Room details after verifying membership or Admin role."""
    effective_role = verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None
    return _build_trip_response(db, trip, my_room_role=effective_role)


def update_trip_details(
    db: Session,
    trip_id: str,
    current_user: User,
    payload: TripUpdateRequest,
) -> TripResponse:
    """Update permitted Trip Room fields (Trip Leader or System Admin only)."""
    effective_role = verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    next_start = payload.start_date if payload.start_date is not None else trip.start_date
    next_end = payload.end_date if payload.end_date is not None else trip.end_date
    if next_end < next_start:
        raise AppException(
            message="endDate must be on or after startDate.",
            error_code="INVALID_DATE_RANGE",
        )

    if payload.max_participants is not None:
        current_count = _count_trip_members(db, trip.id)
        if payload.max_participants < current_count:
            raise ConflictException(
                message=(
                    f"Cannot set maxParticipants to {payload.max_participants} "
                    f"because the trip already has {current_count} participants."
                ),
                error_code="CAPACITY_BELOW_CURRENT_MEMBERS",
            )
        trip.max_participants = payload.max_participants

    if payload.name is not None:
        trip.name = payload.name
    if payload.destination is not None:
        trip.destination = payload.destination
    if payload.start_date is not None:
        trip.start_date = payload.start_date
    if payload.end_date is not None:
        trip.end_date = payload.end_date
    if payload.total_budget is not None:
        trip.total_budget = payload.total_budget
    if payload.status is not None:
        trip.status = payload.status.value
        if payload.status == TripStatus.FINALIZED and trip.finalized_at is None:
            trip.finalized_at = datetime.now(timezone.utc)
    if payload.is_locked is not None:
        trip.is_locked = payload.is_locked
        if payload.is_locked and trip.status == TripStatus.FINALIZED.value and trip.finalized_at is None:
            trip.finalized_at = datetime.now(timezone.utc)

    db.add(trip)
    db.commit()
    db.refresh(trip)
    return _build_trip_response(db, trip, my_room_role=effective_role)


def delete_or_close_trip(
    db: Session,
    trip_id: str,
    current_user: User,
    mode: str = "delete",
) -> TripDeleteResponse:
    """Allow the Trip Leader (or Admin) to close/finalize or delete a Trip Room."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    if mode.lower() == "close":
        trip.status = TripStatus.FINALIZED.value
        trip.is_locked = True
        if trip.finalized_at is None:
            trip.finalized_at = datetime.now(timezone.utc)
        pending_invites = db.scalars(
            select(Invitation).where(
                Invitation.trip_id == trip_id,
                Invitation.status == InvitationStatus.PENDING.value,
            )
        ).all()
        for inv in pending_invites:
            inv.status = InvitationStatus.REVOKED.value
        db.commit()
        return TripDeleteResponse(
            tripId=trip_id,
            status="closed",
            message="Trip room has been finalized and locked.",
        )

    db.delete(trip)
    db.commit()
    return TripDeleteResponse(
        tripId=trip_id,
        status="deleted",
        message="Trip room and associated records have been deleted.",
    )


def create_or_regenerate_invitation(
    db: Session,
    trip_id: str,
    current_user: User,
    payload: InvitationCreateRequest,
) -> InvitationResponse:
    """Create a new invitation or regenerate the room's invitation code (Leader/Admin only)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    if trip.is_locked or trip.status == TripStatus.FINALIZED.value:
        raise ConflictException(
            message="Cannot create invitations for a locked or finalized trip.",
            error_code="TRIP_CLOSED_OR_LOCKED",
        )

    role_str = payload.assigned_role.strip().lower()
    if role_str not in (UserRole.VIEWER.value, UserRole.PLANNER.value):
        raise PermissionDeniedException(
            message=(
                f"Cannot issue an invitation with role '{payload.assigned_role}'. "
                "Invitations may only assign 'viewer' or 'planner' roles."
            ),
            error_code="ROLE_ESCALATION_FORBIDDEN",
        )

    if payload.regenerate:
        active_invites = db.scalars(
            select(Invitation).where(
                Invitation.trip_id == trip_id,
                Invitation.status == InvitationStatus.PENDING.value,
            )
        ).all()
        for existing_inv in active_invites:
            existing_inv.status = InvitationStatus.REVOKED.value

    new_code = generate_unique_invite_code(db)
    expires_at = (
        _ensure_utc(payload.expires_at)
        if payload.expires_at is not None
        else _utc_now() + timedelta(hours=payload.expires_in_hours or 168)
    )

    invitation = Invitation(
        trip_id=trip.id,
        invited_by_user_id=current_user.id,
        invitee_email=payload.invitee_email,
        token=new_code,
        assigned_role=role_str,
        status=InvitationStatus.PENDING.value,
        expires_at=expires_at,
    )
    if payload.regenerate or payload.invitee_email is None:
        trip.invite_code = new_code

    db.add_all([trip, invitation])
    db.commit()
    db.refresh(invitation)

    return _build_invitation_response(invitation, include_sensitive=True)


def list_trip_invitations(
    db: Session,
    trip_id: str,
    current_user: User,
) -> InvitationListResponse:
    """List invitations for a Trip Room; mask sensitive fields for non-leaders."""
    effective_role = verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    include_sensitive = has_minimum_role(effective_role, UserRole.LEADER)
    now = _utc_now()

    invitations = db.scalars(
        select(Invitation)
        .where(Invitation.trip_id == trip_id)
        .order_by(Invitation.created_at.desc())
    ).all()

    dirty = False
    for inv in invitations:
        if (
            inv.status == InvitationStatus.PENDING.value
            and inv.expires_at is not None
            and _ensure_utc(inv.expires_at) <= now
        ):
            inv.status = InvitationStatus.EXPIRED.value
            dirty = True
    if dirty:
        db.commit()

    return InvitationListResponse(
        tripId=trip.id,
        activeInviteCode=trip.invite_code if include_sensitive else None,
        invitations=[
            _build_invitation_response(inv, include_sensitive=include_sensitive)
            for inv in invitations
        ],
    )


def revoke_trip_invitation(
    db: Session,
    trip_id: str,
    invitation_id: str,
    current_user: User,
) -> InvitationResponse:
    """Revoke an invitation and rotate the room's primary invite code if it matched."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.trip_id == trip_id,
        )
    )
    if invitation is None:
        raise NotFoundException(
            message=f"Invitation '{invitation_id}' was not found for this trip.",
            error_code="INVITATION_NOT_FOUND",
        )

    invitation.status = InvitationStatus.REVOKED.value
    if trip.invite_code == invitation.token:
        trip.invite_code = generate_unique_invite_code(db)
        db.add(trip)

    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return _build_invitation_response(invitation, include_sensitive=True)


def join_trip_by_invitation_code(
    db: Session,
    current_user: User,
    raw_code: str,
) -> JoinTripResponse:
    """Validate an invitation code and add the current user as a Trip Room participant."""
    normalized_code = raw_code.strip()

    invitation = db.scalar(
        select(Invitation).where(
            func.upper(Invitation.token) == normalized_code.upper()
        )
    )

    if invitation is None:
        # Check if code matches a Trip's primary invite_code directly
        trip_by_code = db.scalar(
            select(Trip).where(func.upper(Trip.invite_code) == normalized_code.upper())
        )
        if trip_by_code is None:
            raise NotFoundException(
                message="Invalid invitation code.",
                error_code="INVALID_INVITATION_CODE",
            )
        trip = trip_by_code
        assigned_role = UserRole.PLANNER
    else:
        trip = db.get(Trip, invitation.trip_id)
        if trip is None:
            raise NotFoundException(
                message="Trip associated with this invitation no longer exists.",
                error_code="TRIP_NOT_FOUND",
            )

        now = _utc_now()
        if invitation.status == InvitationStatus.REVOKED.value:
            raise AppException(
                message="This invitation code has been revoked.",
                error_code="INVITATION_REVOKED",
            )

        if invitation.expires_at is not None and _ensure_utc(invitation.expires_at) <= now:
            if invitation.status == InvitationStatus.PENDING.value:
                invitation.status = InvitationStatus.EXPIRED.value
                db.commit()
            raise AppException(
                message="This invitation code has expired.",
                error_code="INVITATION_EXPIRED",
            )

        if invitation.status == InvitationStatus.EXPIRED.value:
            raise AppException(
                message="This invitation code has expired.",
                error_code="INVITATION_EXPIRED",
            )

        if invitation.status not in (
            InvitationStatus.PENDING.value,
            InvitationStatus.ACCEPTED.value,
        ):
            raise AppException(
                message=f"Invitation is no longer active (status: '{invitation.status}').",
                error_code="INVITATION_INACTIVE",
            )

        if (
            invitation.invitee_email is not None
            and invitation.invitee_email.strip().lower() != current_user.email.strip().lower()
        ):
            raise PermissionDeniedException(
                message="This invitation was issued for a different email address.",
                error_code="INVITATION_EMAIL_MISMATCH",
            )

        assigned_role = normalize_role(invitation.assigned_role)

    if trip.is_locked or trip.status == TripStatus.FINALIZED.value:
        raise ConflictException(
            message="Cannot join a locked or finalized Trip Room.",
            error_code="TRIP_CLOSED_OR_LOCKED",
        )

    existing_membership = db.scalar(
        select(TripMembership).where(
            TripMembership.trip_id == trip.id,
            TripMembership.user_id == current_user.id,
        )
    )
    if existing_membership is not None or trip.leader_user_id == current_user.id:
        raise ConflictException(
            message="You are already a participant in this Trip Room.",
            error_code="DUPLICATE_TRIP_MEMBERSHIP",
        )

    current_count = _count_trip_members(db, trip.id)
    if current_count >= trip.max_participants:
        raise ConflictException(
            message=(
                f"Trip Room has reached its maximum capacity of "
                f"{trip.max_participants} participants."
            ),
            error_code="PARTICIPANT_LIMIT_REACHED",
        )

    membership = TripMembership(
        trip_id=trip.id,
        user_id=current_user.id,
        room_role=assigned_role.value,
        personal_budget_ceiling=current_user.budget_ceiling,
    )
    db.add(membership)

    if invitation is not None and invitation.invitee_email is not None:
        invitation.status = InvitationStatus.ACCEPTED.value
        db.add(invitation)

    db.commit()
    db.refresh(membership)
    db.refresh(trip)

    return JoinTripResponse(
        tripId=trip.id,
        membership=_build_member_response(membership, current_user, trip.leader_user_id),
        trip=_build_trip_response(db, trip, my_room_role=assigned_role),
    )


def list_trip_members(
    db: Session,
    trip_id: str,
    current_user: User,
) -> MemberListResponse:
    """List all participants in a Trip Room (requires room membership or Admin)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    stmt = (
        select(TripMembership, User)
        .join(User, User.id == TripMembership.user_id)
        .where(TripMembership.trip_id == trip_id)
        .order_by(TripMembership.joined_at.asc())
    )
    rows = db.execute(stmt).all()
    members = [
        _build_member_response(membership, user, trip.leader_user_id)
        for membership, user in rows
    ]
    return MemberListResponse(
        tripId=trip.id,
        leaderUserId=trip.leader_user_id,
        participantCount=len(members),
        maxParticipants=trip.max_participants,
        members=members,
    )


def update_trip_member(
    db: Session,
    trip_id: str,
    target_user_id: str,
    current_user: User,
    payload: MemberUpdateRequest,
) -> TripMemberResponse:
    """Update a participant's role or room settings (Leader/Admin only, with leader protection)."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    row = db.execute(
        select(TripMembership, User)
        .join(User, User.id == TripMembership.user_id)
        .where(
            TripMembership.trip_id == trip_id,
            TripMembership.user_id == target_user_id,
        )
    ).first()
    if row is None:
        raise NotFoundException(
            message=f"User '{target_user_id}' is not a member of this Trip Room.",
            error_code="MEMBER_NOT_FOUND",
        )
    membership, target_user = row

    if payload.room_role is not None:
        desired_role_str = payload.room_role.strip().lower()
        if desired_role_str == UserRole.ADMIN.value:
            raise PermissionDeniedException(
                message="Cannot escalate a room participant to system 'admin' role.",
                error_code="ROLE_ESCALATION_FORBIDDEN",
            )
        if desired_role_str not in (
            UserRole.VIEWER.value,
            UserRole.PLANNER.value,
            UserRole.LEADER.value,
        ):
            raise AppException(
                message=f"Invalid roomRole '{payload.room_role}'.",
                error_code="INVALID_ROOM_ROLE",
            )

        desired_role = UserRole(desired_role_str)

        if target_user_id == trip.leader_user_id and desired_role != UserRole.LEADER:
            raise ConflictException(
                message=(
                    "Cannot demote the active Trip Leader directly. "
                    "Transfer leadership to another participant first."
                ),
                error_code="LEADER_PROTECTION",
            )

        if desired_role == UserRole.LEADER and target_user_id != trip.leader_user_id:
            if not payload.transfer_leadership:
                raise PermissionDeniedException(
                    message=(
                        "Assigning the 'leader' role requires explicit leadership transfer "
                        "(transferLeadership=true)."
                    ),
                    error_code="LEADERSHIP_TRANSFER_REQUIRED",
                )
            # Perform atomic leadership transfer
            previous_leader_membership = db.scalar(
                select(TripMembership).where(
                    TripMembership.trip_id == trip_id,
                    TripMembership.user_id == trip.leader_user_id,
                )
            )
            if previous_leader_membership is not None:
                previous_leader_membership.room_role = UserRole.PLANNER.value
                db.add(previous_leader_membership)

            trip.leader_user_id = target_user_id
            membership.room_role = UserRole.LEADER.value
            db.add(trip)
        else:
            membership.room_role = desired_role.value

    if payload.personal_budget_ceiling is not None:
        membership.personal_budget_ceiling = payload.personal_budget_ceiling
    if payload.weight_share is not None:
        membership.weight_share = payload.weight_share
    if payload.is_muted is not None:
        membership.is_muted = payload.is_muted

    db.add(membership)
    db.commit()
    db.refresh(membership)
    db.refresh(trip)

    return _build_member_response(membership, target_user, trip.leader_user_id)


def remove_trip_member(
    db: Session,
    trip_id: str,
    target_user_id: str,
    current_user: User,
) -> MemberRemoveResponse:
    """Remove a participant (Leader/Admin) or allow a non-leader participant to leave safely."""
    verify_trip_room_access(db, trip_id, current_user, UserRole.VIEWER)
    trip = db.get(Trip, trip_id)
    assert trip is not None

    is_self_leave = current_user.id == target_user_id
    if not is_self_leave:
        verify_trip_room_access(db, trip_id, current_user, UserRole.LEADER)

    membership = db.scalar(
        select(TripMembership).where(
            TripMembership.trip_id == trip_id,
            TripMembership.user_id == target_user_id,
        )
    )
    if membership is None:
        raise NotFoundException(
            message=f"User '{target_user_id}' is not a participant in this Trip Room.",
            error_code="MEMBER_NOT_FOUND",
        )

    if target_user_id == trip.leader_user_id:
        raise ConflictException(
            message=(
                "The Trip Leader cannot leave or be removed from the Trip Room "
                "without transferring leadership first."
            ),
            error_code="LEADER_CANNOT_BE_REMOVED",
        )

    db.delete(membership)
    db.commit()

    return MemberRemoveResponse(
        tripId=trip_id,
        removedUserId=target_user_id,
        action="left" if is_self_leave else "removed",
        details={
            "remainingParticipantCount": _count_trip_members(db, trip_id),
        },
    )
