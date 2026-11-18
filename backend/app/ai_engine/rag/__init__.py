"""RAG Ingestion, Lexical Vectorization & Retrieval Module."""

from app.ai_engine.rag.ingestion import (
    CoordinatesSpec,
    DestinationDatasetUploadRequest,
    DestinationDatasetUploadResponse,
    OperatingHoursSpec,
    VenueDatasetEntry,
    ingest_destination_dataset,
    resolve_destinations_data_dir,
    seed_destination_file,
    seed_lisbon_destination,
)
from app.ai_engine.rag.retriever import (
    LexicalHashingVectorizer,
    RetrievalVectorProvider,
    build_venue_document_text,
    compute_lexical_relevance,
    cosine_similarity,
    default_lexical_vectorizer,
    rank_venues_by_lexical_relevance,
)

__all__ = [
    "RetrievalVectorProvider",
    "LexicalHashingVectorizer",
    "default_lexical_vectorizer",
    "build_venue_document_text",
    "cosine_similarity",
    "compute_lexical_relevance",
    "rank_venues_by_lexical_relevance",
    "CoordinatesSpec",
    "OperatingHoursSpec",
    "VenueDatasetEntry",
    "DestinationDatasetUploadRequest",
    "DestinationDatasetUploadResponse",
    "ingest_destination_dataset",
    "resolve_destinations_data_dir",
    "seed_destination_file",
    "seed_lisbon_destination",
]
