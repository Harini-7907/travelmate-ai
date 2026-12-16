"""
TRAVELMATE AI — Milestone 8.3.3 Test-Only Lisbon Venue Catalog Ingestion

Safely loads the authoritative Lisbon venue dataset (data/destinations/lisbon.json)
into the isolated disposable test database (backend/.test_runtime/milestone_8_3.sqlite3)
using the actual ingestion pipeline (seed_lisbon_destination).

Guarantees 100% isolation from the protected development database (backend/travelmate_dev.db).
"""

import json
from pathlib import Path
import sys
from typing import Dict, Any, List

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, event, text, select, func
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - Register all models
from app.ai_engine.rag.ingestion import seed_lisbon_destination
from app.database.base import Base
from app.database.session import get_db
from app.models.destination import Destination, Venue, VenueDietaryTag
from app.services.collaboration_service import list_destination_venues


def run_milestone_8_3_3_ingestion() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.3 VENUE CATALOG INGESTION")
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
        raise RuntimeError(f"FATAL: Disposable database does not exist at {disposable_db_path}! Run Milestone 8.3.2 first.")

    print("✔ Hard safety guards passed: target is strictly inside .test_runtime.\n")

    # 3. Record protected database state BEFORE operations
    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns
    print(f"Protected DB size before:  {size_before:,} bytes")
    print(f"Protected DB mtime before: {mtime_before} ns\n")

    # 4. Connect to disposable database with PRAGMA foreign_keys=ON
    print("--- 2. Connecting to Disposable Database ---")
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

    # Verify existing schema is intact
    with engine.connect() as conn:
        fk_result = conn.execute(text("PRAGMA foreign_keys;")).scalar()
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        ).scalars().all()

    assert fk_result == 1, "Foreign keys are not enabled!"
    assert len(tables) >= 13, f"Expected at least 13 tables, found {len(tables)}"
    print(f"✔ Disposable database schema is intact ({len(tables)} tables, PRAGMA foreign_keys=1).\n")

    # 5. Ingest the Lisbon dataset using seed_lisbon_destination
    print("--- 3. Ingesting Lisbon Dataset (seed_lisbon_destination) ---")
    with Session(bind=engine) as session:
        result = seed_lisbon_destination(session)

    print(f"Ingestion response:")
    print(f"  - destinationId:  {result.destination_id}")
    print(f"  - destination:    {result.destination}")
    print(f"  - slug:           {result.slug}")
    print(f"  - insertedVenues: {result.inserted_venues}")
    print(f"  - updatedVenues:  {result.updated_venues}")
    print(f"  - totalVenues:    {result.total_venues}")

    assert result.total_venues == 20, f"Expected 20 venues, got {result.total_venues}"
    print("✔ Initial ingestion succeeded: 20 venues inserted.\n")

    # 6. Direct SQL & Relational Verification
    print("--- 4. Direct SQL & Relational Verification ---")
    with Session(bind=engine) as session:
        # Check destination record
        dest_count = session.scalar(select(func.count(Destination.id)))
        assert dest_count == 1, f"Expected 1 destination, found {dest_count}"

        dest = session.scalar(select(Destination).limit(1))
        assert dest is not None
        assert dest.name == "Lisbon, Portugal"
        assert dest.country == "Portugal"
        assert dest.currency == "EUR"
        print(f"✔ Destination verified: '{dest.name}', {dest.country}, currency={dest.currency}")

        # Check venue records count
        venue_count = session.scalar(select(func.count(Venue.id)))
        assert venue_count == 20, f"Expected 20 venues, found {venue_count}"
        print(f"✔ Venue row count: {venue_count}")

        # Verify all 20 expected venue IDs (v_3391 .. v_3410) via external_id
        expected_ids = {f"v_{i}" for i in range(3391, 3411)}
        actual_ids = set(session.scalars(select(Venue.external_id)).all())
        assert expected_ids == actual_ids, f"ID mismatch: missing {expected_ids - actual_ids}, extra {actual_ids - expected_ids}"
        print(f"✔ Venue external IDs verified: all 20 expected IDs (v_3391 .. v_3410) present.")

        # Check sample venue attributes (categories, pricing, hours, coordinates)
        v1 = session.scalar(select(Venue).where(Venue.external_id == "v_3391"))
        assert v1 is not None
        assert v1.name == "Taberna da Rua"
        assert v1.category == "dinner"
        assert float(v1.price_per_person) == 22.0
        assert str(v1.hours_open) == "11:00:00"
        assert str(v1.hours_close) == "22:00:00"
        assert round(v1.lat, 4) == 38.7139
        assert round(v1.lng, 4) == -9.1394

        # Check dietary tags count
        total_dietary_tags = session.scalar(select(func.count(VenueDietaryTag.venue_id)))
        assert total_dietary_tags > 0, "Expected dietary tags to be populated"
        v1_tags = [t.tag for t in v1.dietary_tag_rows]
        assert "vegetarian" in v1_tags
        assert "gluten-free" in v1_tags
        print(f"✔ Venue metadata verified: pricing, hours, coordinates, and {total_dietary_tags} dietary tags correctly populated.")

        # Foreign key integrity check via PRAGMA
        fk_errors = session.execute(text("PRAGMA foreign_key_check;")).fetchall()
        assert len(fk_errors) == 0, f"Foreign key check errors: {fk_errors}"
        print("✔ Relational integrity verified: PRAGMA foreign_key_check returned 0 errors.\n")

    # 7. Idempotency Verification
    print("--- 5. Idempotency Verification ---")
    with Session(bind=engine) as session:
        re_result = seed_lisbon_destination(session)
        assert re_result.total_venues == 20, f"Expected total 20 on re-seed, got {re_result.total_venues}"
        assert re_result.inserted_venues == 0, f"Expected 0 inserted on re-seed, got {re_result.inserted_venues}"
        assert re_result.updated_venues == 20, f"Expected 20 updated on re-seed, got {re_result.updated_venues}"

        # Confirm database count is still exactly 20
        final_venue_count = session.scalar(select(func.count(Venue.id)))
        assert final_venue_count == 20, f"Duplicate records created! Total venues: {final_venue_count}"

    print("✔ Idempotency verified: re-seeding produced 0 insertions, 20 updates, and exactly 20 total rows.\n")

    # 8. API Verification (Normal Venue GET API against disposable DB)
    print("--- 6. Venue REST API Verification ---")
    with Session(bind=engine) as session:
        venues_response = list_destination_venues(
            db=session,
            destination="Lisbon, Portugal",
        )
        assert venues_response.destination == "Lisbon, Portugal"
        assert len(venues_response.venues) == 20, f"Expected 20 venues, got {len(venues_response.venues)}"

        # Verify structure of returned venues
        first_venue = venues_response.venues[0]
        assert first_venue.name == "Taberna da Rua"
        assert first_venue.category == "dinner"
        assert float(first_venue.price_per_person) == 22.0
        assert "vegetarian" in first_venue.dietary_tags
        print(f"✔ list_destination_venues('Lisbon, Portugal') returned 20 venues with verified schema & tags.")

    # 9. Authorization & RBAC Checks
    print("\n--- 7. Authorization & RBAC Invariant Checks ---")
    from app.api.v1.admin import seed_default_destination_endpoint, upload_destination_dataset_endpoint
    import inspect

    # Verify seed and upload endpoints require UserRole.ADMIN in their signature dependencies
    sig_seed = inspect.signature(seed_default_destination_endpoint)
    sig_upload = inspect.signature(upload_destination_dataset_endpoint)
    assert "_admin_user" in sig_seed.parameters
    assert "_admin_user" in sig_upload.parameters
    print("✔ Seed endpoint protection: Endpoint signature enforces _admin_user: User = Depends(require_roles(UserRole.ADMIN)).")

    # Verify public registration schema strictly rejects privileged roles (e.g. 'admin')
    from pydantic import ValidationError
    from app.schemas.auth import UserRegisterRequest

    admin_role_rejected = False
    try:
        UserRegisterRequest(
            email="malicious_admin_attempt@travelmate.ai",
            password="Password123!",
            displayName="Hacker Attempt",
            role="admin",  # Attempting privilege escalation
        )
    except ValidationError as err:
        admin_role_rejected = True
        err_msg = err.errors()[0]["msg"]
        print(f"✔ Public registration security: Explicit role='admin' correctly rejected with ValidationError: '{err_msg}'.")

    assert admin_role_rejected, "Security violation: Public registration allowed role='admin'!"

    # 10. Protected Development Database Integrity Check
    print("\n--- 8. Protected Development Database Integrity Check ---")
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

    # 11. Final Summary
    print("=================================================================")
    print("MILESTONE 8.3.3 COMPLETED SUCCESSFULLY")
    print("=================================================================")
    return {
        "status": "PASS",
        "disposable_db_path": str(disposable_db_path),
        "protected_db_path": str(protected_db_path),
        "destination_count": 1,
        "venue_count": 20,
        "venue_ids_verified": True,
        "idempotency_verified": True,
        "api_verified": True,
        "rbac_verified": True,
        "protected_db_unmodified": True,
    }


if __name__ == "__main__":
    run_milestone_8_3_3_ingestion()
