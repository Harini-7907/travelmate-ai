# System Architecture — TravelMate AI

> Architectural blueprint for **TravelMate AI (Airbnb AI Trip War Room)** — Track A (Full-Stack), Option C (Python FastAPI + Native WebSockets + React + TypeScript + PostgreSQL/PostGIS/`pgvector` + Redis).

---

## 1. High-Level Five-Layer Architecture (PRD Section 7.1)

```mermaid
flowchart TB
    subgraph ClientLayer["1. CLIENT LAYER (React 18 + TypeScript + Vite + Tailwind CSS)"]
        Canvas["Day-by-Day Itinerary Canvas<br/>(Pin / Move / Vote / Lock + Optimistic UI)"]
        BudgetUI["Live Budget Summary Panel<br/>(Even & Weighted Splits + Headroom)"]
        ChatAI["Group Chat & AI Concierge Q&A Panel<br/>(Grounded Citations & Conflict Alerts)"]
        DashUI["Personal Dashboard, Recommendation Rail<br/>& Admin Dataset Upload"]
    end

    subgraph GatewayLayer["2. APPLICATION API & REAL-TIME SYNC LAYER (FastAPI)"]
        REST["REST API Layer (/api/v1)<br/>Auth, RBAC, Trips, Catalog, Analytics, Admin"]
        WSGateway["Board Sync Gateway (/ws/trips/{tripId})<br/>Room ConnectionManager, Presence, State Machine, Fan-Out"]
    end

    subgraph AIEngineLayer["3. AI CONCIERGE & LOGISTICS ENGINE (Modular Service Layer)"]
        Ingestion["Metadata & RAG Ingestion<br/>(JSON/YAML + Embeddings)"]
        ConstraintMatcher["Deterministic Hard-Constraint Matcher<br/>(Budget Ceiling, Dietary Superset, Hours + Buffer, 2km PostGIS Radius)"]
        Ranker["Weighted Candidate Ranker<br/>(40% Proximity | 30% Rating | 30% Budget Headroom)"]
        RAGConcierge["Grounded RAG Generator<br/>(Strict Citations, Zero Hallucination)"]
        ConflictDetector["Async Conflict Detector<br/>(Schedule Overlaps & Budget Breaches < 1s)"]
        RecEngine["Hybrid Recommendation Engine<br/>(Content Similarity + Co-Traveler Collaborative Filtering)"]
    end

    subgraph DomainLayer["4. CORE DOMAIN SERVICES"]
        BudgetEngine["Budget-Balancing Engine<br/>(100% Exact Decimal Splits)"]
        VoteEngine["Contested-Slot Vote Tally Service"]
        AnalyticsSvc["Session Analytics & Event Reconciliation"]
    end

    subgraph PersistenceLayer["5. PERSISTENCE & CACHE LAYER"]
        PG[("PostgreSQL 16<br/>+ PostGIS + pgvector")]
        RedisCache[("Redis 7<br/>Room State Cache & Pub/Sub")]
        DatasetStore[("Local Destination Datasets<br/>data/destinations/*.json")]
    end

    Canvas & BudgetUI & ChatAI & DashUI -- "HTTPS REST (JSON + JWT)" --> REST
    Canvas & BudgetUI & ChatAI -- "WebSocket Envelope (JWT Handshake)" --> WSGateway

    REST --> ConstraintMatcher & RAGConcierge & RecEngine & BudgetEngine & AnalyticsSvc & Ingestion
    WSGateway --> ConflictDetector & VoteEngine & BudgetEngine & RAGConcierge

    ConstraintMatcher --> Ranker --> RAGConcierge
    Ingestion --> DatasetStore & PG
    REST & WSGateway & AIEngineLayer & DomainLayer --> PG
    WSGateway & BudgetEngine --> RedisCache
```

---

## 2. Key Architectural Decisions & Design Patterns

### 2.1 Logical Separation of Board Sync Gateway and AI Concierge Engine
Per **PRD Section 9.3 & 9.4**, the **Board Sync Gateway** (`app/websocket/`) and the **AI Concierge Engine** (`app/ai_engine/`) are implemented as strictly decoupled modules with explicit function boundaries:
- `filter_candidates()` (`app/ai_engine/constraints/`)
- `rank_candidates()` (`app/ai_engine/constraints/`)
- `generate_answer()` (`app/ai_engine/concierge/`)
- `detect_conflicts()` (`app/ai_engine/conflict_detection/`)
- `resolve_vote()` (`app/services/`)

This separation guarantees that:
1. High-frequency WebSocket pin/move/vote events (`< 100ms` drift budget) are never blocked by AI inference or schedule evaluation.
2. Every constraint-matching and conflict-detection rule can be unit-tested deterministically without spinning up WebSocket connections.

### 2.2 Two-Stage Deterministic Constraint + RAG Pipeline
To guarantee the **100% Constraint Match Validity KPI** (`PRD Section 1.3 & 6.2`), the AI Concierge **never** relies on an LLM alone to enforce numeric or categorical rules:
1. **Stage 1 — Deterministic Hard Filter (Code + SQL/PostGIS)**:
   - Filters destination venues by `price_per_person <= budget_ceiling`.
   - Filters by strict dietary superset (`venue.dietary_tags >= group_required_tags`).
   - Filters by operating window (`hours_open <= slot_start - 30min_buffer` and `hours_close >= slot_end`).
   - Filters by PostGIS geospatial distance (`distance(venue, anchor_event) <= radius_km`, default `2.0 km`).
2. **Stage 2 — Deterministic 40/30/30 Ranking**:
   - Ranks surviving venues using `0.40 * proximity_score + 0.30 * rating_score + 0.30 * budget_headroom_score`.
3. **Stage 3 — Grounded RAG Generation**:
   - Passes **only** the verified, ranked candidate records (and transit/weather context retrieved via `pgvector`) into the synthesis prompt, attaching explicit `suggestedVenueId` and `sourceEvents` citations (`["venue_3391"]`). If zero candidates survive Stage 1, the engine immediately returns a polite, grounded explanation without calling the generator or inventing a venue.

### 2.3 Lock-Free Optimistic Concurrency & In-Memory Room State
- Each active Trip Room maintains its authoritative board state in memory (backed by Redis write-through caching) and uses an incrementing `position_version` integer on every `ItineraryItem`.
- Concurrent moves to the same item with a stale `position_version` fail immediately and return the current server state plus a `trip.board.conflict` (`versionConflict`) notification to the losing client.

### 2.4 Non-Blocking Async Conflict Detection
When an item is pinned or moved on the canvas, the WebSocket gateway broadcasts `trip.board.update` immediately (`< 100ms`) and schedules `detect_conflicts(trip_id)` as an asynchronous background task, emitting `trip.board.conflict` (`overlap` or `budgetBreach`) within `< 1 second`.

---

## 3. Monorepo Directory Structure

```text
travelmate-ai/
├── backend/
│   ├── alembic/                    # Database migrations
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/                 # Versioned REST routers (health, auth, trips, venues, ai, admin)
│   │   ├── core/                   # Config, JWT/RBAC security, structured logging, exceptions
│   │   ├── database/               # SQLAlchemy engine, session factory, declarative Base
│   │   ├── models/                 # SQLAlchemy ORM models (User, Trip, VenueMetadata, etc.)
│   │   ├── schemas/                # Pydantic v2 request/response & WebSocket schemas
│   │   ├── services/               # Trip, BoardStateMachine, Budget, Vote, Analytics services
│   │   ├── websocket/              # Native FastAPI WebSocket ConnectionManager & event gateway
│   │   ├── ai_engine/
│   │   │   ├── rag/                # Dataset ingestion, embeddings, pgvector retrieval
│   │   │   ├── concierge/          # Grounded Q&A synthesis & citation formatter
│   │   │   ├── constraints/        # Hard constraint matcher & 40/30/30 candidate ranker
│   │   │   ├── conflict_detection/ # Real-time schedule overlap & budget breach detector
│   │   │   └── recommendations/    # Hybrid content + collaborative filtering engine
│   │   ├── utils/                  # Geo distance, Decimal rounding, time window helpers
│   │   └── main.py                 # FastAPI application entry point & lifespan hooks
│   ├── tests/                      # Pytest suite (health, unit, integration, performance)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/             # Reusable travel-tech UI components (Navbar, Cards, Panels)
│   │   ├── context/                # Auth & RBAC state management
│   │   ├── layouts/                # Responsive War Room & Dashboard layouts
│   │   ├── pages/                  # Landing/Dashboard, Trip War Room, Admin Dataset views
│   │   ├── services/               # Axios/Fetch REST API client & WebSocket client service
│   │   ├── types/                  # TypeScript interfaces matching backend schemas
│   │   ├── App.tsx                 # Application router
│   │   └── main.tsx                # React entry point
│   ├── Dockerfile
│   ├── index.html
│   ├── package.json
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── vite.config.ts
├── data/
│   └── destinations/               # Local JSON venue/lodging/transit/weather datasets
├── docs/
│   ├── reference/                  # Authoritative Airbnb PRD specification
│   ├── REQUIREMENTS_ANALYSIS.md
│   ├── IMPLEMENTATION_ROADMAP.md
│   ├── DATABASE_DESIGN.md
│   ├── API_SPECIFICATION.md
│   └── ARCHITECTURE.md
├── docker-compose.yml              # PostgreSQL (PostGIS + pgvector) + Redis + Backend + Frontend
├── .env.example                    # Placeholder environment variables (zero secrets)
├── .gitignore
└── README.md
```
