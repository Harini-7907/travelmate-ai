from abc import ABC, abstractmethod
from collections import Counter
import hashlib
import math
import re
from typing import List, Optional, Sequence, Tuple

from app.core.config import settings
from app.models.destination import Venue

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "around",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "near",
    "of",
    "on",
    "or",
    "our",
    "per",
    "person",
    "spot",
    "suggest",
    "that",
    "the",
    "to",
    "under",
    "with",
}


class RetrievalVectorProvider(ABC):
    """Extensible interface for text vectorization in the RAG retrieval pipeline.

    Allows swapping the default 384-dimensional feature-hashing/TF-IDF lexical
    retrieval baseline with an external dense embedding provider without changing
    downstream ingestion or ranking code.
    """

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Dimensionality of generated vectors."""

    @abstractmethod
    def vectorize_text(self, text: str) -> List[float]:
        """Convert raw text into a fixed-length L2-normalized float vector."""


class LexicalHashingVectorizer(RetrievalVectorProvider):
    """Modular 384-dimensional feature-hashing / sublinear TF-IDF lexical retrieval baseline.

    Note: This is a deterministic lexical/n-gram feature-hashing baseline (not a
    neural semantic embedding model) designed for reproducible local RAG retrieval
    without requiring paid third-party APIs.
    """

    def __init__(self, dimension: int = settings.EMBEDDING_DIMENSION) -> None:
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    @staticmethod
    def tokenize(text: str) -> List[str]:
        tokens = [
            tok
            for tok in TOKEN_PATTERN.findall(text.lower())
            if len(tok) > 1 and tok not in STOP_WORDS
        ]
        # Include adjacent word bigrams to preserve phrase-level lexical overlap
        bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        return tokens + bigrams

    def vectorize_text(self, text: str) -> List[float]:
        vec = [0.0] * self._dimension
        tokens = self.tokenize(text)
        if not tokens:
            return vec

        counts = Counter(tokens)
        for term, freq in counts.items():
            # Sublinear TF weighting: 1 + log(tf)
            tf_weight = 1.0 + math.log(freq)
            # Boost domain-specific bigrams slightly
            if "_" in term:
                tf_weight *= 1.25

            digest = hashlib.sha256(term.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self._dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign * tf_weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [round(v / norm, 6) for v in vec]
        return vec


def build_venue_document_text(venue: Venue) -> str:
    """Assemble the indexable text representation of a Venue for lexical vectorization."""
    tags_text = " ".join(venue.dietary_tags)
    return (
        f"{venue.name} {venue.category} {venue.destination} "
        f"{tags_text} {venue.description}"
    )


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors in [0.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    raw = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, raw))


def compute_lexical_relevance(
    query: str,
    venue: Venue,
    provider: Optional[RetrievalVectorProvider] = None,
) -> float:
    """Compute a combined lexical relevance score in [0.0, 1.0] for a query and venue."""
    vectorizer = provider or default_lexical_vectorizer
    query_vec = vectorizer.vectorize_text(query)
    venue_vec = (
        venue.embedding
        if venue.embedding and len(venue.embedding) == vectorizer.dimension
        else vectorizer.vectorize_text(build_venue_document_text(venue))
    )
    vec_sim = cosine_similarity(query_vec, venue_vec)

    # Direct token overlap ratio for exact keyword hits
    query_tokens = set(LexicalHashingVectorizer.tokenize(query))
    doc_tokens = set(
        LexicalHashingVectorizer.tokenize(build_venue_document_text(venue))
    )
    if not query_tokens:
        overlap_ratio = 0.0
    else:
        overlap_ratio = len(query_tokens & doc_tokens) / len(query_tokens)

    return round(min(1.0, 0.5 * vec_sim + 0.5 * overlap_ratio), 4)


def rank_venues_by_lexical_relevance(
    query: str,
    venues: Sequence[Venue],
    provider: Optional[RetrievalVectorProvider] = None,
) -> List[Tuple[Venue, float]]:
    """Return candidate venues paired with their lexical relevance score, sorted descending."""
    scored = [
        (venue, compute_lexical_relevance(query, venue, provider=provider))
        for venue in venues
    ]
    scored.sort(key=lambda item: (item[1], item[0].rating), reverse=True)
    return scored


default_lexical_vectorizer = LexicalHashingVectorizer()
