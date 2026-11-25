"""Latency Benchmark for the Hybrid Recommendation Engine (PRD Section 6.3 & KPI Performance).

Measures recommendation response latency distribution over repeated runs:
- Warm-up phase
- 100 consecutive requests
- Computes Mean, Median (P50), P95, P99, Min, and Max latencies.
- Target: Sub-50ms response latency for recommendation generation.
"""

from __future__ import annotations

from pathlib import Path
import statistics
import sys
import time

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.ai_engine.rag.ingestion import seed_lisbon_destination
from app.ai_engine.recommendations.hybrid_model import generate_hybrid_recommendations
from app.database.base import Base
from app.models.collaboration import Interaction
from app.models.destination import Destination, Venue
from app.models.enums import TripStatus, UserRole
from app.models.trip import Trip, TripMembership
from app.models.user import User


def benchmark_recommendation_latency(iterations: int = 100) -> None:
    print("=" * 80)
    print("TRAVELMATE AI — HYBRID RECOMMENDATION ENGINE LATENCY BENCHMARK")
    print(f"Target: Sub-50ms latency distribution over N={iterations} runs")
    print("=" * 80)

    # 1. Initialize isolated in-memory test database and seed Lisbon dataset
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db: Session = session_factory()

    seed_lisbon_destination(db)
    venues = list(db.query(Venue).all())
    print(f"Loaded {len(venues)} Lisbon catalog venues.")

    # 2. Seed a test trip with 4 participants and interaction histories
    dest = db.query(Destination).filter(Destination.slug == "lisbon").first()
    leader = User(
        email="leader_bench@travelmate.ai",
        display_name="Bench Leader",
        password_hash="pw",
        role=UserRole.PLANNER.value,
        budget_ceiling=100.0,
        dietary_tags=["vegetarian"],
    )
    user2 = User(
        email="user2_bench@travelmate.ai",
        display_name="User Two",
        password_hash="pw",
        role=UserRole.VIEWER.value,
        budget_ceiling=60.0,
    )
    db.add_all([leader, user2])
    db.commit()

    from datetime import date
    trip = Trip(
        name="Benchmark Lisbon Trip",
        destination="Lisbon, Portugal",
        destination_id=dest.id if dest else None,
        leader_user_id=leader.id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 8),
        status=TripStatus.LIVE.value,
        total_budget=800.0,
        max_participants=5,
    )
    db.add(trip)
    db.commit()

    db.add(TripMembership(trip_id=trip.id, user_id=leader.id, room_role=UserRole.LEADER.value))
    db.add(TripMembership(trip_id=trip.id, user_id=user2.id, room_role=UserRole.VIEWER.value))

    # Add realistic interaction history
    for vid in ["v_3391", "v_3392", "v_3394"]:
        db.add(Interaction(user_id=leader.id, destination="Lisbon, Portugal", venue_id=vid, category="dinner", liked=True))
    for vid in ["v_3393", "v_3400"]:
        db.add(Interaction(user_id=user2.id, destination="Lisbon, Portugal", venue_id=vid, category="dinner", liked=True))
    db.commit()

    # 3. Warm-up
    for _ in range(5):
        generate_hybrid_recommendations(db=db, trip=trip, requesting_user=leader, limit=5)

    # 4. Measure Latencies
    latencies_ms = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        resp = generate_hybrid_recommendations(db=db, trip=trip, requesting_user=leader, limit=5)
        t1 = time.perf_counter()
        assert len(resp.recommendations) > 0
        latencies_ms.append((t1 - t0) * 1000.0)

    # 5. Statistics
    latencies_ms.sort()
    mean_val = statistics.mean(latencies_ms)
    median_val = statistics.median(latencies_ms)
    p95_val = latencies_ms[int(iterations * 0.95)]
    p99_val = latencies_ms[int(iterations * 0.99)]
    min_val = min(latencies_ms)
    max_val = max(latencies_ms)

    print("-" * 80)
    print(f"BENCHMARK RESULTS (N={iterations} iterations):")
    print("-" * 80)
    print(f"  Mean Latency:    {mean_val:8.3f} ms")
    print(f"  Median (P50):    {median_val:8.3f} ms")
    print(f"  P95 Latency:     {p95_val:8.3f} ms")
    print(f"  P99 Latency:     {p99_val:8.3f} ms")
    print(f"  Min Latency:     {min_val:8.3f} ms")
    print(f"  Max Latency:     {max_val:8.3f} ms")
    print("-" * 80)

    if p95_val < 50.0:
        print(f"[SUCCESS] Performance Target Met: P95 ({p95_val:.3f} ms) < 50.0 ms SLA threshold.")
    else:
        print(f"[WARNING] Performance Target Not Met: P95 ({p95_val:.3f} ms) >= 50.0 ms.")
    print("=" * 80)


if __name__ == "__main__":
    benchmark_recommendation_latency(100)
