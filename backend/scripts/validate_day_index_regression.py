"""Validation script for Milestone 8.3.7: Day-Index Correction & Regression Testing.

Strictly runs against the disposable database:
    backend/.test_runtime/milestone_8_3.sqlite3

Safety invariants:
- Never writes to backend/travelmate_dev.db.
- Enforces strict path guards.
- Verifies protected DB size and timestamp before and after.
- Cleans up disposable DB test artifacts.
"""

import os
import sys
import time
from datetime import date, time as dtime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from pydantic import ValidationError
from sqlalchemy import create_engine, event, text, select, func
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - Register all models
from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    PermissionDeniedException,
)
from app.core.security import UserRole, hash_password
from app.models.destination import Destination, Venue
from app.models.enums import LifecycleStage, SplitType, TripStatus
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.collaboration import (
    ItineraryItemCreateRequest,
    ItineraryItemLockRequest,
    ItineraryItemMoveRequest,
    ItineraryItemUpdateRequest,
)
from app.services.collaboration_service import (
    _validate_day_index_for_trip,
    create_board_item,
    delete_board_item,
    list_board_items,
    move_board_item,
    set_board_item_lock,
    update_board_item,
)
from app.websocket.manager import ws_manager


def run_milestone_8_3_7_validation() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.7 DAY-INDEX REGRESSION VALIDATION")
    print("=================================================================\n")

    # 1. Resolve and verify absolute paths
    protected_db_path = (backend_dir / "travelmate_dev.db").resolve()
    test_runtime_dir = (backend_dir / ".test_runtime").resolve()
    disposable_db_path = (test_runtime_dir / "milestone_8_3.sqlite3").resolve()

    print(f"Protected Development Database: {protected_db_path}")
    print(f"Disposable Test Database:        {disposable_db_path}\n")

    # 2. Hard safety guards
    assert disposable_db_path != protected_db_path, "FATAL: Disposable path matches protected path!"
    assert disposable_db_path.parent == test_runtime_dir, "FATAL: Disposable DB is not in .test_runtime directory!"
    assert str(disposable_db_path).endswith("milestone_8_3.sqlite3"), "FATAL: Unexpected disposable DB filename!"

    # 3. Baseline stats of protected DB
    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns
    print(f"Protected DB Preflight: {size_before:,} bytes, mtime_ns={mtime_before}")

    # 4. Connect to disposable DB
    db_url = f"sqlite:///{disposable_db_path}"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    test_user_ids: List[str] = []
    test_trip_ids: List[str] = []

    try:
        # Verify disposable schema & venues exist
        with Session(bind=engine) as session:
            venue_count = session.scalar(select(func.count(Venue.id)))
            print(f"✔ Disposable DB connected: found {venue_count} venues.")
            assert venue_count >= 20, f"Expected at least 20 venues, found {venue_count}"

            # Setup test leader & planner
            leader = User(
                email="m837_leader@travelmate.ai",
                password_hash=hash_password("Pass123!"),
                display_name="M837 Leader",
                role=UserRole.LEADER.value,
                budget_ceiling=Decimal("3000.00"),
            )
            planner = User(
                email="m837_planner@travelmate.ai",
                password_hash=hash_password("Pass123!"),
                display_name="M837 Planner",
                role=UserRole.PLANNER.value,
                budget_ceiling=Decimal("2000.00"),
            )
            session.add_all([leader, planner])
            session.commit()
            test_user_ids.extend([leader.id, planner.id])
            print(f"✔ Created test users: Leader ({leader.id}), Planner ({planner.id})")

            # -----------------------------------------------------------------
            # TEST 1: 5-Day Trip Boundary Validation (The Confirmed Defect)
            # -----------------------------------------------------------------
            print("\n--- TEST 1: 5-Day Trip Boundaries (2026-12-01 to 2026-12-05) ---")
            trip_5d = Trip(
                name="5-Day Boundary Test Trip",
                leader_user_id=leader.id,
                destination="Lisbon, Portugal",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 5),
                total_budget=Decimal("5000.00"),
                status=TripStatus.LIVE.value,
            )
            session.add(trip_5d)
            session.commit()
            test_trip_ids.append(trip_5d.id)

            session.add_all([
                TripMembership(trip_id=trip_5d.id, user_id=leader.id, room_role=UserRole.LEADER.value),
                TripMembership(trip_id=trip_5d.id, user_id=planner.id, room_role=UserRole.PLANNER.value),
            ])
            session.commit()

            # First valid day: dayIndex = 0
            item_d0, _ = create_board_item(
                session,
                trip_5d.id,
                planner,
                ItineraryItemCreateRequest(
                    venueId="v_3391",
                    dayIndex=0,
                    startTime=dtime(9, 0),
                    endTime=dtime(11, 0),
                ),
            )
            assert item_d0.day_index == 0
            print("✔ Day 0 (first valid): Successfully created item.")

            # Last valid day: dayIndex = 4 (trip_days - 1)
            item_d4, _ = create_board_item(
                session,
                trip_5d.id,
                planner,
                ItineraryItemCreateRequest(
                    venueId="v_3392",
                    dayIndex=4,
                    startTime=dtime(14, 0),
                    endTime=dtime(16, 0),
                ),
            )
            assert item_d4.day_index == 4
            print("✔ Day 4 (last valid): Successfully created item.")

            # First invalid day: dayIndex = 5 (THE DEFECT: previously accepted, now rejected!)
            day_5_rejected = False
            try:
                create_board_item(
                    session,
                    trip_5d.id,
                    planner,
                    ItineraryItemCreateRequest(
                        venueId="v_3393",
                        dayIndex=5,
                        startTime=dtime(17, 0),
                        endTime=dtime(19, 0),
                    ),
                )
            except AppException as ae:
                day_5_rejected = True
                print(f"✔ DEFECT FIXED — Day 5 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
                assert "0 to 4" in ae.message
            assert day_5_rejected, "CRITICAL DEFECT: dayIndex=5 was accepted on a 5-day trip!"

            # Larger invalid day: dayIndex = 6
            day_6_rejected = False
            try:
                create_board_item(
                    session,
                    trip_5d.id,
                    planner,
                    ItineraryItemCreateRequest(
                        venueId="v_3394",
                        dayIndex=6,
                        startTime=dtime(10, 0),
                        endTime=dtime(12, 0),
                    ),
                )
            except AppException as ae:
                day_6_rejected = True
                print(f"✔ Day 6 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
            assert day_6_rejected

            # -----------------------------------------------------------------
            # TEST 2: 1-Day Trip Boundary Validation
            # -----------------------------------------------------------------
            print("\n--- TEST 2: 1-Day Trip Boundaries (2026-12-01 to 2026-12-01) ---")
            trip_1d = Trip(
                name="1-Day Excursion Trip",
                leader_user_id=leader.id,
                destination="Lisbon, Portugal",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 1),
                total_budget=Decimal("1000.00"),
                status=TripStatus.LIVE.value,
            )
            session.add(trip_1d)
            session.commit()
            test_trip_ids.append(trip_1d.id)

            session.add_all([
                TripMembership(trip_id=trip_1d.id, user_id=leader.id, room_role=UserRole.LEADER.value),
                TripMembership(trip_id=trip_1d.id, user_id=planner.id, room_role=UserRole.PLANNER.value),
            ])
            session.commit()

            # Valid: dayIndex = 0
            item_1d_d0, _ = create_board_item(
                session,
                trip_1d.id,
                planner,
                ItineraryItemCreateRequest(
                    venueId="v_3391",
                    dayIndex=0,
                    startTime=dtime(10, 0),
                    endTime=dtime(12, 0),
                ),
            )
            assert item_1d_d0.day_index == 0
            print("✔ 1-Day Trip: Day 0 created successfully.")

            # Invalid: dayIndex = 1 (first invalid day for 1-day trip)
            day_1d_1_rejected = False
            try:
                create_board_item(
                    session,
                    trip_1d.id,
                    planner,
                    ItineraryItemCreateRequest(
                        venueId="v_3392",
                        dayIndex=1,
                        startTime=dtime(14, 0),
                        endTime=dtime(16, 0),
                    ),
                )
            except AppException as ae:
                day_1d_1_rejected = True
                print(f"✔ 1-Day Trip: Day 1 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
                assert "0 to 0" in ae.message
            assert day_1d_1_rejected, "CRITICAL: dayIndex=1 was accepted on 1-day trip!"

            # -----------------------------------------------------------------
            # TEST 3: 2-Day Trip Boundary Validation
            # -----------------------------------------------------------------
            print("\n--- TEST 3: 2-Day Trip Boundaries (2026-12-01 to 2026-12-02) ---")
            trip_2d = Trip(
                name="2-Day Weekend Trip",
                leader_user_id=leader.id,
                destination="Lisbon, Portugal",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 2),
                total_budget=Decimal("2000.00"),
                status=TripStatus.LIVE.value,
            )
            session.add(trip_2d)
            session.commit()
            test_trip_ids.append(trip_2d.id)

            session.add_all([
                TripMembership(trip_id=trip_2d.id, user_id=leader.id, room_role=UserRole.LEADER.value),
                TripMembership(trip_id=trip_2d.id, user_id=planner.id, room_role=UserRole.PLANNER.value),
            ])
            session.commit()

            # Valid: day 0 and day 1
            for d in (0, 1):
                item_2d, _ = create_board_item(
                    session,
                    trip_2d.id,
                    planner,
                    ItineraryItemCreateRequest(
                        venueId="v_3391",
                        dayIndex=d,
                        startTime=dtime(10 + d, 0),
                        endTime=dtime(12 + d, 0),
                    ),
                )
                assert item_2d.day_index == d
            print("✔ 2-Day Trip: Days 0 and 1 created successfully.")

            # Invalid: day 2
            day_2d_2_rejected = False
            try:
                create_board_item(
                    session,
                    trip_2d.id,
                    planner,
                    ItineraryItemCreateRequest(
                        venueId="v_3392",
                        dayIndex=2,
                        startTime=dtime(15, 0),
                        endTime=dtime(17, 0),
                    ),
                )
            except AppException as ae:
                day_2d_2_rejected = True
                print(f"✔ 2-Day Trip: Day 2 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
                assert "0 to 1" in ae.message
            assert day_2d_2_rejected

            # -----------------------------------------------------------------
            # TEST 4: Update and Move Operations Day Validation
            # -----------------------------------------------------------------
            print("\n--- TEST 4: Update and Move Day Validation ---")
            # Update item_d0 on 5-day trip:
            # Valid update: dayIndex 1
            u_valid = update_board_item(
                session,
                trip_5d.id,
                item_d0.id,
                planner,
                ItineraryItemUpdateRequest(expectedVersion=1, dayIndex=1),
            )
            assert u_valid.day_index == 1
            assert u_valid.position_version == 2
            print("✔ Update: Moved item to valid dayIndex=1 (version incremented: 1 -> 2).")

            # Invalid update: dayIndex 5 (rejected)
            u_invalid_rejected = False
            try:
                update_board_item(
                    session,
                    trip_5d.id,
                    item_d0.id,
                    planner,
                    ItineraryItemUpdateRequest(expectedVersion=2, dayIndex=5),
                )
            except AppException as ae:
                u_invalid_rejected = True
                print(f"✔ Update: Invalid dayIndex=5 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
            assert u_invalid_rejected

            # Valid move: dayIndex 3
            m_valid = move_board_item(
                session,
                trip_5d.id,
                item_d0.id,
                planner,
                ItineraryItemMoveRequest(
                    expectedVersion=2,
                    dayIndex=3,
                    startTime=dtime(15, 0),
                    endTime=dtime(17, 0),
                ),
            )
            assert m_valid.day_index == 3
            assert m_valid.position_version == 3
            print("✔ Move: Moved item to valid dayIndex=3 (version incremented: 2 -> 3).")

            # Invalid move: dayIndex 5 (rejected)
            m_invalid_rejected = False
            try:
                move_board_item(
                    session,
                    trip_5d.id,
                    item_d0.id,
                    planner,
                    ItineraryItemMoveRequest(
                        expectedVersion=3,
                        dayIndex=5,
                        startTime=dtime(15, 0),
                        endTime=dtime(17, 0),
                    ),
                )
            except AppException as ae:
                m_invalid_rejected = True
                print(f"✔ Move: Invalid dayIndex=5 rejected: {ae.error_code} - '{ae.message}'")
                assert ae.error_code == "INVALID_DAY_INDEX"
            assert m_invalid_rejected

            # Verify persisted record in DB was preserved
            db_item = session.get(ItineraryItem, item_d0.id)
            assert db_item.day_index == 3
            assert db_item.position_version == 3
            print("✔ DB CHECK: Persisted record remained intact at dayIndex=3, version=3.")

            # -----------------------------------------------------------------
            # TEST 5: Concurrency and RBAC Regression
            # -----------------------------------------------------------------
            print("\n--- TEST 5: Concurrency and RBAC Invariants ---")
            # Concurrency check
            stale_concurrency_rejected = False
            try:
                update_board_item(
                    session,
                    trip_5d.id,
                    item_d0.id,
                    planner,
                    ItineraryItemUpdateRequest(expectedVersion=1, dayIndex=2),
                )
            except ConflictException as ce:
                stale_concurrency_rejected = True
                print(f"✔ Concurrency: Stale expectedVersion=1 rejected: {ce.error_code}")
                assert ce.error_code == "STALE_ITEM_VERSION"
            assert stale_concurrency_rejected

            # Lock regression
            locked_item = set_board_item_lock(
                session, trip_5d.id, item_d0.id, leader, ItineraryItemLockRequest(locked=True)
            )
            assert locked_item.lifecycle_stage == LifecycleStage.LOCKED
            print("✔ Item locked by Leader.")

            # Move locked item with overrideLock=True to invalid day 5
            move_locked_invalid_rejected = False
            try:
                move_board_item(
                    session,
                    trip_5d.id,
                    item_d0.id,
                    leader,
                    ItineraryItemMoveRequest(
                        expectedVersion=locked_item.position_version,
                        dayIndex=5,
                        startTime=dtime(10, 0),
                        endTime=dtime(12, 0),
                        overrideLock=True,
                    ),
                )
            except AppException as ae:
                move_locked_invalid_rejected = True
                print(f"✔ Locked item with override to invalid dayIndex=5 rejected: {ae.error_code}")
                assert ae.error_code == "INVALID_DAY_INDEX"
            assert move_locked_invalid_rejected

            # Unlock
            set_board_item_lock(
                session, trip_5d.id, item_d0.id, leader, ItineraryItemLockRequest(locked=False)
            )

    finally:
        # Clean up test artifacts from disposable DB
        with Session(bind=engine) as session:
            for tid in test_trip_ids:
                t = session.get(Trip, tid)
                if t:
                    session.delete(t)
            for uid in test_user_ids:
                u = session.get(User, uid)
                if u:
                    session.delete(u)
            session.commit()
            print("\n✔ Cleaned up test trips and users from disposable DB.")

    # 5. Final safety verification of protected DB
    stat_after = protected_db_path.stat()
    size_after = stat_after.st_size
    mtime_after = stat_after.st_mtime_ns
    print(f"\nProtected DB Post-run:  {size_after:,} bytes, mtime_ns={mtime_after}")
    assert size_before == size_after, f"Protected DB size altered: {size_before} -> {size_after}"
    assert mtime_before == mtime_after, f"Protected DB mtime altered: {mtime_before} -> {mtime_after}"
    print("✔ SAFETY CONFIRMED: Protected development database was not touched (0 bytes / 0 ns changed)!\n")

    return {
        "status": "SUCCESS",
        "protected_db_untouched": True,
        "disposable_db": str(disposable_db_path),
    }


if __name__ == "__main__":
    result = run_milestone_8_3_7_validation()
    print(f"Result: {result}")
