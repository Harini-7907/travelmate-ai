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

### 2.7 Hybrid Recommendation Engine (`app/ai_engine/recommendations/`)

Per **PRD Section 6.3 & FR-3.2**, the recommendation rail blends personal preferences with collaborative trip-member signals while strictly enforcing deterministic hard constraints before candidate scoring.

```mermaid
flowchart TD
    Catalog["Destination Venue Catalog (20 Venues)"] --> HC["1. Deterministic Hard Constraints (Budget, Dietary, Hours, Proximity)"]
    HC -->|Eligible Candidates| Split["Score Computation Pipeline"]
    HC -->|Rejected Candidates| Rej["Rejection Highlights (Reason Codes)"]

    subgraph Scoring["Candidate Scoring Engine"]
        Split --> Content["2. Content-Based Score (75% Personal Preferences)"]
        Split --> Collab["3. Collaborative Filtering (Trip Co-Travelers + Destination Peers)"]
        Content --> Interp["4. Alpha Interpolation: S_hybrid = 0.60 * S_content + 0.40 * S_collab"]
        Collab --> Interp
    end

    Interp --> Sort["5. Deterministic Multi-Key Sort -> Top-k Recommendations Rail"]
```

#### 1. Content-Based Scoring Formula
Personal preferences heavily dominate venue popularity (75% personal preferences vs 25% global signals):
$$S_{\text{content}} = 0.50 \times S_{\text{cat}} + 0.25 \times S_{\text{direct}} + 0.15 \times S_{\text{rating}} + 0.10 \times S_{\text{headroom}}$$

- **Category Net Affinity ($S_{\text{cat}}$)**:
  $$\text{NetCat}(u, c) = \text{Likes}(u, c) - \text{Dislikes}(u, c)$$
  $$S_{\text{cat}} = \sigma(0.8 \times \text{NetCat}(u, c)) = \frac{1}{1 + e^{-0.8 \times \text{NetCat}}}$$
  Calibration: $\text{Net} = +3 \rightarrow 0.917$, $\text{Net} = 0 \rightarrow 0.500$, $\text{Net} = -3 \rightarrow 0.083$.
- **Direct Venue Interaction ($S_{\text{direct}}$)**:
  $1.0$ if the user previously liked the venue, $0.0$ if the user previously disliked it (latest-interaction state invariant), $0.50$ if unvisited.
- **Rating Score ($S_{\text{rating}}$)**: $\text{clamp}(\text{rating} / 5.0, 0, 1)$.
- **Budget Headroom ($S_{\text{headroom}}$)**: $\text{clamp}((\text{ceiling} - \text{price}) / \text{ceiling}, 0, 1)$.
- **Cold-Start Fallback (0 User Interactions)**:
  $$S_{\text{content, cold}} = 0.40 \times S_{\text{rating}} + 0.35 \times S_{\text{headroom}} + 0.25 \times S_{\text{dietary}}$$

#### 2. Collaborative Filtering & Weighted Aggregation
Weights active trip co-travelers higher than general destination peers ($W_{\text{co}} = 2.0$, $W_{\text{peer}} = 1.0$), strictly excluding the requesting user from active participants:
$$\text{RawSignal}(v) = 2.0 \cdot \text{CoNet}_v + 1.0 \cdot \text{CoNet}_{\text{cat}} + 1.0 \cdot \text{PeerNet}_v + 0.5 \cdot \text{PeerNet}_{\text{cat}}$$
$$S_{\text{collab}} = \sigma(0.5 \times \text{RawSignal}(v)) = \frac{1}{1 + e^{-0.5 \times \text{RawSignal}}}$$

- On zero collaborative feedback, $\text{RawSignal} = 0.0 \implies S_{\text{collab}} = 0.50$ (neutral baseline, never presented as learned preference).
- **Latest Interaction Deduplication**: For repeated interactions on the same $(u, v)$, the latest interaction strictly supersedes earlier interactions.

#### 3. Hybrid Combination & Truthful Explanations
$$S_{\text{hybrid}} = \alpha \times S_{\text{content}} + (1 - \alpha) \times S_{\text{collab}} \quad (\alpha = 0.60 \text{ default})$$

- Explanations distinguish cold-start from active feedback:
  - Cold-start: `"Highly rated {category} fitting your profile; fits your group's constraints; no collaborative feedback is available yet."`
  - Active feedback: `"You previously liked this venue; endorsed by your Lisbon travel group and peers."`
  - Never outputs `"Popular option"` without collaborative evidence.

#### 4. Offline Precision@5 Benchmark & Performance SLA
- **Synthetic Evaluation Methodology**: Evaluated using a controlled synthetic dataset of 40 travelers across 8 parties (5 travelers/party, 4 archetypes) generating 480 total interactions (320 train, 160 test).
- **Leakage-Free Quarantining**: User profiles, category net affinities, and collaborative matrices ($\text{CoNet}$, $\text{PeerNet}$) are computed strictly from `is_train == True` interactions. Held-out positive test interactions (`is_train == False`, 4 per user) are strictly quarantined during candidate scoring. Train and test venue sets for each user are completely disjoint.
- **Theoretical Precision Ceiling**: Because each synthetic user has exactly 4 held-out positive test venues and the rail evaluates Top-5 recommendations ($k=5$), the maximum achievable Precision@5 is min(4, 5) / 5 = **0.8000**.
- **PRD KPI-08 Results**:
  - **Hybrid Model ($\alpha=0.60$)**: **Macro P@5 = 0.6100** (exceeds $\ge 0.60$ PRD requirement).
  - **Content-Only Baseline ($\alpha=1.00$)**: Macro P@5 = 0.6000.
  - **Collaborative-Only Baseline ($\alpha=0.00$)**: Macro P@5 = 0.4800.
  - **Random / Unranked Baseline**: Macro P@5 = 0.3290.
- **Empirical Disclosure**: This evaluation uses synthetic user archetypes and catalog venues; it is **NOT evidence of real-user recommendation performance**.
- **Sub-50ms SLA**: Recommendation generation latency measured over 100 iterations on SQLite in-memory:
  - **Mean**: $14.328 \text{ ms}$
  - **Median (P50)**: $13.920 \text{ ms}$
  - **P95**: **$17.754 \text{ ms}$** (well within sub-50ms SLA threshold).

---

### 2.8 User Dashboard & Travel Preference Profile Engine (`app/services/dashboard_service.py`)
Per **PRD Section 6.3 & FR-3.1**, the Personal Dashboard serves as the user's home base outside of an active planning session:
1. **Deterministic Trip Categorization**:
   - `activeTrips`: Trips where status is `drafting`, `live`, or `leader_disconnected`, and `endDate >= today`.
   - `pastTrips`: Trips where `endDate < today` and status is not `finalized`.
   - `finalizedTrips`: Trips where status is `finalized` or `finalizedAt` is non-null.
   - `quickRejoinTrips`: Active trips where the user is an active, unmuted participant (`canRejoin == true`).
2. **Aggregated Preference Profile**:
   - Calculates running net affinity scores across all destination categories: $\text{NetScore}(c) = \text{Likes}(c) - \text{Dislikes}(c)$.
   - Surfaces `favoredCategories` ($\text{NetScore} > 0$, sorted descending) and `dislikedCategories` ($\text{NetScore} < 0$, sorted ascending).
   - Preserves user budget ceilings and declared dietary restrictions for cross-trip context.
3. **Anti-Spoofing Interaction Logging (`POST /api/v1/interactions`)**:
   - User identity is derived strictly from the verified JWT `sub` claim. If a client submits `userId` in the payload, the service verifies `payload.userId == current_user.id`, rejecting mismatches with `403 USER_IDENTITY_MISMATCH`.
   - Appending interactions dynamically updates category net affinity and collaborative co-traveler signals without requiring an offline batch model retraining step.

---

### 2.9 Trip Session Analytics & Ledger Reconciliation Engine (`app/services/analytics_service.py`)
Per **PRD Section 6.3 & FR-3.3**, post-trip analytics provide a complete planning report with 100% verifiable ledger reconciliation:
1. **Tri-Partite Budget Accounting**:
   - **Planned Expenditure**: Sum of scheduled `ItineraryItem` costs (using custom cost overrides or catalog venue prices).
   - **Recorded Expenditure**: Sum of authoritative `BudgetRecord` entries committed to the financial ledger.
   - **Allocated Expenditure**: Sum of all `BudgetSplit` allocations assigned to individual participants.
   - **Planned-vs-Recorded Variance**: Explicitly reported as $\Delta = |\text{Planned} - \text{Recorded}|$ without conflating estimates with ledger entries.
2. **Verifiable 100% Exact Decimal Ledger Audit**:
   - Reconciles `recorded_expenditure` against `allocated_expenditure` and sum of participant shares.
   - Generates an audit receipt with status:
     - `RECONCILED`: $0.00$ variance, 100.0% reconciliation accuracy.
     - `VARIANCE_DETECTED`: Discrepancy detected between records and splits.
     - `INCOMPLETE_RECORDS`: Pinned items lack ledger records (`unrecordedItemIds`).
3. **Planning Duration State Model**:
   - Uses dedicated `Trip.finalized_at` timestamp (migration `0003_add_trip_finalized_at.py`).
   - For finalized trips with `finalized_at`, $\text{Duration} = \text{finalized\_at} - \text{created\_at}$.
   - For legacy finalized trips (`finalized_at is None`), falls back to maximum activity timestamp ($\max(\text{chat}, \text{items}, \text{records}, \text{created\_at})$). Never uses mutable `Trip.updated_at`.
   - For active trips, computes running duration dynamically at query time against UTC now.
4. **Historical Peak Concurrency Estimation**:
   - Applies a **5-minute sliding inactivity window** across all timestamped mutations (`ChatMessage`, `ItineraryItem`, `ItemVote`, `BudgetRecord`, `TripMembership`).
   - Sweeps timeline boundaries to determine the maximum simultaneous active planners.
   - Strictly separates historical peak estimate from query-time live presence (`liveActivePlanners`).
5. **AI Question Deduplication**:
   - Ingests `chat_messages` where `msg_type == "ai_answer"`.
   - Deduplicates by `metadata_json['requestId']` or `clientMessageId`; falls back to a 5-second same-user/same-question approximation window.

---

### 2.10 Frontend Application Architecture & State Machines (`frontend/src/`)
Per **Milestone 6.4**, the React 18 + TypeScript frontend implements a robust, responsive user interface with strict state machine and security guarantees:
1. **Authentication & Token Rotation Queue (`AuthContext.tsx`, `api.ts`)**:
   - Manages short-lived JWT access tokens in memory and refresh tokens in secure storage.
   - **Anti-Thundering-Herd Queue**: Intercepts HTTP 401 responses. While a token refresh is in flight, concurrent requests are placed into a pending resolution queue; once the refreshed token arrives, all queued requests execute with the new Bearer token without triggering cascading refresh calls.
2. **War Room Currency State Machine (`WarRoomPage.tsx`)**:
   - Avoids stale-render currency bugs when navigating between trips with different currencies (e.g. Tokyo JPY vs Lisbon EUR).
   - Manages trip-associated currency state:
     ```tsx
     const [currencyState, setCurrencyState] = useState<{ tripId?: string; currency?: string }>({});
     const tripCurrency = currencyState.tripId === tripId ? currencyState.currency : undefined;
     ```
   - Request sequence counters prevent out-of-order network responses from overwriting newer trip state.
3. **Recommendation Rail & Optimistic Feedback (`RecommendationRail.tsx`, `RecommendationCard.tsx`)**:
   - Displays ranked eligible candidates with server-provided recommendation reasons.
   - Resolves trip currency via nullish precedence: `currency ?? currentTrip?.currency`.
   - Implements optimistic UI affinity toggles: clicking like/dislike updates the UI immediately; if the API rejects, the component rolls back cleanly and displays an error alert.
   - Provides a constraint rejection modal surfacing exact exclusion reasons (`BUDGET_CEILING_EXCEEDED`, `DIETARY_MISMATCH`, `HOURS_MISMATCH`).
4. **Analytics Modal & Keyboard Focus Trap (`AnalyticsModal.tsx`)**:
   - Integrates all 5 analytics cards in a responsive grid.
   - Implements strict WAI-ARIA dialog semantics (`role="dialog"`, `aria-modal="true"`, `aria-labelledby`).
   - Focus trap cycles Tab to first focusable element and Shift+Tab to last focusable element.
   - Listens for Escape key to close dialog; locks body scroll while open; restores focus to triggering element upon exit.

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
├── docker-compose.yml              # Dev stack: Postgres (PostGIS), Redis, Backend (:8001), Frontend (:5173)
├── docker-compose.infrastructure.yml # Isolated infra: Postgres 16 + PostGIS 3.4 + pgvector + Redis 7.2
├── docker-compose.prod.yml         # Prod stack: Postgres + authenticated Redis + single-worker FastAPI + Nginx
├── .env.example                    # Placeholder environment variables (zero secrets)
├── .gitignore
└── README.md
```

---

## 4. Runtime Deployment Topology & Infrastructure Boundaries

To maintain strict alignment between architecture diagrams and actual verified runtime behavior:

1. **Ports & Reverse Proxy**:
   - Backend FastAPI + WebSocket service runs on **`8001`** (`127.0.0.1:8001` locally; `backend:8001` inside Docker networks), keeping port `8000` completely free.
   - Frontend Vite dev server runs on **`5173`** and proxies `/api` (with `ws: true`, covering `/api/v1/ws/*`) → `http://localhost:8001` and `/ws` → `ws://localhost:8001`. Production Nginx (`frontend/nginx.conf`) listens on port `80` and proxies `/api/v1/ws/` (WebSocket upgrade), `/ws/`, and `/api/` to `http://backend:8001`.
2. **WebSocket Concurrency (`--workers 1`)**:
   - `app/websocket/manager.py` (`ConnectionManager`) stores room connections, presence metadata, event sequence history, and single-use WebSocket tickets in **process memory**.
   - Both local development and `backend/Dockerfile.prod` run **1 Uvicorn worker** (`--workers 1`). Horizontal multi-worker scaling requires integrating Redis Pub/Sub fan-out and Redis-backed ticket storage (not yet implemented).
3. **Database & Extensions (Provisioned vs. Runtime)**:
   - **Integrated at Runtime**: SQLite (local dev & tests with Haversine proximity fallback) and PostgreSQL 16 + PostGIS 3.4 (`psycopg` 3 + `geoalchemy2`, Alembic chain `0001_initial_schema` → `0005_postgis_spatial`, `ST_DWithin` + GiST expression index in `app/services/spatial_service.py`).
   - **Provisioned in Docker Infrastructure, Deferred at Runtime**: `pgvector 0.8.6` (RAG currently uses the 384-dim `LexicalHashingVectorizer` baseline) and Redis 7.2.7 (authenticated in Compose; reserved for future multi-worker Pub/Sub and ticket sharing).

