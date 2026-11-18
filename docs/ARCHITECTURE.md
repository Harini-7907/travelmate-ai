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

### 2.2 Seven-Step Grounded AI Concierge Pipeline (`app/ai_engine/concierge/`)
To guarantee the **100% Constraint Match Validity KPI** (`PRD Section 1.3 & 6.2`), the AI Concierge strictly separates deterministic parsing, retrieval, hard-constraint filtering, weighted ranking, and optional LLM synthesis inside a single shared orchestrator (`ask_trip_concierge()` in `app/ai_engine/concierge/service.py`). **Neither lexical retrieval nor an LLM can ever override hard constraints or decide venue eligibility.**

```mermaid
flowchart LR
    Q["1. Auth, Anti-Spoofing & Trip Context"] --> P["2. Deterministic NL Parser (EUR-Only)"]
    P --> A["3. Trip-Scoped Anchor Resolution"]
    A --> R["4. RAG Lexical Retrieval (384-dim Baseline)"]
    R --> F["5. Hard-Constraint Filter (Budget, Dietary, Hours, Geo)"]
    F --> K["6. 40/30/30 Deterministic Ranker"]
    K --> S["7. Grounded Synthesis + Structured ID Guard -> DB Commit -> Broadcast"]
```

1. **Step 1 — Authorization, Anti-Spoofing & Trip Context**:
   - Enforces Trip Room membership (`verify_trip_room_access(..., UserRole.VIEWER)`) on every REST and WebSocket call.
   - Derives user and trip identity exclusively from the verified JWT / authenticated socket; rejects payload `userId` or `tripId` overrides with `403 USER_IDENTITY_MISMATCH` / `TRIP_IDENTITY_MISMATCH`.
2. **Step 2 — Deterministic NL Preference Parser & EUR-Only Currency Safety (`parser.py`)**:
   - Deterministically extracts explicit category, EUR budget ceiling (`Decimal` with `ROUND_HALF_UP`), dietary tags, explicit clock windows, proximity radius, and anchor references (`near our 5 PM tour`) without inventing missing values.
   - Distinguishes explicitly parsed fields (`explicitFields`) from defaults (`currencyExplicitlySpecified`).
   - Preserves the dataset's `EUR` currency strictly: foreign currencies (`USD`/`$`, `INR`/`₹`/`Rs.`, `GBP`/`£`, `JPY`/`¥`, `CAD`, `AUD`, `CHF`) are **never** silently treated as `EUR`; they return `needsClarification: true` (or `422` on explicit request `currency`) explaining the EUR-only limitation. Vague prompts (`"help"`, `"any ideas?"`) also return a clarification response instead of guessing.
3. **Step 3 — Cross-Trip-Isolated Anchor Resolution**:
   - Explicit `anchorItemId` is queried with `ItineraryItem.id == anchor_item_id AND ItineraryItem.trip_id == trip_id`; items from another trip return `404 ANCHOR_ITEM_NOT_FOUND` with zero coordinate/schedule leakage.
   - Natural-language anchor cues (`near our 5 PM tour`) match strictly against the current trip's pinned `ItineraryItem`s.
4. **Step 4 — Lexical RAG Retrieval Baseline (`app/ai_engine/rag/retriever.py`)**:
   - Computes lexical relevance scores in `[0.0, 1.0]` over the destination catalog (`Lisbon, Portugal`, 20 venues) using the modular 384-dimensional feature-hashing/TF-IDF vectorizer (`LexicalHashingVectorizer`, implementing `RetrievalVectorProvider`). This is an explicit lexical baseline designed for drop-in replacement by future neural embedding providers.
5. **Step 5 — Deterministic Hard-Constraint Filter (`app/ai_engine/constraints/matcher.py`)**:
   - Aggregates constraints across **all** active trip members (`TripMembership` + `User`) and request/parsed overrides using exact `Decimal` monetary comparisons, recording structured `RejectionReasonDetail` objects (`code`, `constraint`, `message`, `actual`, `required`) for every excluded venue:
     - **Category (`CATEGORY_MISMATCH`)**: Matches requested category when specified.
     - **Budget (`BUDGET_CEILING_EXCEEDED`, `MISSING_VENUE_PRICE`)**: Enforces `venue.price_per_person <= min(explicit_override, participant_ceilings, group_per_person_ceiling)` in `EUR` (`Decimal`), computing `group_per_person_ceiling = trip.total_budget / member_count` so a tight group budget is never masked by `User.budget_ceiling`'s default `€500.00`.
     - **Dietary Compatibility (`MISSING_DIETARY_TAGS`)**: Requires `required_group_tags.issubset(venue.dietary_tags)` across every active member. Zero-tag venues are automatically disqualified whenever any participant has a dietary restriction.
     - **Operating Hours (`OUTSIDE_OPERATING_HOURS`, `MISSING_OPERATING_HOURS`)**: Verifies `[requested_start - transit_buffer, requested_end + transit_buffer]` fits within `[hours_open, hours_close]`, including overnight windows (`hours_close <= hours_open`).
     - **Geographic Proximity (`OUTSIDE_PROXIMITY_RADIUS`, `MISSING_VENUE_COORDINATES`, `MISSING_ANCHOR_COORDINATES`)**: Computes Haversine distance from anchor coordinates and requires `distance_km <= radius_km` (default `2.0 km`).
6. **Step 6 — Deterministic 40/30/30 Weighted Ranking (`app/ai_engine/constraints/ranker.py`)**:
   - Scores **only** eligible venues that passed Step 5 using the exact PRD formula:
     $$\text{Score} = 0.40 \times S_{\text{proximity}} + 0.30 \times S_{\text{rating}} + 0.30 \times S_{\text{headroom}}$$
   - Component scores are normalized to `[0.0, 1.0]`:
     - $S_{\text{proximity}} = \text{clamp}(1.0 - d_{\text{km}} / R_{\text{km}}, 0, 1)$ (or $1.0$ if unanchored; $0.0$ if coordinates are missing).
     - $S_{\text{rating}} = \text{clamp}(\text{rating} / 5.0, 0, 1)$ ($0.0$ if rating is missing).
     - $S_{\text{headroom}} = \text{clamp}((\text{ceiling} - \text{price}) / \text{ceiling}, 0, 1)$ ($0.0$ if ceiling is zero or missing).
   - **Deterministic Tie-Breaking**: Higher `final_score`, higher `proximity_score`, higher `rating_score`, higher `budget_headroom_score`, lower `price_per_person`, higher `lexical_relevance`, and ascending `venueId`.
7. **Step 7 — Optional LLM Provider, Structured Hallucination Validation & Persistence-Before-Broadcast (`llm_provider.py`, `service.py`)**:
   - **Zero-Result Short-Circuit**: When 0 venues survive Step 5, returns a clear deterministic explanation summarizing active constraints and exclusion counts without calling an LLM.
   - **Optional Hosted LLM & Deterministic Fallback**: `LLM_API_KEY` is strictly optional and environment-driven (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL_NAME`, `LLM_TIMEOUT_SECONDS`). When unset—or on timeout, HTTP error, non-2xx status, or malformed JSON—the service automatically uses `DeterministicGroundedSynthesizer` (`fallbackUsed: true`) with secret redaction ensuring `LLM_API_KEY` and `Bearer` headers never appear in logs or responses.
   - **Multi-Layer Structured Hallucination Guard (`validate_structured_llm_output()`)**:
     - The LLM receives *only* post-constraint `eligibleCandidates` (never rejected venues) and must output strict JSON: `{"answer", "suggestedVenueId", "recommendedVenueIds"}`.
     - **Primary Guard**: Validates every ID in `recommendedVenueIds` and `suggestedVenueId` against the deterministic `eligible_candidates` set—immediately rejecting unknown, fabricated, duplicate, or rejected venue IDs.
     - **Secondary Prose Guard**: Scans `answer` for unapproved `v_*` / `venue_*` tokens, rejected catalog venue names, missing grounding mentions, and fabricated proper-noun venue names in bold or recommendation clauses.
     - **Service-Layer Eligibility Invariant**: Even if a custom synthesizer returns unapproved IDs, `ask_trip_concierge()` discards it and falls back to deterministic synthesis, always preserving exact 40/30/30 ordering for `recommendations` and `sources`.
   - **Shared REST & WebSocket Persistence-Before-Broadcast**: Both `POST /api/v1/trips/{trip_id}/ai/ask` and WebSocket `trip.ai.ask` call `ask_trip_concierge()`, which commits a `ChatMessage(msg_type="ai_answer", metadata={suggestedVenueId, recommendedVenueIds, sourceEvents, constraintsApplied, rejectedCount, providerUsed, fallbackUsed, latencyMs, ...})` **before** `ws_manager.broadcast_to_room(..., "trip.ai.suggestion", ...)` executes. WebSocket AI requests execute inside tracked per-connection `asyncio.Task`s so slow LLM I/O never blocks unrelated room events, and pending tasks are cancelled cleanly on socket disconnect.

### 2.3 Lock-Free Optimistic Concurrency, In-Memory Room State & Future Redis Pub/Sub Scaling
- Each active Trip Room maintains its authoritative board, chat, AI answer, and conflict state in PostgreSQL (with `ConnectionManager` tracking monotonic room event `sequence` numbers, per-room `eventId`/`clientRequestId` deduplication, and a bounded recent-event buffer) and uses an incrementing `position_version` integer on every `ItineraryItem`.
- Concurrent moves or edits to the same item with a stale `expectedVersion` fail immediately (`409 STALE_ITEM_VERSION` on REST or `trip.board.conflict` with `conflictType="versionConflict"` over WebSockets), returning `currentVersion` and the authoritative `currentItem` state so the losing client reconciles deterministically.
- **Current Single-Node Limitation & Future Redis Pub/Sub Requirement**: `ConnectionManager` currently stores active WebSocket room sockets, single-use WS tickets, presence maps, monotonic event sequences, and request deduplication sets in process memory. This supports single-worker deployments cleanly, but horizontal scaling across multiple FastAPI workers/pods requires replacing in-memory room state with **Redis Pub/Sub** (cross-worker fan-out), Redis TTL keys (shared single-use tickets and bounded request deduplication), and Redis-backed sequence counters.

### 2.5 WebSocket Ticket Handshake, Multi-Tab Presence & Reconnection Protocol
1. **Single-Use Ticket Authentication**: Clients call `POST /api/v1/trips/{trip_id}/ws-ticket` with their `Bearer` access token to obtain a 60-second single-use ticket (`wst_...`) and connect to `/api/v1/ws/trips/{trip_id}?ticket=wst_...` without exposing long-lived JWTs in URLs or server logs.
2. **Multi-Session Presence Tracking**: `ConnectionManager` tracks active sockets per `(trip_id, user_id)`. Opening multiple browser tabs for the same user increments their `connectionCount`; closing one tab while another remains open does **not** mark the user offline. Only when a user's last socket disconnects does the server emit `trip.presence.update` (`action="disconnected"`, and if the user is the Trip Leader, transitions `trip.status = "leader_disconnected"`).
3. **Sequence-Based Reconnection Recovery**: Every committed broadcast event increments the room's monotonic `sequence` counter. Reconnecting clients pass `?lastSequence=N` (or send `trip.sync.request`) and receive `trip.sync.state` containing the full current board, recent chat history, live presence roster, and all `missedEvents` with `sequence > N`.

### 2.6 Contested-Slot Voting State Machine
- **Drafting (`drafting`)**: Freely movable and editable by `planner`/`leader` (with `expectedVersion` check).
- **Voting (`voting`)**: Opened by `leader` via `trip.vote.open`. Direct edits/moves/deletions are blocked (`409 ITEM_IN_VOTING`). Eligible members (`planner`/`leader`) cast at most one vote (`ItemVote` composite primary key `(itinerary_item_id, user_id)` prevents duplicate votes with `409 DUPLICATE_VOTE`).
- **Locked (`locked`)**: Resolved by `leader` via `trip.vote.resolve` (or direct lock via `POST /lock`). Applies the winning candidate venue to `item.venue_id`, increments `position_version`, blocks further votes (`409 VOTE_ALREADY_RESOLVED`), and prevents non-leader edits (`409 ITEM_LOCKED`).

### 2.4 Proactive Conflict Detection, Deduplication & Exact Decimal Budget Balancing
- **Exact `Decimal` Budget Allocation (`app/services/budget_service.py`)**:
  - **Even Split**: Converts total cost to integer cents (`ROUND_HALF_UP`), divides via `divmod(total_cents, N)`, and assigns `+1` cent remainders deterministically to the first `remainder` participants so $\sum \text{allocations} == \text{total\_cost}$ for all amounts and prime participant counts.
  - **Weighted Split (Hamilton Largest-Remainder Method)**: Uses `TripMembership.weight_share` (rejecting weights $\le 0$), computes exact `Decimal` cent shares, floors each share, and distributes remaining cents by descending `(fractional_remainder, weight, ascending user_id)`.
  - **Custom Split**: Validates every allocation is $\ge 0.00$ and asserts `sum(allocations) == total_amount` exactly.
  - **Headroom Clamping**: Remaining personal and group headroom is clamped at `Decimal("0.00")` whenever breached, surfacing overages explicitly via `overBudgetAmount` and `groupOverBudgetAmount`.
- **Conflict Detection & Active-State Deduplication (`app/ai_engine/conflict_detection/detector.py`)**:
  - Triggered after every committed itinerary board mutation (create, update, move, delete, lock) and budget record update.
  - **Schedule Overlaps (`overlap`)**: Strict same-day interval intersection (`start_a < end_b and start_b < end_a`), ignoring adjacent non-overlapping slots (`end_a == start_b`) and self-comparisons, with stable fingerprint `overlap:{trip_id}:day{day_index}:{id1}:{id2}`.
  - **Budget Breaches (`budgetBreach`)**: Detects both group budget overages (`budgetBreach:group:{trip_id}`) and per-participant personal ceiling overages (`budgetBreach:user:{trip_id}:{user_id}`).
  - **Lifecycle & Deduplication**: Persisted in `chat_messages` (`msg_type="conflict"`). Unchanged active conflicts are deduplicated by fingerprint (no duplicate `ChatMessage` rows or duplicate `trip.board.conflict` WebSocket broadcasts). When an itinerary or budget change eliminates an active conflict, its persisted record transitions to `status="resolved"` with `resolvedAt` preserved in history and a single resolved `trip.board.conflict` event is broadcast.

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
│   │   │   ├── rag/                # Dataset ingestion & 384-dim lexical retrieval baseline
│   │   │   ├── concierge/          # NL parser (EUR-only), LLM provider + grounding guard, shared service
│   │   │   ├── constraints/        # Hard constraint matcher & 40/30/30 candidate ranker
│   │   │   ├── conflict_detection/ # Real-time schedule overlap & budget breach detector
│   │   │   └── recommendations/    # Hybrid content + collaborative filtering engine
│   │   ├── utils/                  # Geo distance, Decimal rounding, time window helpers
│   │   └── main.py                 # FastAPI application entry point & lifespan hooks
│   ├── scripts/                    # Reproducible performance benchmark scripts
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
