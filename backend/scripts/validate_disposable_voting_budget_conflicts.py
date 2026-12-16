"""
TRAVELMATE AI — Milestone 8.3.6 Isolated Voting, Budget Splitting & Conflict Detection Validation

Validates voting lifecycle, budget splitting models (even, weighted, custom),
exact Decimal reconciliation, and schedule/budget conflict detection against
the isolated disposable database (backend/.test_runtime/milestone_8_3.sqlite3).

Guarantees 100% isolation from the protected development database (backend/travelmate_dev.db).
"""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import sys
import uuid
from typing import Dict, Any, List

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, event, text, select, func, or_
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - Register all models
from app.ai_engine.conflict_detection import (
    evaluate_and_sync_trip_conflicts,
    get_trip_conflicts_report,
)
from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, hash_password
from app.models.budget import BudgetRecord, BudgetSplit
from app.models.destination import Destination, Venue
from app.models.enums import LifecycleStage, SplitType, TripStatus
from app.models.itinerary import ItemVote, ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.collaboration import (
    ItineraryItemCreateRequest,
    VoteCastRequest,
    VoteOpenRequest,
    VoteResolveRequest,
)
from app.services.budget_service import (
    CustomBudgetSplitInput,
    allocate_custom_split,
    allocate_even_split,
    allocate_weighted_split,
    calculate_trip_budget_summary,
    quantize_currency,
    record_budget_allocation,
)
from app.services.collaboration_service import (
    cast_item_vote,
    create_board_item,
    get_item_vote_state,
    open_item_vote,
    resolve_item_vote,
)
from app.websocket.manager import ws_manager


def run_milestone_8_3_6_validation() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.6 VOTING, BUDGET & CONFLICTS")
    print("=================================================================\n")

    # 1. Resolve and verify absolute paths
    protected_db_path = (backend_dir / "travelmate_dev.db").resolve()
    test_runtime_dir = (backend_dir / ".test_runtime").resolve()
    disposable_db_path = (test_runtime_dir / "milestone_8_3.sqlite3").resolve()

    print(f"Protected Development Database: {protected_db_path}")
    print(f"Disposable Test Database:        {disposable_db_path}\n")

    # 2. Hard safety guards
    print("--- 1. Safety Guard Verification ---")
    protected_str = str(protected_db_path).lower()
    disposable_str = str(disposable_db_path).lower()

    if protected_str == disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path equals protected development database path!")

    if "travelmate_dev.db" in disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path contains 'travelmate_dev.db'!")

    if not disposable_str.startswith(str(test_runtime_dir).lower()):
        raise RuntimeError("FATAL SAFETY ERROR: Target path is outside .test_runtime directory!")

    if not disposable_db_path.exists():
        raise RuntimeError(f"FATAL: Disposable database does not exist at {disposable_db_path}!")

    print("✔ Hard safety guards passed: target is strictly inside .test_runtime.\n")

    # 3. Record protected database state BEFORE operations
    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns
    print(f"Protected DB size before:  {size_before:,} bytes")
    print(f"Protected DB mtime before: {mtime_before} ns\n")

    # 4. Connect to disposable database with PRAGMA foreign_keys=ON
    print("--- 2. Preflight Schema & Venue Inspection ---")
    disposable_url = f"sqlite:///{disposable_db_path.as_posix()}"
    engine = create_engine(
        disposable_url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    with Session(bind=engine) as session:
        dest = session.scalar(select(Destination).where(Destination.name == "Lisbon, Portugal"))
        assert dest is not None, "Lisbon destination not found in disposable database!"
        destination_id = dest.id
        venue_count = session.scalar(select(func.count(Venue.id)))
        assert venue_count == 20, f"Expected 20 venues, found {venue_count}"
        tag_count = session.scalar(select(func.count()).select_from(app.models.destination.VenueDietaryTag))
        assert tag_count == 90, f"Expected 90 tags, found {tag_count}"
        user_count = session.scalar(select(func.count(User.id)))
        trip_count = session.scalar(select(func.count(Trip.id)))
        item_count = session.scalar(select(func.count(ItineraryItem.id)))
        vote_count = session.scalar(select(func.count(ItemVote.itinerary_item_id)))
        budget_rec_count = session.scalar(select(func.count(BudgetRecord.id)))
        budget_split_count = session.scalar(select(func.count(BudgetSplit.id)))

        assert user_count == 0, f"Expected 0 users, found {user_count}"
        assert trip_count == 0, f"Expected 0 trips, found {trip_count}"
        assert item_count == 0, f"Expected 0 items, found {item_count}"
        assert vote_count == 0, f"Expected 0 votes, found {vote_count}"
        assert budget_rec_count == 0, f"Expected 0 budget records, found {budget_rec_count}"
        assert budget_split_count == 0, f"Expected 0 budget splits, found {budget_split_count}"
        print(f"✔ Preflight verified: 1 destination, 20 venues, 90 dietary tags, 0 users, 0 trips, 0 items, 0 votes, 0 budget records.\n")

    # 5. Provision test identities and trip in disposable DB
    print("--- 3. Provisioning Test Identities & Trip in Disposable DB ---")
    test_user_ids: List[str] = []
    test_trip_id: str = ""

    with Session(bind=engine) as session:
        leader = User(
            id=str(uuid.uuid4()),
            email="vote_leader_836@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Leader Sofia",
            role=UserRole.LEADER.value,
            budget_ceiling=Decimal("500.00"),
        )
        planner_a = User(
            id=str(uuid.uuid4()),
            email="vote_planner_a_836@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Planner Marco",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("400.00"),
        )
        planner_b = User(
            id=str(uuid.uuid4()),
            email="vote_planner_b_836@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Planner Ana",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("300.00"),
        )
        viewer = User(
            id=str(uuid.uuid4()),
            email="vote_viewer_836@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Viewer Elena",
            role=UserRole.VIEWER.value,
            budget_ceiling=Decimal("100.00"),
        )
        outsider = User(
            id=str(uuid.uuid4()),
            email="vote_outsider_836@milestone.test",
            password_hash=hash_password("ValidPass123!"),
            display_name="Outsider Dan",
            role=UserRole.PLANNER.value,
            budget_ceiling=Decimal("500.00"),
        )
        session.add_all([leader, planner_a, planner_b, viewer, outsider])
        session.commit()
        test_user_ids = [leader.id, planner_a.id, planner_b.id, viewer.id, outsider.id]

        trip = Trip(
            id=str(uuid.uuid4()),
            name="Milestone 8.3.6 Lisbon Voting & Budget Trip",
            destination="Lisbon, Portugal",
            destination_id=destination_id,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 5),
            total_budget=Decimal("500.00"),
            leader_user_id=leader.id,
            status=TripStatus.DRAFTING.value,
        )
        session.add(trip)
        session.commit()
        test_trip_id = trip.id

        # Add memberships with distinct weights for weighted split testing
        # Leader: weight=1.0, Planner A: weight=2.0, Planner B: weight=1.0, Viewer: weight=1.0
        session.add_all([
            TripMembership(
                trip_id=trip.id,
                user_id=leader.id,
                room_role=UserRole.LEADER.value,
                weight_share=Decimal("1.0000"),
                personal_budget_ceiling=Decimal("500.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=planner_a.id,
                room_role=UserRole.PLANNER.value,
                weight_share=Decimal("2.0000"),
                personal_budget_ceiling=Decimal("400.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=planner_b.id,
                room_role=UserRole.PLANNER.value,
                weight_share=Decimal("1.0000"),
                personal_budget_ceiling=Decimal("300.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=viewer.id,
                room_role=UserRole.VIEWER.value,
                weight_share=Decimal("1.0000"),
                personal_budget_ceiling=Decimal("100.00"),
            ),
        ])
        session.commit()
        print(f"✔ Provisioned 5 test users & 1 trip '{trip.name}' (€{trip.total_budget} budget).\n")

    # 6. Voting Validation
    print("--- 4. Contested-Slot Voting Validation ---")
    ws_manager.reset_state()

    with Session(bind=engine) as session:
        leader = session.get(User, test_user_ids[0])
        planner_a = session.get(User, test_user_ids[1])
        planner_b = session.get(User, test_user_ids[2])
        viewer = session.get(User, test_user_ids[3])
        outsider = session.get(User, test_user_ids[4])
        trip = session.get(Trip, test_trip_id)

        # 4.1 Create an itinerary item in 'drafting' stage
        item_resp, _ = create_board_item(
            session,
            trip.id,
            planner_a,
            ItineraryItemCreateRequest(
                venueId="v_3391",  # Taberna da Rua
                dayIndex=0,
                startTime=time(19, 0),
                endTime=time(21, 0),
                customCostOverride=Decimal("30.00"),
            ),
        )
        item_id = item_resp.id
        print(f"✔ Created initial drafting item '{item_resp.venue_name}' (id={item_id}).")

        # 4.2 Open Vote: Leader opens timed vote between v_3391, v_3392, v_3393
        vote_state = open_item_vote(
            session,
            trip.id,
            item_id,
            leader,
            VoteOpenRequest(
                candidate_venue_ids=["v_3392", "v_3393"],
                duration_seconds=300,
            ),
        )
        assert vote_state.lifecycle_stage == LifecycleStage.VOTING
        assert len(vote_state.candidate_venue_ids) == 3
        assert vote_state.total_votes == 0
        print(f"✔ Leader opened vote on item: stage='voting', candidate count={len(vote_state.candidate_venue_ids)}.")

        # 4.3 Cast Valid Vote: Planner A votes for v_3392
        v_3392_obj = session.scalar(select(Venue).where(Venue.external_id == "v_3392"))
        assert v_3392_obj is not None
        v1 = cast_item_vote(
            session,
            trip.id,
            item_id,
            planner_a,
            VoteCastRequest(choice_venue_id="v_3392"),
        )
        assert v1.total_votes == 1
        assert v1.tally.get(v_3392_obj.id) == 1
        assert planner_a.id in v1.voter_user_ids
        print(f"✔ Planner A cast vote for 'v_3392': totalVotes=1, tally for v_3392={v1.tally.get(v_3392_obj.id)}.")

        # 4.4 Cast Valid Vote: Planner B votes for v_3392
        v2 = cast_item_vote(
            session,
            trip.id,
            item_id,
            planner_b,
            VoteCastRequest(choice_venue_id="v_3392"),
        )
        assert v2.total_votes == 2
        assert v2.tally.get(v_3392_obj.id) == 2
        assert planner_b.id in v2.voter_user_ids
        print(f"✔ Planner B cast vote for 'v_3392': totalVotes=2, tally for v_3392={v2.tally.get(v_3392_obj.id)}.")

        # Verify DB persistence of votes
        db_votes = session.scalars(select(ItemVote).where(ItemVote.itinerary_item_id == item_id)).all()
        assert len(db_votes) == 2
        print(f"✔ VOTING DB CHECK: Persisted 2 ItemVote rows in database.")

        # 4.5 Vote Change / Duplicate Vote Behavior
        # Attempting to vote again should raise DUPLICATE_VOTE (changing votes is not supported)
        dup_vote_rejected = False
        try:
            cast_item_vote(
                session,
                trip.id,
                item_id,
                planner_a,
                VoteCastRequest(choice_venue_id="v_3391"),
            )
        except ConflictException as ce:
            dup_vote_rejected = True
            assert ce.error_code == "DUPLICATE_VOTE"
            print(f"✔ Duplicate vote / vote change rejected: {ce.error_code} - '{ce.message}'")
        assert dup_vote_rejected, "Security failure: Duplicate vote was allowed!"

        # 4.6 Viewer Voting Permission Check
        viewer_vote_rejected = False
        try:
            cast_item_vote(
                session,
                trip.id,
                item_id,
                viewer,
                VoteCastRequest(choice_venue_id="v_3391"),
            )
        except PermissionDeniedException as pde:
            viewer_vote_rejected = True
            assert pde.error_code == "INSUFFICIENT_ROOM_PERMISSIONS"
            print(f"✔ Viewer vote rejected: {pde.error_code} - '{pde.message}'")
        assert viewer_vote_rejected, "Security failure: Viewer was permitted to vote!"

        # 4.7 Non-member Voting Check
        outsider_vote_rejected = False
        try:
            cast_item_vote(
                session,
                trip.id,
                item_id,
                outsider,
                VoteCastRequest(choice_venue_id="v_3391"),
            )
        except PermissionDeniedException as pde:
            outsider_vote_rejected = True
            assert pde.error_code == "NOT_TRIP_PARTICIPANT"
            print(f"✔ Outsider vote rejected: {pde.error_code} - '{pde.message}'")
        assert outsider_vote_rejected

        # 4.8 Closed / Expired Voting Window Check
        # Set vote_closes_at to the past
        db_item = session.get(ItineraryItem, item_id)
        db_item.vote_closes_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        session.add(db_item)
        session.commit()

        expired_vote_rejected = False
        try:
            cast_item_vote(
                session,
                trip.id,
                item_id,
                leader,
                VoteCastRequest(choice_venue_id="v_3391"),
            )
        except ConflictException as ce:
            expired_vote_rejected = True
            assert ce.error_code == "VOTE_WINDOW_CLOSED"
            print(f"✔ Expired voting window rejected: {ce.error_code} - '{ce.message}'")
        assert expired_vote_rejected

        # 4.9 Resolve Vote: Leader resolves and locks item
        res_state = resolve_item_vote(
            session,
            trip.id,
            item_id,
            leader,
            VoteResolveRequest(apply_winning_venue=True),
        )
        assert res_state.lifecycle_stage == LifecycleStage.LOCKED
        assert res_state.winning_venue_id == v_3392_obj.id
        print(f"✔ Leader resolved vote: winner='{res_state.winning_venue_id}', stage='{res_state.lifecycle_stage.value}'.")

        # 4.10 Voting on Locked Item Check
        vote_on_locked_rejected = False
        try:
            cast_item_vote(
                session,
                trip.id,
                item_id,
                leader,
                VoteCastRequest(choice_venue_id="v_3391"),
            )
        except ConflictException as ce:
            vote_on_locked_rejected = True
            assert ce.error_code == "VOTE_ALREADY_RESOLVED"
            print(f"✔ Vote on resolved/locked item rejected: {ce.error_code} - '{ce.message}'\n")
        assert vote_on_locked_rejected

    # 7. Budget Split Validation
    print("--- 5. Budget Split & Decimal Precision Validation ---")
    p_ids = [test_user_ids[0], test_user_ids[1], test_user_ids[2]]  # Leader, Planner A, Planner B

    # 5.1 Even Split Calculation & Remainder Cent Distribution
    # €100.00 / 3 = 33.33 with 1 cent remainder
    even_100 = allocate_even_split(Decimal("100.00"), p_ids)
    print(f"✔ Even split of €100.00 across 3 participants: {even_100}")
    assert even_100[p_ids[0]] == Decimal("33.34")  # First receives remainder cent
    assert even_100[p_ids[1]] == Decimal("33.33")
    assert even_100[p_ids[2]] == Decimal("33.33")
    assert sum(even_100.values(), Decimal("0.00")) == Decimal("100.00")
    print(f"✔ Even split exact reconciliation: sum = €{sum(even_100.values(), Decimal('0.00'))} == €100.00.")

    # Even split invalid inputs
    try:
        allocate_even_split(Decimal("-50.00"), p_ids)
        assert False, "Allowed negative split amount!"
    except AppException as ae:
        assert ae.error_code == "NEGATIVE_SPLIT_AMOUNT"
        print(f"✔ Negative amount rejected: {ae.error_code} - '{ae.message}'")

    try:
        allocate_even_split(Decimal("50.00"), [])
        assert False, "Allowed empty participants!"
    except AppException as ae:
        assert ae.error_code == "EMPTY_SPLIT_PARTICIPANTS"
        print(f"✔ Empty participants rejected: {ae.error_code} - '{ae.message}'")

    # 5.2 Weighted Split Calculation (Hamilton's Largest-Remainder Method)
    # Weights: Leader=1.0 (25%), Planner A=2.0 (50%), Planner B=1.0 (25%)
    weights = {
        p_ids[0]: Decimal("1.0000"),
        p_ids[1]: Decimal("2.0000"),
        p_ids[2]: Decimal("1.0000"),
    }
    weighted_100 = allocate_weighted_split(Decimal("100.00"), weights)
    print(f"✔ Weighted split of €100.00 (weights 1:2:1): {weighted_100}")
    assert weighted_100[p_ids[0]] == Decimal("25.00")
    assert weighted_100[p_ids[1]] == Decimal("50.00")
    assert weighted_100[p_ids[2]] == Decimal("25.00")
    assert sum(weighted_100.values(), Decimal("0.00")) == Decimal("100.00")
    print("✔ Weighted split exact reconciliation: sum = €100.00.")

    # Weighted split with odd fractional cent remainder (e.g. €77.77 with weights 1:1:1)
    uneven_weights = {p_ids[0]: 1, p_ids[1]: 1, p_ids[2]: 1}
    weighted_odd = allocate_weighted_split(Decimal("77.77"), uneven_weights)
    assert sum(weighted_odd.values(), Decimal("0.00")) == Decimal("77.77")
    print(f"✔ Uneven weighted split (€77.77): {weighted_odd}, sum = €{sum(weighted_odd.values(), Decimal('0.00'))}.")

    # Weighted split invalid weight
    try:
        allocate_weighted_split(Decimal("100.00"), {p_ids[0]: Decimal("0.0")})
        assert False, "Allowed zero weight!"
    except AppException as ae:
        assert ae.error_code == "INVALID_SPLIT_WEIGHT"
        print(f"✔ Zero weight rejected: {ae.error_code} - '{ae.message}'")

    # 5.3 Custom Split Calculation & Reconciliation
    custom_allocs = {
        p_ids[0]: Decimal("45.50"),
        p_ids[1]: Decimal("30.25"),
        p_ids[2]: Decimal("24.25"),
    }
    custom_res = allocate_custom_split(Decimal("100.00"), custom_allocs)
    assert sum(custom_res.values(), Decimal("0.00")) == Decimal("100.00")
    print(f"✔ Custom split exact reconciliation: {custom_res}, sum = €100.00.")

    # Custom split sum mismatch
    try:
        allocate_custom_split(Decimal("100.00"), {p_ids[0]: Decimal("50.00"), p_ids[1]: Decimal("40.00")})
        assert False, "Allowed mismatched sum in custom split!"
    except AppException as ae:
        assert ae.error_code == "CUSTOM_SPLIT_SUM_MISMATCH"
        print(f"✔ Custom sum mismatch rejected: {ae.error_code} - '{ae.message}'")

    # Custom split negative allocation
    try:
        allocate_custom_split(Decimal("100.00"), {p_ids[0]: Decimal("-10.00"), p_ids[1]: Decimal("110.00")})
        assert False, "Allowed negative allocation in custom split!"
    except AppException as ae:
        assert ae.error_code == "NEGATIVE_CUSTOM_ALLOCATION"
        print(f"✔ Negative custom allocation rejected: {ae.error_code} - '{ae.message}'")

    # 5.4 Database Persistence of Budget Allocation
    with Session(bind=engine) as session:
        planner_a = session.get(User, test_user_ids[1])
        record = record_budget_allocation(
            session,
            test_trip_id,
            planner_a,
            CustomBudgetSplitInput(
                splitType=SplitType.EVEN,
                totalAmount=Decimal("120.00"),
                category="food",
                description="Group Seafood Dinner",
                itineraryItemId=item_id,
            ),
        )
        assert record.id is not None
        assert record.total_amount == Decimal("120.00")
        assert len(record.splits) == 4  # 4 trip participants

        # Verify exact sum of splits in DB
        split_sum = session.scalar(
            select(func.sum(BudgetSplit.allocated_amount)).where(BudgetSplit.budget_record_id == record.id)
        )
        assert Decimal(str(split_sum)) == Decimal("120.00")
        print(f"✔ BUDGET DB CHECK: Persisted BudgetRecord €120.00 with {len(record.splits)} BudgetSplits, exact DB sum = €{split_sum}.\n")

    # 8. Conflict Detection Validation
    print("--- 6. Conflict Detection Engine Validation ---")
    with Session(bind=engine) as session:
        planner_a = session.get(User, test_user_ids[1])

        # 6.1 Schedule Overlap Conflict
        # Create overlapping items on Day 1:
        # Item A: 14:00 to 16:00 (v_3393)
        # Item B: 15:00 to 17:00 (v_3394) - overlaps between 15:00 and 16:00
        # Item C: 16:00 to 18:00 (v_3395) - adjacent to Item A (end_a == start_c), NO overlap with A
        item_a, _ = create_board_item(
            session,
            test_trip_id,
            planner_a,
            ItineraryItemCreateRequest(
                venueId="v_3393",
                dayIndex=1,
                startTime=time(14, 0),
                endTime=time(16, 0),
                customCostOverride=Decimal("20.00"),
            ),
        )
        item_b, _ = create_board_item(
            session,
            test_trip_id,
            planner_a,
            ItineraryItemCreateRequest(
                venueId="v_3394",
                dayIndex=1,
                startTime=time(15, 0),
                endTime=time(17, 0),
                customCostOverride=Decimal("25.00"),
            ),
        )
        item_c, _ = create_board_item(
            session,
            test_trip_id,
            planner_a,
            ItineraryItemCreateRequest(
                venueId="v_3395",
                dayIndex=1,
                startTime=time(16, 0),
                endTime=time(18, 0),
                customCostOverride=Decimal("15.00"),
            ),
        )

        # Run conflict detection
        conflict_sync = evaluate_and_sync_trip_conflicts(session, test_trip_id)
        conflicts_report = get_trip_conflicts_report(session, test_trip_id, planner_a)

        print(f"✔ Conflict detection executed in {conflicts_report.detection_latency_ms:.2f} ms.")
        print(f"✔ Active conflicts detected: {conflicts_report.active_conflict_count}")

        # Verify detected overlap conflict
        overlap_conflicts = [
            c for c in conflicts_report.active_conflicts
            if c.conflict_type == "overlap"
        ]
        assert len(overlap_conflicts) >= 1
        # Specifically verify overlap between Item A and Item B
        ab_overlap = [c for c in overlap_conflicts if item_a.id in c.item_ids and item_b.id in c.item_ids]
        assert len(ab_overlap) == 1
        c_overlap = ab_overlap[0]
        assert c_overlap.day_index == 1
        assert c_overlap.status == "active"
        print(f"✔ OVERLAP DETECTED:")
        print(f"    Type:        {c_overlap.conflict_type}")
        print(f"    Status:      {c_overlap.status}")
        print(f"    Day Index:   {c_overlap.day_index}")
        print(f"    Explanation: '{c_overlap.message}'")
        print(f"    Classification: Advisory warning returned in room conflict report.")

        # Verify adjacent non-overlapping slots (Item A 14-16 and Item C 16-18 do NOT conflict)
        ac_overlap = [c for c in overlap_conflicts if item_a.id in c.item_ids and item_c.id in c.item_ids]
        assert len(ac_overlap) == 0
        print("✔ ADJACENT SLOTS CHECK: Adjacent items (14:00-16:00 and 16:00-18:00) verified non-conflicting.")

        # 6.2 Group Budget Overrun Conflict
        # Trip budget is €500.00. Record an expense of €550.00 to trigger group breach (> €500.00).
        record_budget_allocation(
            session,
            test_trip_id,
            planner_a,
            CustomBudgetSplitInput(
                splitType=SplitType.EVEN,
                totalAmount=Decimal("550.00"),
                category="lodging",
                description="Over-budget Villa",
            ),
        )

        # Run conflict detection again
        sync_after_budget = evaluate_and_sync_trip_conflicts(session, test_trip_id)
        report_after_budget = get_trip_conflicts_report(session, test_trip_id, planner_a)

        group_breaches = [
            c for c in report_after_budget.active_conflicts
            if c.conflict_type == "budgetBreach" and c.details.get("scope") == "group"
        ]
        assert len(group_breaches) == 1
        gb = group_breaches[0]
        print(f"✔ GROUP BUDGET BREACH DETECTED:")
        print(f"    Type:        {gb.conflict_type}")
        print(f"    Scope:       {gb.details.get('scope')}")
        print(f"    Status:      {gb.status}")
        print(f"    Explanation: '{gb.message}'")
        print(f"    Classification: Advisory warning with active status and real-time alert.")

        # 6.3 Personal Budget Ceiling Overrun Conflict
        # Viewer personal ceiling is €100.00.
        # Check if personal budget breach is detected for Viewer
        personal_breaches = [
            c for c in report_after_budget.active_conflicts
            if c.conflict_type == "budgetBreach" and c.details.get("scope") == "personal"
        ]
        # In the €550.00 even split among 4 participants, each participant is allocated €137.50 (> €100.00 ceiling!)
        assert len(personal_breaches) >= 1
        viewer_breach = [c for c in personal_breaches if test_user_ids[3] in c.participant_ids]
        assert len(viewer_breach) == 1
        vb = viewer_breach[0]
        print(f"✔ PERSONAL BUDGET CEILING BREACH DETECTED:")
        print(f"    Type:        {vb.conflict_type}")
        print(f"    Scope:       {vb.details.get('scope')}")
        print(f"    Status:      {vb.status}")
        print(f"    Explanation: '{vb.message}'\n")

    # 9. Cleanup of Test-Only Records
    print("--- 7. Cleanup of Test-Only Records ---")
    with Session(bind=engine) as session:
        t = session.get(Trip, test_trip_id)
        if t is not None:
            session.delete(t)
            session.commit()
            print(f"✔ Deleted test trip '{test_trip_id}' (cascaded to all items, memberships, budget records, splits, and votes).")

        for uid in test_user_ids:
            u = session.get(User, uid)
            if u is not None:
                session.delete(u)
        session.commit()
        print(f"✔ Deleted 5 test users from disposable DB.")

        post_dest = session.scalar(select(func.count(Destination.id)))
        post_venues = session.scalar(select(func.count(Venue.id)))
        post_tags = session.scalar(select(func.count()).select_from(app.models.destination.VenueDietaryTag))
        post_users = session.scalar(select(func.count(User.id)))
        post_trips = session.scalar(select(func.count(Trip.id)))
        post_items = session.scalar(select(func.count(ItineraryItem.id)))
        post_votes = session.scalar(select(func.count(ItemVote.itinerary_item_id)))
        post_budget_rec = session.scalar(select(func.count(BudgetRecord.id)))
        post_budget_splits = session.scalar(select(func.count(BudgetSplit.id)))

        assert post_dest == 1
        assert post_venues == 20
        assert post_tags == 90
        assert post_users == 0
        assert post_trips == 0
        assert post_items == 0
        assert post_votes == 0
        assert post_budget_rec == 0
        assert post_budget_splits == 0
        print(f"✔ Post-cleanup disposable DB verified: 1 destination, 20 venues, 90 tags, 0 users, 0 trips, 0 items, 0 votes, 0 budget records.\n")

    # 10. Protected Development Database Integrity Check
    print("--- 8. Protected Development Database Integrity Check ---")
    stat_after = protected_db_path.stat()
    size_after = stat_after.st_size
    mtime_after = stat_after.st_mtime_ns

    print(f"Protected DB size after:   {size_after:,} bytes")
    print(f"Protected DB mtime after:  {mtime_after} ns")

    if size_before != size_after:
        raise RuntimeError(
            f"CRITICAL BREACH: Protected DB size changed from {size_before} to {size_after} bytes!"
        )

    if mtime_before != mtime_after:
        raise RuntimeError(
            f"CRITICAL BREACH: Protected DB mtime changed from {mtime_before} to {mtime_after}!"
        )

    print("✔ Protected development database size and timestamp are EXACTLY unchanged (0 bytes modified).\n")

    print("=================================================================")
    print("MILESTONE 8.3.6 COMPLETED SUCCESSFULLY")
    print("=================================================================")

    return {
        "status": "PASS",
        "disposable_db_path": str(disposable_db_path),
        "protected_db_path": str(protected_db_path),
        "venues_preserved": 20,
        "voting_lifecycle": "PASS",
        "voting_duplicate_rejected": "PASS",
        "voting_viewer_rejected": "PASS",
        "budget_even_split": "PASS",
        "budget_weighted_split": "PASS",
        "budget_custom_split": "PASS",
        "budget_reconciliation": "PASS",
        "conflict_overlap_detected": "PASS",
        "conflict_group_budget_breach": "PASS",
        "conflict_personal_budget_breach": "PASS",
        "cleanup_complete": "PASS",
        "protected_db_unmodified": True,
    }


if __name__ == "__main__":
    run_milestone_8_3_6_validation()
