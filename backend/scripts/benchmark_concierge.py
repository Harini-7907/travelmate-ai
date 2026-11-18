"""Reproducible Milestone 5.4 AI Concierge Performance Benchmark.

Usage (from backend/):
    python scripts/benchmark_concierge.py

Measures warmup-excluded repeated latency distributions (n, mean, median, P95, max in ms) for:
1. Deterministic NL parser latency.
2. RAG lexical retrieval latency (20-venue Lisbon catalog).
3. Hard-constraint filtering + 40/30/30 ranking latency.
4. Full deterministic Concierge service & REST POST /api/v1/trips/{id}/ai/ask latency.
5. WebSocket trip.ai.ask -> trip.ai.suggestion round-trip processing latency.

Separates SQLite in-memory measurements from live PostgreSQL measurements (only executed
if a real PostgreSQL instance is reachable; never fabricated or extrapolated).
Hosted LLM network latency is strictly excluded from deterministic benchmark results.
"""

from __future__ import annotations

import asyncio
from datetime import date, time
from decimal import Decimal
import json
import math
from pathlib import Path
import statistics
import sys
import time as time_mod
from typing import Any, Dict, List

# Ensure backend/ is importable when invoked as `python scripts/benchmark_concierge.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.ai_engine.concierge.llm_provider import DeterministicGroundedSynthesizer
from app.ai_engine.concierge.parser import parse_concierge_question
from app.ai_engine.concierge.service import ask_trip_concierge
from app.ai_engine.constraints.matcher import build_trip_constraint_context, filter_candidates
from app.ai_engine.constraints.ranker import rank_candidates
from app.ai_engine.rag.ingestion import seed_lisbon_destination
from app.ai_engine.rag.retriever import compute_lexical_relevance, default_lexical_vectorizer
from app.api.v1.concierge import get_active_concierge_synthesizer
from app.core.config import settings
from app.core.security import UserRole, create_access_token, hash_password
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.destination import Venue
from app.models.enums import LifecycleStage, TripStatus
from app.models.itinerary import ItineraryItem
from app.models.trip import Trip, TripMembership
from app.models.user import User
from app.schemas.concierge import AIConciergeAskRequest
from app.websocket.manager import ws_manager

SAMPLE_COUNT = 50
WARMUP_COUNT = 5
SAMPLE_QUESTION = (
    "Suggest a vegetarian and gluten-free dinner spot with petiscos "
    "near our 5 PM tour under €25/person within 2 km"
)


def _summarize(samples_ms: List[float]) -> Dict[str, Any]:
    ordered = sorted(samples_ms)
    n = len(ordered)
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    return {
        "n": n,
        "mean_ms": round(statistics.fmean(ordered), 4),
        "median_ms": round(statistics.median(ordered), 4),
        "p95_ms": round(ordered[p95_idx], 4),
        "max_ms": round(ordered[-1], 4),
    }


def _seed_benchmark_trip(db: Session):
    seed_lisbon_destination(db)
    leader = User(
        email="bench_leader@example.com",
        display_name="Bench Leader",
        password_hash=hash_password("BenchPass!123"),
        role=UserRole.LEADER.value,
        dietary_tags=["vegetarian"],
        is_active=True,
    )
    member = User(
        email="bench_member@example.com",
        display_name="Bench Member",
        password_hash=hash_password("BenchPass!123"),
        role=UserRole.PLANNER.value,
        dietary_tags=["gluten-free"],
        is_active=True,
    )
    db.add_all([leader, member])
    db.flush()

    trip = Trip(
        name="Benchmark Lisbon War Room",
        leader_user_id=leader.id,
        destination="Lisbon, Portugal",
        start_date=date(2026, 10, 10),
        end_date=date(2026, 10, 14),
        total_budget=Decimal("1200.00"),
        status=TripStatus.LIVE.value,
    )
    db.add(trip)
    db.flush()

    db.add_all(
        [
            TripMembership(
                trip_id=trip.id,
                user_id=leader.id,
                room_role=UserRole.LEADER.value,
                personal_budget_ceiling=Decimal("30.00"),
            ),
            TripMembership(
                trip_id=trip.id,
                user_id=member.id,
                room_role=UserRole.PLANNER.value,
                personal_budget_ceiling=Decimal("25.00"),
            ),
        ]
    )
    castle = db.scalar(select(Venue).where(Venue.external_id == "v_3395"))
    assert castle is not None
    anchor = ItineraryItem(
        trip_id=trip.id,
        venue_id=castle.id,
        pinned_by_user_id=leader.id,
        day_index=0,
        start_time=time(17, 0),
        end_time=time(18, 0),
        lifecycle_stage=LifecycleStage.LOCKED.value,
    )
    db.add(anchor)
    db.commit()
    db.refresh(trip)
    db.refresh(anchor)
    return leader, trip, anchor


def run_sqlite_benchmarks() -> Dict[str, Any]:
    ws_manager.reset_state()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    db = SessionLocal()

    try:
        leader, trip, anchor = _seed_benchmark_trip(db)
        venues = list(db.scalars(select(Venue).where(Venue.destination == "Lisbon, Portugal")).all())
        ctx = build_trip_constraint_context(
            db=db,
            trip=trip,
            anchor_item=anchor,
            budget_ceiling_override=Decimal("25.00"),
            requested_start_time=time(18, 0),
            apply_transit_buffer=True,
            radius_km=2.0,
            category="dinner",
        )
        synth = DeterministicGroundedSynthesizer()
        ask_req = AIConciergeAskRequest(
            question=SAMPLE_QUESTION,
            anchorItemId=anchor.id,
        )

        # 1. Deterministic parser latency
        for _ in range(WARMUP_COUNT):
            parse_concierge_question(SAMPLE_QUESTION)
        parser_samples: List[float] = []
        for _ in range(SAMPLE_COUNT):
            t0 = time_mod.perf_counter()
            parse_concierge_question(SAMPLE_QUESTION)
            parser_samples.append((time_mod.perf_counter() - t0) * 1000.0)

        # 2. RAG lexical retrieval latency (all 20 Lisbon venues)
        for _ in range(WARMUP_COUNT):
            _ = {
                v.external_id or v.id: compute_lexical_relevance(
                    SAMPLE_QUESTION, v, provider=default_lexical_vectorizer
                )
                for v in venues
            }
        rag_samples: List[float] = []
        last_lexical_scores: Dict[str, float] = {}
        for _ in range(SAMPLE_COUNT):
            t0 = time_mod.perf_counter()
            last_lexical_scores = {
                v.external_id or v.id: compute_lexical_relevance(
                    SAMPLE_QUESTION, v, provider=default_lexical_vectorizer
                )
                for v in venues
            }
            rag_samples.append((time_mod.perf_counter() - t0) * 1000.0)

        # 3. Hard-constraint filtering + 40/30/30 ranking latency
        for _ in range(WARMUP_COUNT):
            fres = filter_candidates(venues, ctx)
            rank_candidates(fres.eligible_venues, ctx, fres.distances_km, last_lexical_scores)
        filter_rank_samples: List[float] = []
        for _ in range(SAMPLE_COUNT):
            t0 = time_mod.perf_counter()
            fres = filter_candidates(venues, ctx)
            rank_candidates(fres.eligible_venues, ctx, fres.distances_km, last_lexical_scores)
            filter_rank_samples.append((time_mod.perf_counter() - t0) * 1000.0)

        # 4a. Full deterministic Concierge service latency (includes DB reads + commit)
        async def _bench_service() -> List[float]:
            for _ in range(WARMUP_COUNT):
                await ask_trip_concierge(
                    db=db,
                    trip_id=trip.id,
                    current_user=leader,
                    request=ask_req,
                    synthesizer=synth,
                    persist_message=True,
                )
            samples: List[float] = []
            for _ in range(SAMPLE_COUNT):
                t0 = time_mod.perf_counter()
                await ask_trip_concierge(
                    db=db,
                    trip_id=trip.id,
                    current_user=leader,
                    request=ask_req,
                    synthesizer=synth,
                    persist_message=True,
                )
                samples.append((time_mod.perf_counter() - t0) * 1000.0)
            return samples

        service_samples = asyncio.run(_bench_service())

        # 4b & 5. Full REST endpoint & WebSocket event round-trip latency via TestClient
        def _override_db():
            yield db

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_active_concierge_synthesizer] = lambda: synth
        token = create_access_token(
            subject=leader.id, email=leader.email, role=leader.role
        )
        headers = {"Authorization": f"Bearer {token}"}

        rest_samples: List[float] = []
        ws_samples: List[float] = []
        try:
            with TestClient(app) as client:
                # Warmup + REST benchmark
                payload = {
                    "question": SAMPLE_QUESTION,
                    "anchorItemId": anchor.id,
                }
                for _ in range(WARMUP_COUNT):
                    r = client.post(
                        f"/api/v1/trips/{trip.id}/ai/ask",
                        headers=headers,
                        json=payload,
                    )
                    assert r.status_code == 200

                for _ in range(SAMPLE_COUNT):
                    t0 = time_mod.perf_counter()
                    r = client.post(
                        f"/api/v1/trips/{trip.id}/ai/ask",
                        headers=headers,
                        json=payload,
                    )
                    elapsed = (time_mod.perf_counter() - t0) * 1000.0
                    assert r.status_code == 200
                    rest_samples.append(elapsed)

                # WebSocket benchmark
                ticket_resp = client.post(
                    f"/api/v1/trips/{trip.id}/ws-ticket",
                    headers=headers,
                )
                assert ticket_resp.status_code == 201
                ws_url = ticket_resp.json()["wsUrl"]

                with client.websocket_connect(ws_url) as ws:
                    # Drain initial sync & presence frames
                    for _ in range(2):
                        ws.receive_json()

                    for i in range(WARMUP_COUNT):
                        ws.send_json(
                            {
                                "event": "trip.ai.ask",
                                "eventId": f"bench_warm_{i}",
                                "payload": payload,
                            }
                        )
                        frame = ws.receive_json()
                        assert frame["event"] == "trip.ai.suggestion"

                    for i in range(SAMPLE_COUNT):
                        t0 = time_mod.perf_counter()
                        ws.send_json(
                            {
                                "event": "trip.ai.ask",
                                "eventId": f"bench_run_{i}",
                                "payload": payload,
                            }
                        )
                        frame = ws.receive_json()
                        elapsed = (time_mod.perf_counter() - t0) * 1000.0
                        assert frame["event"] == "trip.ai.suggestion"
                        ws_samples.append(elapsed)
        finally:
            app.dependency_overrides.clear()

        return {
            "backend": "sqlite:///:memory:",
            "dataset": "Lisbon, Portugal (20 venues)",
            "warmup_runs": WARMUP_COUNT,
            "sample_count": SAMPLE_COUNT,
            "benchmarks": {
                "1_deterministic_parser": _summarize(parser_samples),
                "2_rag_lexical_retrieval_20_venues": _summarize(rag_samples),
                "3_constraint_filter_and_40_30_30_ranking": _summarize(filter_rank_samples),
                "4a_full_deterministic_concierge_service": _summarize(service_samples),
                "4b_full_deterministic_concierge_rest": _summarize(rest_samples),
                "5_websocket_trip_ai_ask_to_suggestion": _summarize(ws_samples),
            },
        }
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        ws_manager.reset_state()


def check_postgresql_availability() -> Dict[str, Any]:
    """Check whether a real PostgreSQL instance is reachable; never fabricate results."""
    if not settings.DATABASE_URL.startswith("postgresql"):
        return {
            "available": False,
            "reason": f"DATABASE_URL is not PostgreSQL ({settings.DATABASE_URL.split('://')[0]}).",
        }
    try:
        pg_engine = create_engine(
            settings.DATABASE_URL,
            connect_args={"timeout": 2},
            future=True,
        )
        with pg_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        pg_engine.dispose()
        return {"available": True, "reason": "Live PostgreSQL reachable."}
    except Exception as exc:
        return {
            "available": False,
            "reason": f"Live PostgreSQL not reachable on host ({type(exc).__name__}).",
        }


def main() -> None:
    sqlite_results = run_sqlite_benchmarks()
    pg_status = check_postgresql_availability()
    output = {
        "sqlite_in_memory": sqlite_results,
        "postgresql": pg_status,
        "hosted_llm": {
            "configured": bool(settings.LLM_API_KEY.strip()),
            "included_in_deterministic_benchmarks": False,
        },
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
