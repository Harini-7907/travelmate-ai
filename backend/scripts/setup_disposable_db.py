"""
TRAVELMATE AI — Milestone 8.3.2 Disposable Test Database Setup & Safety Audit

Creates the isolated disposable SQLite database at:
backend/.test_runtime/milestone_8_3.sqlite3

Ensures 100% isolation from the protected development database:
backend/travelmate_dev.db
"""

import os
from pathlib import Path
import sys
from typing import Dict, Any

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, event, text, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.exc import IntegrityError

import app.models  # noqa: F401 - Register all models with Base.metadata
from app.database.base import Base
from app.models.user import User


def run_milestone_8_3_2_setup() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.2 DISPOSABLE DATABASE SETUP")
    print("=================================================================\n")

    # 1. Resolve and print absolute paths
    protected_db_path = (backend_dir / "travelmate_dev.db").resolve()
    test_runtime_dir = (backend_dir / ".test_runtime").resolve()
    disposable_db_path = (test_runtime_dir / "milestone_8_3.sqlite3").resolve()

    print(f"Protected Development Database: {protected_db_path}")
    print(f"Disposable Test Database:        {disposable_db_path}\n")

    # 2. Hard safety guard
    print("--- 1. Safety Guard Verification ---")
    protected_str = str(protected_db_path).lower()
    disposable_str = str(disposable_db_path).lower()

    if protected_str == disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path equals protected development database path!")

    if "travelmate_dev.db" in disposable_str:
        raise RuntimeError("FATAL SAFETY ERROR: Target path contains 'travelmate_dev.db'!")

    if not disposable_str.startswith(str(test_runtime_dir).lower()):
        raise RuntimeError("FATAL SAFETY ERROR: Target path is outside .test_runtime directory!")

    print("✔ Hard safety guards passed: target is strictly isolated in .test_runtime.\n")

    # 3. Record protected database state BEFORE operations
    if not protected_db_path.exists():
        raise RuntimeError(f"Protected database not found at {protected_db_path}")

    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns

    print(f"Protected DB size before:  {size_before:,} bytes")
    print(f"Protected DB mtime before: {mtime_before} ns\n")

    # 4. Prepare directory and remove any pre-existing disposable DB
    test_runtime_dir.mkdir(parents=True, exist_ok=True)
    if disposable_db_path.exists():
        print(f"Removing prior disposable test database at {disposable_db_path}...")
        disposable_db_path.unlink()

    # 5. Build isolated SQLite engine with PRAGMA foreign_keys=ON
    print("--- 2. Building Isolated Engine & Enforcing Foreign Keys ---")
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

    # Verify foreign_keys pragma
    with engine.connect() as conn:
        fk_result = conn.execute(text("PRAGMA foreign_keys;")).scalar()
        print(f"PRAGMA foreign_keys status: {fk_result}")
        if fk_result != 1:
            raise RuntimeError("Foreign key enforcement failed to activate!")

    print("✔ SQLite foreign keys verified: ON (1)\n")

    # 6. Create schema using project SQLAlchemy models
    print("--- 3. Creating Schema from SQLAlchemy Models ---")
    Base.metadata.create_all(bind=engine)

    with engine.connect() as conn:
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        ).scalars().all()

    print(f"Generated {len(tables)} tables in disposable database:")
    for t in tables:
        print(f"  - {t}")
    print("✔ Full schema successfully created.\n")

    # 7. Verify foreign key enforcement via an invalid constraint test
    print("--- 4. Testing Foreign Key Enforcement ---")
    fk_enforced = False
    with Session(bind=engine) as session:
        try:
            # Attempt to insert a trip participant referencing a non-existent trip and user
            session.execute(
                text(
                    """
                    INSERT INTO trip_participants (
                        trip_id, user_id, room_role, joined_at
                    ) VALUES (
                        'non_existent_trip_id', 'non_existent_user_id',
                        'planner', CURRENT_TIMESTAMP
                    );
                    """
                )
            )
            session.commit()
        except IntegrityError as err:
            session.rollback()
            fk_enforced = True
            print(f"✔ Foreign key violation correctly caught: {type(err).__name__}")

    if not fk_enforced:
        raise RuntimeError("FAIL: SQLite allowed foreign key violation!")

    # 8. Disposable-only write/read/delete smoke test
    print("\n--- 5. Disposable-Only Write/Read/Delete Smoke Test ---")
    test_user_id = "smoke_test_user_999"
    with Session(bind=engine) as session:
        # Write
        smoke_user = User(
            id=test_user_id,
            email="smoke_test_temp@travelmate.ai",
            password_hash="pbkdf2:dummy_hash_for_smoke_test",
            display_name="Temporary Smoke Tester",
            role="planner",
            budget_ceiling=500.0,
            dietary_tags=["vegetarian"],
        )
        session.add(smoke_user)
        session.commit()
        print(f"✔ Write: Inserted temporary user {test_user_id}")

    with Session(bind=engine) as session:
        # Read
        retrieved = session.get(User, test_user_id)
        assert retrieved is not None, "Smoke test user was not found on read!"
        assert retrieved.email == "smoke_test_temp@travelmate.ai"
        assert retrieved.role == "planner"
        print(f"✔ Read: Retrieved user {retrieved.id} ({retrieved.email})")

        # Delete
        session.delete(retrieved)
        session.commit()
        print(f"✔ Delete: Removed temporary user {test_user_id}")

    with Session(bind=engine) as session:
        # Verify clean deletion
        remnant = session.get(User, test_user_id)
        assert remnant is None, "Smoke test user was not cleaned up!"
        user_count = session.scalar(select(User.id).limit(1))
        assert user_count is None, "Disposable database has unexpected residual users!"
        print("✔ Verification: Temporary smoke record deleted, database is clean and usable.\n")

    # 9. Record protected database state AFTER operations
    print("--- 6. Protected Development Database Integrity Check ---")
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

    # 10. Summary result
    print("=================================================================")
    print("MILESTONE 8.3.2 COMPLETED SUCCESSFULLY")
    print("=================================================================")
    return {
        "status": "PASS",
        "disposable_db_path": str(disposable_db_path),
        "protected_db_path": str(protected_db_path),
        "protected_db_size_bytes": size_after,
        "protected_db_mtime_ns": mtime_after,
        "tables_created": len(tables),
        "foreign_keys_enforced": True,
        "smoke_test_passed": True,
    }


if __name__ == "__main__":
    run_milestone_8_3_2_setup()
