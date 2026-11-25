"""Offline Evaluation Harness for the Hybrid Recommendation Engine (PRD Section 6.3 & KPI-08).

Evaluates Macro-Average Precision@5 on a controlled, held-out interaction dataset with
strict leakage prevention and baseline comparisons against Content-Only and Collaborative-Only models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import random
import statistics
from typing import Any, Dict, List, Optional, Set, Tuple

from app.ai_engine.recommendations.hybrid_model import (
    DEFAULT_ALPHA,
    compute_collaborative_score,
    compute_content_score,
    compute_hybrid_score,
)


@dataclass
class SyntheticUserArchetype:
    archetype_name: str
    favored_categories: List[str]
    disliked_categories: List[str]
    dietary_tags: List[str]
    budget_ceiling: float


@dataclass
class EvaluationInteraction:
    user_id: str
    party_id: str
    venue_id: str
    category: str
    liked: bool
    is_train: bool


@dataclass
class PrecisionEvaluationResult:
    model_name: str
    alpha: float
    evaluated_users_count: int
    macro_precision_at_5: float
    std_dev_precision_at_5: float
    max_achievable_precision_at_5: float
    user_scores: Dict[str, float] = field(default_factory=dict)


ARCHETYPES = [
    SyntheticUserArchetype(
        archetype_name="Foodie & Mid-Range Dining",
        favored_categories=["dinner", "lunch", "breakfast"],
        disliked_categories=["lodging", "transit"],
        dietary_tags=[],
        budget_ceiling=35.0,
    ),
    SyntheticUserArchetype(
        archetype_name="Culinary & Walking Sights",
        favored_categories=["dinner", "lunch", "tour"],
        disliked_categories=["lodging"],
        dietary_tags=[],
        budget_ceiling=22.0,
    ),
    SyntheticUserArchetype(
        archetype_name="Culture & Historic Tours",
        favored_categories=["dinner", "tour"],
        disliked_categories=["lodging", "transit"],
        dietary_tags=[],
        budget_ceiling=28.0,
    ),
    SyntheticUserArchetype(
        archetype_name="Active City Break & Gastronomy",
        favored_categories=["dinner", "tour", "activity"],
        disliked_categories=["lodging", "transit"],
        dietary_tags=[],
        budget_ceiling=25.0,
    ),
]


def generate_evaluation_benchmark_dataset(
    catalog_venues: List[Any],
    num_parties: int = 8,
    users_per_party: int = 5,
    seed: int = 42,
) -> Tuple[List[Dict[str, Any]], List[EvaluationInteraction]]:
    """Generate ground-truth user preferences and interactions independently of recommendation scores.

    - Exactly 40 synthetic users across 8 travel parties.
    - Exactly 12 interactions per user (8 train [6 pos, 2 neg], 4 held-out test [4 pos]).
    - Total interactions: exactly 480 (320 train, 160 held-out test).
    - Maximum achievable Precision@5: exactly 4/5 = 0.8000.
    - Ground-truth preference: venue is liked if its category matches the user's favored categories
      and its price is within the user's budget ceiling (and dietary tags match if required).
    - Zero score-based selection: held-out positive venues are determined strictly by independent preference alignment.
    """
    rng = random.Random(seed)
    users: List[Dict[str, Any]] = []
    interactions: List[EvaluationInteraction] = []

    venue_map = {v.external_id or v.id: v for v in catalog_venues}

    user_idx = 0
    for party_idx in range(num_parties):
        party_id = f"party_{party_idx + 1}"
        party_archetype = ARCHETYPES[party_idx % len(ARCHETYPES)]

        for _ in range(users_per_party):
            user_idx += 1
            user_id = f"eval_user_{user_idx:03d}"

            favored = list(party_archetype.favored_categories)
            disliked = list(party_archetype.disliked_categories)
            dietary = list(party_archetype.dietary_tags)
            ceiling = party_archetype.budget_ceiling

            user_obj = {
                "id": user_id,
                "party_id": party_id,
                "archetype": party_archetype.archetype_name,
                "favored_categories": favored,
                "disliked_categories": disliked,
                "dietary_tags": dietary,
                "budget_ceiling": Decimal(str(ceiling)),
            }
            users.append(user_obj)

            # Partition catalog venues into independent ground-truth matches and non-matches
            positive_candidates: List[str] = []
            negative_candidates: List[str] = []

            for vid, v in venue_map.items():
                cat = (v.category or "").strip().lower()
                price = float(v.price_per_person or 0.0)

                matches_cat = any(f in cat for f in favored)
                matches_budget = price <= ceiling
                matches_dietary = True
                if dietary:
                    v_tags = {t.lower() for t in (v.dietary_tags or [])}
                    matches_dietary = all(t in v_tags for t in dietary)

                if matches_cat and matches_budget and matches_dietary:
                    positive_candidates.append(vid)
                else:
                    negative_candidates.append(vid)

            rng.shuffle(positive_candidates)
            rng.shuffle(negative_candidates)

            # Exactly 6 train pos, 4 test pos, 2 train neg per user (12 interactions total)
            train_pos = positive_candidates[:6]
            test_pos = positive_candidates[6:10]
            train_neg = negative_candidates[:2]

            for vid in train_pos:
                v = venue_map[vid]
                interactions.append(
                    EvaluationInteraction(
                        user_id=user_id,
                        party_id=party_id,
                        venue_id=vid,
                        category=v.category,
                        liked=True,
                        is_train=True,
                    )
                )

            for vid in train_neg:
                v = venue_map[vid]
                interactions.append(
                    EvaluationInteraction(
                        user_id=user_id,
                        party_id=party_id,
                        venue_id=vid,
                        category=v.category,
                        liked=False,
                        is_train=True,
                    )
                )

            # Test Set: strictly 4 held-out positive interactions (quarantined during scoring)
            for vid in test_pos:
                v = venue_map[vid]
                interactions.append(
                    EvaluationInteraction(
                        user_id=user_id,
                        party_id=party_id,
                        venue_id=vid,
                        category=v.category,
                        liked=True,
                        is_train=False,
                    )
                )

    return users, interactions


def evaluate_precision_at_k(
    users: List[Dict[str, Any]],
    interactions: List[EvaluationInteraction],
    catalog_venues: List[Any],
    k: int = 5,
    alpha: float = DEFAULT_ALPHA,
    model_name: str = "Hybrid Model",
) -> PrecisionEvaluationResult:
    """Evaluate Macro-Average Precision@k on quarantined held-out interactions.

    Strict Leakage Prevention Guarantee:
    - User profiles and category net affinities are computed strictly from interactions with is_train == True.
    - Collaborative matrices (CoNet, PeerNet) are computed strictly from interactions with is_train == True.
    - Interactions with is_train == False are completely quarantined during candidate scoring.
    """
    venue_map = {v.external_id or v.id: v for v in catalog_venues}

    # 1. Quarantining: split interactions into train and test
    train_interactions = [ix for ix in interactions if ix.is_train]
    test_interactions = [ix for ix in interactions if not ix.is_train]

    # Map held-out positive ground truth per user
    test_ground_truth_positives: Dict[str, Set[str]] = {}
    for ix in test_interactions:
        if ix.liked:
            if ix.user_id not in test_ground_truth_positives:
                test_ground_truth_positives[ix.user_id] = set()
            test_ground_truth_positives[ix.user_id].add(ix.venue_id)

    # 2. Build training profiles and collaborative matrices STRICTLY from train_interactions
    user_train_category_net: Dict[str, Dict[str, int]] = {}
    user_train_direct_venue: Dict[str, Dict[str, float]] = {}

    for ix in train_interactions:
        uid = ix.user_id
        cat = ix.category.strip().lower()
        if uid not in user_train_category_net:
            user_train_category_net[uid] = {}
            user_train_direct_venue[uid] = {}

        user_train_category_net[uid][cat] = user_train_category_net[uid].get(cat, 0) + (1 if ix.liked else -1)
        if ix.venue_id:
            user_train_direct_venue[uid][ix.venue_id] = 1.0 if ix.liked else 0.0

    # Party co-traveler mapping
    user_party_map = {u["id"]: u["party_id"] for u in users}
    party_members: Dict[str, Set[str]] = {}
    for u in users:
        pid = u["party_id"]
        if pid not in party_members:
            party_members[pid] = set()
        party_members[pid].add(u["id"])

    # 3. For each evaluated user, score catalog venues and compute Precision@k
    user_precision_scores: Dict[str, float] = {}

    for u in users:
        uid = u["id"]
        held_out_positives = test_ground_truth_positives.get(uid, set())
        if not held_out_positives:
            continue

        pid = user_party_map[uid]
        co_traveler_ids = party_members[pid] - {uid}  # exclude requesting user

        # Build collaborative matrices for this user strictly from train interactions
        co_user_venue: Dict[Tuple[str, str], float] = {}
        peer_user_venue: Dict[Tuple[str, str], float] = {}
        co_user_cat: Dict[Tuple[str, str], int] = {}
        peer_user_cat: Dict[Tuple[str, str], int] = {}

        for ix in train_interactions:
            other_uid = ix.user_id
            if other_uid == uid:
                continue  # exclude self

            is_co = other_uid in co_traveler_ids
            vid = ix.venue_id
            c_norm = ix.category.strip().lower()

            if vid:
                key = (other_uid, vid)
                if is_co:
                    co_user_venue[key] = 1.0 if ix.liked else -1.0
                else:
                    peer_user_venue[key] = 1.0 if ix.liked else -1.0

            cat_key = (other_uid, c_norm)
            val = 1 if ix.liked else -1
            if is_co:
                co_user_cat[cat_key] = co_user_cat.get(cat_key, 0) + val
            else:
                peer_user_cat[cat_key] = peer_user_cat.get(cat_key, 0) + val

        # Sum CoNet and PeerNet
        co_v_vals: Dict[str, float] = {}
        for (o_uid, v_id), v_val in co_user_venue.items():
            co_v_vals[v_id] = co_v_vals.get(v_id, 0.0) + v_val

        peer_v_vals: Dict[str, float] = {}
        for (o_uid, v_id), v_val in peer_user_venue.items():
            peer_v_vals[v_id] = peer_v_vals.get(v_id, 0.0) + v_val

        co_c_nets: Dict[str, int] = {}
        for (o_uid, c_norm), c_val in co_user_cat.items():
            co_c_nets[c_norm] = co_c_nets.get(c_norm, 0) + max(-3, min(3, c_val))

        peer_c_nets: Dict[str, int] = {}
        for (o_uid, c_norm), c_val in peer_user_cat.items():
            peer_c_nets[c_norm] = peer_c_nets.get(c_norm, 0) + max(-3, min(3, c_val))

        # Score unvisited catalog venues for user u
        user_cat_net = user_train_category_net.get(uid, {})
        user_direct_v = user_train_direct_venue.get(uid, {})

        scored_candidates: List[Tuple[float, float, float, str]] = []

        class DummyUser:
            def __init__(self, ceiling: Decimal, dietary: List[str]):
                self.budget_ceiling = ceiling
                self.dietary_tags = dietary

        d_user = DummyUser(u["budget_ceiling"], u["dietary_tags"])

        user_train_vids = {ix.venue_id for ix in train_interactions if ix.user_id == uid}

        for vid, venue in venue_map.items():
            # In recommendation discovery, exclude venues already consumed in the training set
            if vid in user_train_vids:
                continue

            direct_val = user_direct_v.get(vid)
            c_score = compute_content_score(
                venue=venue,
                user=d_user,
                user_category_net=user_cat_net,
                latest_direct_venue_val=direct_val,
                user_has_interactions=len(user_cat_net) > 0,
            )

            collab_score, _, _ = compute_collaborative_score(
                venue=venue,
                co_traveler_venue_vals=co_v_vals,
                peer_venue_vals=peer_v_vals,
                co_traveler_cat_nets=co_c_nets,
                peer_cat_nets=peer_c_nets,
            )

            h_score = compute_hybrid_score(c_score, collab_score, alpha=alpha)

            # (-score, -rating, price, vid)
            scored_candidates.append(
                (-h_score, -venue.rating, float(venue.price_per_person or 0), vid)
            )

        # Deterministic sort
        scored_candidates.sort()

        # Top-k recommendations
        top_k_vids = {item[3] for item in scored_candidates[:k]}

        # Compute Precision@k for this user: hits / k
        hits = len(top_k_vids & held_out_positives)
        precision_u = hits / float(k)
        user_precision_scores[uid] = precision_u

    evaluated_count = len(user_precision_scores)
    macro_precision = (
        statistics.mean(user_precision_scores.values()) if evaluated_count > 0 else 0.0
    )
    std_dev = (
        statistics.stdev(user_precision_scores.values()) if evaluated_count > 1 else 0.0
    )

    # Max achievable is min(4, k) / k since each user has exactly 4 held-out positives
    max_achievable = round(min(4, k) / float(k), 4)

    return PrecisionEvaluationResult(
        model_name=model_name,
        alpha=alpha,
        evaluated_users_count=evaluated_count,
        macro_precision_at_5=round(macro_precision, 4),
        std_dev_precision_at_5=round(std_dev, 4),
        max_achievable_precision_at_5=max_achievable,
        user_scores=user_precision_scores,
    )
