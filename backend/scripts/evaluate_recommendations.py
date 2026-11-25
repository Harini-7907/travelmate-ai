"""Reproducible Milestone 6.2 Offline Recommendation Engine Evaluation Script.

Usage (from backend/):
    python scripts/evaluate_recommendations.py

Evaluates Macro-Average Precision@5 on a controlled, held-out interaction dataset with
strict leakage prevention and baseline comparisons against Content-Only and Collaborative-Only models.
PRD KPI Target: Macro Precision@5 >= 0.60.
"""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.ai_engine.rag.ingestion import seed_lisbon_destination
from app.ai_engine.recommendations.evaluation import (
    evaluate_precision_at_k,
    generate_evaluation_benchmark_dataset,
)
from app.database.base import Base
from app.models.destination import Venue


def run_evaluation() -> None:
    print("=" * 80)
    print("TRAVELMATE AI — HYBRID RECOMMENDATION ENGINE OFFLINE EVALUATION")
    print("PRD Section 6.3 & KPI-08: Precision@5 >= 0.60 on Held-Out Test Set")
    print("=" * 80)
    print("DISCLOSURE: This benchmark uses a controlled, synthetic dataset of 40 travelers")
    print("in 8 parties (480 interactions) to evaluate offline ranking quality independently")
    print("of live user traffic. Held-out positives are determined strictly from independent")
    print("preference vectors, never from model predictions.")
    print("-" * 80)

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
    print(f"Loaded {len(venues)} venues from Lisbon destination catalog.")

    # 2. Generate benchmark dataset
    users, interactions = generate_evaluation_benchmark_dataset(
        catalog_venues=venues, num_parties=8, users_per_party=5, seed=42
    )
    train_count = sum(1 for ix in interactions if ix.is_train)
    test_count = sum(1 for ix in interactions if not ix.is_train)

    train_pct = round(100.0 * train_count / len(interactions))
    test_pct = 100 - train_pct

    print(f"Generated {len(users)} synthetic users across 8 travel parties.")
    print(f"Total interactions: {len(interactions)} ({train_count} train [{train_pct}%], {test_count} held-out test [{test_pct}%]).")
    print(f"Each user has exactly 4 held-out positive test interactions.")
    print(f"Maximum achievable Precision@5: 4/5 = 0.8000.")
    print("-" * 80)

    # 3. Evaluate Models
    print("Evaluating models with strict train/test leakage isolation...")

    # Model 1: Hybrid Model (alpha = 0.60)
    hybrid_res = evaluate_precision_at_k(
        users=users,
        interactions=interactions,
        catalog_venues=venues,
        k=5,
        alpha=0.60,
        model_name="Hybrid Model (alpha=0.60)",
    )

    # Model 2: Content-Only Baseline (alpha = 1.00)
    content_res = evaluate_precision_at_k(
        users=users,
        interactions=interactions,
        catalog_venues=venues,
        k=5,
        alpha=1.00,
        model_name="Content-Only Baseline (alpha=1.00)",
    )

    # Model 3: Collaborative-Only Baseline (alpha = 0.00)
    collab_res = evaluate_precision_at_k(
        users=users,
        interactions=interactions,
        catalog_venues=venues,
        k=5,
        alpha=0.00,
        model_name="Collaborative-Only Baseline (alpha=0.00)",
    )

    # Model 4: Random / Unranked Baseline (100 trials across candidate pool)
    import random
    import statistics
    rng = random.Random(1337)
    test_pos_map = {}
    train_visited_map = {}
    for ix in interactions:
        if not ix.is_train and ix.liked:
            test_pos_map.setdefault(ix.user_id, set()).add(ix.venue_id)
        if ix.is_train:
            train_visited_map.setdefault(ix.user_id, set()).add(ix.venue_id)
    all_vids = [v.external_id or v.id for v in venues]

    trial_means = []
    for _ in range(100):
        trial_scores = []
        for u in users:
            held = test_pos_map.get(u["id"], set())
            visited = train_visited_map.get(u["id"], set())
            unvisited = [vid for vid in all_vids if vid not in visited]
            rng.shuffle(unvisited)
            hits = len(set(unvisited[:5]) & held)
            trial_scores.append(hits / 5.0)
        trial_means.append(statistics.mean(trial_scores))
    random_macro = statistics.mean(trial_means)
    random_sd = statistics.stdev(trial_means)

    # 4. Display Results Table
    print("\nRESULTS SUMMARY (Macro-Average Precision@5 across N=40 users):")
    print("-" * 80)
    header = f"{'Model Architecture':<38} | {'Alpha':<6} | {'Macro P@5':<10} | {'Std Dev':<8} | {'PRD Target':<10} | {'Status'}"
    print(header)
    print("-" * 80)

    models_to_report = [
        (hybrid_res.model_name, "0.60", hybrid_res.macro_precision_at_5, hybrid_res.std_dev_precision_at_5),
        (content_res.model_name, "1.00", content_res.macro_precision_at_5, content_res.std_dev_precision_at_5),
        (collab_res.model_name, "0.00", collab_res.macro_precision_at_5, collab_res.std_dev_precision_at_5),
        ("Random / Unranked Baseline (100 runs)", "N/A", round(random_macro, 4), round(random_sd, 4)),
    ]

    for name, a_val, p5, sd in models_to_report:
        status_str = "PASS (>= 0.60)" if p5 >= 0.60 else "FAIL (< 0.60)"
        if "Baseline" in name or "Random" in name:
            target_str = "N/A (Ref)"
            status_str = "Baseline"
        else:
            target_str = ">= 0.60"
        print(f"{name:<38} | {a_val:<6} | {p5:<10.4f} | {sd:<8.4f} | {target_str:<10} | {status_str}")

    print("-" * 80)
    print(f"Hybrid Model Macro Precision@5: {hybrid_res.macro_precision_at_5:.4f}")
    if hybrid_res.macro_precision_at_5 >= 0.60:
        print("[SUCCESS] PRD KPI-08 Reached: Hybrid Model Precision@5 >= 0.60!")
    else:
        print("[WARNING] PRD KPI-08 Not Reached.")
    print("=" * 80)


if __name__ == "__main__":
    run_evaluation()
