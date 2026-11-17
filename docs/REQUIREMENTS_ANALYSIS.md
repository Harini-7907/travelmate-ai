# Requirements Analysis — TravelMate AI (Airbnb AI Trip War Room)

> **Source Specification:** Airbnb Product & Platform Engineering PRD v1.0 — *AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine* (21 Pages, Track A: Full-Stack, Option C: Python FastAPI + React + PostgreSQL).

---

## 1. Executive Summary & Core Problem

Group trip planning typically fragments across spreadsheets, chat threads, forwarded links, and manual budget tracking, resulting in:
1. **No single live view** of the itinerary across co-travelers.
2. **Manual, error-prone budget recalculations** whenever an activity or accommodation changes.
3. **Unnoticed schedule & constraint conflicts** (overlapping pins, budget ceiling breaches, dietary mismatches, or closed operating hours).
4. **Ungrounded recommendations** that ignore group budget ceilings, dietary tags, operating hours, and proximity to anchored events.

**TravelMate AI** solves this with a real-time multiplayer **Trip War Room** combining:
- A concurrently edited, version-controlled day-by-day itinerary canvas over native FastAPI WebSockets.
- A deterministic **Budget-Balancing Engine** (even & weighted splits, running per-person totals).
- A **Live AI Concierge & Logistics Engine** using Retrieval-Augmented Generation (RAG) with `pgvector` and PostGIS spatial queries, gated by deterministic hard-constraint filtering (budget, dietary tags, operating hours, proximity radius).
- A **Hybrid Recommendation Engine** (content-based + collaborative filtering) and post-trip session analytics dashboard.

---

## 2. Success Metrics & KPI Targets (PRD Section 1.3 & 10.2)

| KPI ID | Metric | PRD Definition | Target | Verification & Testing Strategy |
| :--- | :--- | :--- | :--- | :--- |
| **KPI-01** | **Itinerary Canvas Sync Drift** | Maximum delay between a board-mutating event (`pin`, `move`, `vote`, `lock`) and identical reflection across all connected clients | **< 100 ms** (normal local network) | Multi-client scripted WebSocket benchmark using `trip.sync.ping` / `trip.sync.pong` and broadcast timestamps (`tests/performance/test_sync_drift.py`) |
| **KPI-02** | **AI Concierge Response Latency** | End-to-end time from a planner's natural-language question to a rendered, grounded response | **< 3.0 s (P95)** | Latency instrumentation middleware + automated benchmark over 20+ queries (`tests/performance/test_ai_latency.py`) |
| **KPI-03** | **Non-AI REST API Latency** | P95 response time for standard CRUD, catalog, and auth endpoints | **< 200 ms (P95)** | Pytest async load checks & FastAPI request timing middleware (`X-Process-Time` header) |
| **KPI-04** | **WebSocket Fan-Out Latency** | Server receipt to last client delivery for room broadcasts | **< 500 ms** (up to 50 concurrent planners/room) | Multi-connection fan-out test simulating up to 50 concurrent WebSocket sessions in one Trip Room |
| **KPI-05** | **Room Capacity Design** | Concurrent planners supported per Trip Room without single-room hardcoding | **50 concurrent planners / room**, multiple concurrent rooms | Room-keyed `ConnectionManager` + Redis pub/sub / state cache + configurable `max_participants` |
| **KPI-06** | **Budget Reconciliation Accuracy** | Percentage of trip budget calculations (even splits, weighted splits, running per-person totals) matching ground truth | **100% (Hard Requirement)** | Deterministic `Decimal`-based arithmetic unit suite (`tests/unit/test_budget_engine.py`) |
| **KPI-07** | **Constraint Match Validity** | Percentage of AI-suggested venues satisfying all active budget, dietary, operating hours, and proximity constraints | **100% on test dataset** | Automated 20+ scenario constraint compliance test suite (`tests/integration/test_constraint_compliance.py`) |
| **KPI-08** | **Recommendation Relevance** | Offline evaluation `Precision@5` of destination/activity recommendations against held-out interactions | **≥ 0.60 (`Precision@5`)** | Offline evaluation test (`tests/unit/test_recommendations_eval.py`) on held-out synthetic interaction dataset |

---

## 3. Personas & End-to-End User Journeys (PRD Section 5)

| Persona | Role Tier | Responsibilities & Core Capabilities |
| :--- | :--- | :--- |
| **Trip Leader (Host)** | `leader` | Creates Trip Room, sets destination/dates/total budget, generates invite code/link, assigns `planner` vs `viewer` roles, initiates contested-slot timed votes, resolves AI conflict flags, locks/unlocks finalized itinerary items, mutes/removes participants, locks room, transfers leadership. |
| **Co-Traveler (Participant)** | `planner` / `viewer` | Joins via invite link/code, syncs board & budget state within 2s, pins/moves candidate cards (`planner` only), casts votes on contested slots, chats with reactions & typing indicators, queries the AI Concierge with natural-language constraints, leaves/rejoins with automatic resync. |
| **System Administrator** | `admin` | Uploads and validates destination venue/lodging datasets via authenticated admin UI & REST API, manages system-wide catalog integrity. |
| **AI Concierge System** | Service Actor | Continuously monitors pinned schedule & traveler constraints, proactively emits `trip.board.conflict` events within 1s of schedule overlaps or budget ceiling breaches, answers RAG Q&A grounded strictly in local dataset citations, and tallies/resolves timed slot votes. |

---

## 4. Functional Requirements Traceability Matrix (PRD Section 6)

### 4.1 Epic 1 — Real-Time Collaborative Trip Board & War Room (Weight: 25%)

| Req ID | Requirement Description | Planned Implementation Module | Acceptance Criteria & Verification Test |
| :--- | :--- | :--- | :--- |
| **FR-1.1** | **Trip Room Creation & Invite Flow**: Create trip room with destination, date range, total group budget, max participants, and unique invite code (`AB-XXXX`). Join room with role assignment (`viewer` / `planner`) and capacity enforcement. | `backend/app/api/v1/trips.py`, `backend/app/services/trip_service.py` | `POST /api/v1/trips` returns `201` with `tripId` & `inviteCode`. Joining beyond `maxParticipants` returns `409 Conflict`. (`tests/integration/test_trips_api.py`) |
| **FR-1.2** | **Authoritative Board State Machine**: Per-item lifecycle transitions: `drafting` (freely movable/removable) → `voting` (locked in a contested-slot vote) → `locked` (finalized, immutable without Leader override). | `backend/app/services/board_state_machine.py`, `backend/app/websocket/gateway.py` | State machine unit & integration tests verifying legal transitions and rejecting unauthorized edits to `locked` or `voting` items (`tests/unit/test_board_state_machine.py`). |
| **FR-1.3** | **Optimistic Concurrency Reorder / Move**: Every `itinerary_item` carries an integer `position_version` incremented on every move. Clients submit last-seen `position_version`; stale versions are rejected deterministically and return authoritative state + explicit conflict notification to the losing client. | `backend/app/services/board_state_machine.py`, `backend/app/websocket/manager.py` | Concurrent move test simulating two clients moving the same item with identical `position_version`: first succeeds (`version + 1`), second receives deterministic conflict rejection and reconciles (`tests/integration/test_concurrent_board_edits.py`). |
| **FR-1.4** | **Real-Time Group Chat**: Text chat with typing indicators, emoji reactions, system/conflict/AI message types, and persistent session history. | `backend/app/websocket/handlers/chat.py`, `backend/app/models/chat_message.py` | WebSocket `trip.chat.message` broadcast and persistence verification (`tests/integration/test_websocket_chat.py`). |
| **FR-1.5** | **Presence, Connection Quality & Reconnect Resync**: Live participant list, ping/pong latency indicator, and full state resync within 2 seconds on join/reconnect without duplicate join events. | `backend/app/websocket/manager.py` | New/reconnecting client receives full board snapshot + budget totals in < 2 seconds (`tests/integration/test_presence_resync.py`). |
| **FR-1.6** | **Leader Disconnect Handling**: When the Trip Leader disconnects, the room enters an explicit `leader_disconnected` state and freezes lock/finalize actions (or promotes designated co-Planner) until reconnection. | `backend/app/websocket/manager.py` | Automated disconnect test verifying `leader_disconnected` broadcast and freeze of lock mutations (`tests/integration/test_leader_disconnect.py`). |
| **FR-1.7** | **Trip Leader Moderation Controls**: Mute participant, remove participant, lock room, transfer Leader role, and override a lock on a finalized item. | `backend/app/api/v1/trips.py`, `backend/app/websocket/handlers/moderation.py` | RBAC + moderation tests verifying only `leader` can execute moderation actions (`tests/integration/test_moderation.py`). |

---

### 4.2 Epic 2 — Live AI Concierge & Logistics Engine (Weight: 30%)

| Req ID | Requirement Description | Planned Implementation Module | Acceptance Criteria & Verification Test |
| :--- | :--- | :--- | :--- |
| **FR-2.1** | **Hard Constraint Filter — Budget Ceiling**: Candidate venue's `price_per_person` must not exceed the requester's (or group's) active budget ceiling for that spend category. | `backend/app/ai_engine/constraints/matcher.py` | 100% compliance across 20+ test queries; any venue with `price_per_person > ceiling` is strictly excluded (`tests/unit/test_constraint_matcher.py`). |
| **FR-2.2** | **Hard Constraint Filter — Dietary Compatibility**: Venue must carry a matching tag for **every** dietary constraint declared among travelers attending that slot (e.g., `vegetarian`, `vegan`, `halal`, `gluten-free`). A single missing tag disqualifies the venue. | `backend/app/ai_engine/constraints/matcher.py` | Unit tests verifying strict superset tag matching (`venue_tags >= required_group_tags`). |
| **FR-2.3** | **Hard Constraint Filter — Operating Hours**: Venue's `[hours_open, hours_close]` window must fully contain the requested slot `[start_time, end_time]` plus a configurable transit buffer (default `30 minutes` from anchor event). | `backend/app/ai_engine/constraints/matcher.py` | Unit tests with boundary times and 30-minute anchor buffers. |
| **FR-2.4** | **Hard Constraint Filter — Geospatial Proximity**: When anchored to an existing pinned event (`anchorItemId`), only venues within a configurable radius (default `2.0 km`) of the anchor's coordinates are eligible (via PostGIS `ST_DWithin` / Haversine). | `backend/app/ai_engine/constraints/matcher.py`, `backend/app/services/venue_service.py` | Spatial distance tests confirming venues > `2.0 km` (or custom `radiusKm`) are filtered out. |
| **FR-2.5** | **Weighted Candidate Ranking Formula**: Valid candidates are scored deterministically by: **40% proximity to anchor + 30% rating/popularity metadata + 30% budget headroom** (margin under ceiling). | `backend/app/ai_engine/constraints/ranker.py` | Deterministic score verification test checking exact 40/30/30 weighting. |
| **FR-2.6** | **Destination Metadata & RAG Ingestion Pipeline**: Author and ingest per-destination JSON datasets (venues, lodging, transit, weather) with embeddings stored in PostgreSQL `pgvector`. | `backend/app/ai_engine/rag/ingestion.py`, `data/destinations/` | Seed ingestion test verifying dataset indexing and vector retrieval. |
| **FR-2.7** | **Grounded Conversational RAG Q&A**: Answer natural-language questions (`POST /api/v1/trips/{id}/ai/ask` and `trip.ai.suggestion` WS event) strictly using constraint-valid venues, citing `suggestedVenueId` and `sourceEvents` (`["venue_3391"]`), never fabricating venues, prices, or hours. Gracefully decline/hedge when zero candidates satisfy all constraints. | `backend/app/ai_engine/concierge/service.py`, `backend/app/ai_engine/rag/retriever.py` | 20+ simulated Q&A test suite asserting 100% constraint validity, non-empty `sourceEvents` citations, and graceful zero-match handling (`tests/integration/test_ai_concierge_qa.py`). |
| **FR-2.8** | **Proactive Real-Time Conflict Detector**: Background async evaluator checking pinned schedule for (a) time-slot overlaps (`overlap`) and (b) per-traveler or group budget ceiling breaches (`budgetBreach`), emitting `trip.board.conflict` within **< 1 second** in ≥ 95% of cases. | `backend/app/ai_engine/conflict_detection/detector.py` | Automated conflict detection latency & accuracy tests (`tests/integration/test_conflict_detection.py`). |
| **FR-2.9** | **Contested-Slot Timed Voting**: Open timed vote (`trip.vote.open`), cast one vote per user per item (`trip.vote.cast`), tally votes via AI Concierge, resolve winner (`trip.vote.resolved`), and update board state simultaneously for all clients. | `backend/app/services/vote_service.py`, `backend/app/websocket/handlers/vote.py` | End-to-end vote lifecycle test (`open` → `cast` → `resolve` → board state updated to winning venue). |
| **FR-2.10** | **Budget-Balancing Engine**: Exact `Decimal` calculation of even splits, custom weighted splits, running per-person totals, and remaining headroom against individual and group ceilings. | `backend/app/services/budget_service.py` | 100% accuracy test suite against manually verified ground-truth scenarios (`tests/unit/test_budget_engine.py`). |

---

### 4.3 Epic 3 — User Dashboard, Recommendations & Co-Traveler Analytics (Weight: 10%)

| Req ID | Requirement Description | Planned Implementation Module | Acceptance Criteria & Verification Test |
| :--- | :--- | :--- | :--- |
| **FR-3.1** | **Personal Dashboard & Travel Preference Profile**: Past trips planned/joined, aggregated budget range, dietary tags, favored categories from interaction history, and quick-rejoin for active rooms. | `backend/app/api/v1/users.py`, `frontend/src/pages/DashboardPage.tsx` | Dashboard endpoint & UI rendering verified against seeded trip and interaction history. |
| **FR-3.2** | **Hybrid Recommendation Engine**: Content-based (venue/destination attribute & embedding similarity) + collaborative filtering (group affinity / `co_traveled_with` interaction matrix), producing a ranked *"Recommended for Your Group"* rail that updates when new interactions are recorded. | `backend/app/ai_engine/recommendations/hybrid_model.py` | Dynamic update test when new interactions are logged + offline evaluation test confirming `Precision@5 >= 0.60`. |
| **FR-3.3** | **Post-Trip Session Analytics**: Per-trip report displaying planning duration, peak concurrent planners, total AI Concierge questions asked, conflicts flagged vs. resolved, and final per-person budget breakdown reconciling 100% with the event log. | `backend/app/services/analytics_service.py`, `backend/app/api/v1/analytics.py` | Reconciliation test asserting analytics output matches raw event log and budget ledger 100%. |
| **FR-3.4** | **Admin Venue Dataset Upload & Validation**: Authenticated Admin endpoint (`POST /api/v1/admin/destinations/upload`) and UI form validating positive price, valid dietary tag vocabulary, valid lat/lng ranges (`[-90, 90]`, `[-180, 180]`), and valid `HH:MM` operating hours (`open < close`), rejecting invalid payloads with descriptive `422` errors. | `backend/app/api/v1/admin.py`, `backend/app/schemas/venue.py` | Validation test suite testing valid uploads and each invalid field boundary (`tests/integration/test_admin_upload.py`). |

---

## 5. Non-Functional Requirements Traceability (PRD Section 10)

| NFR ID | Category | Requirement | Implementation Strategy |
| :--- | :--- | :--- | :--- |
| **NFR-1.1** | **Security — JWT Auth** | Short-lived access tokens (`≤ 60 minutes`) + refresh token flow (`POST /api/v1/auth/refresh`). | `PyJWT` / `python-jose` + `passlib[bcrypt]` in `backend/app/core/security.py`. |
| **NFR-1.2** | **Security — 4-Tier RBAC** | Server-side enforcement of `viewer`, `planner`, `leader`, `admin` across both HTTP REST dependencies and WebSocket handshake/message handlers. | FastAPI `require_role()` dependency + room-level role check in WebSocket handlers. |
| **NFR-1.3** | **Security — Input Sanitization** | Sanitize chat bodies, AI questions, and dataset uploads against SQLi and stored XSS. | Pydantic strict schema validation, HTML escaping on text inputs, parameterized SQLAlchemy queries. |
| **NFR-1.4** | **Security — Zero Hardcoded Secrets** | All credentials, JWT keys, and API keys loaded strictly via environment variables (`.env.example` with placeholders only). | Pydantic `BaseSettings` (`backend/app/core/config.py`) + `.gitignore` protection. |
| **NFR-2.1** | **Observability — Structured Logging** | JSON-structured logs for every board mutation and AI Concierge call, tagged with `correlation_id` and `trip_id` (excluding secrets/PII). | Custom structured logging middleware (`backend/app/core/logging.py`). |
| **NFR-2.2** | **Reliability — Health Checks** | Health check endpoints for API layer, database, Redis, and WebSocket sync gateway. | `GET /api/v1/health` reporting component statuses. |

---

## 6. Dependencies & Technical Risks

| Risk / Dependency | Impact | Likelihood | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **External LLM API Latency / Availability** | Could push AI Concierge P95 latency over the 3.0s target or fail when offline | Medium | Perform deterministic SQL/PostGIS constraint filtering *before* LLM context assembly (reducing prompt tokens); provide a deterministic grounded template fallback when no external LLM API key is configured so tests and offline demos always run < 500ms. |
| **Concurrent WebSocket Edits Causing State Drift** | Clients see inconsistent itinerary slots during rapid drag-and-drop | Medium | Enforce strict `position_version` optimistic concurrency in memory and DB; broadcast authoritative `trip.board.update` or explicit conflict rejection immediately. |
| **PostGIS + `pgvector` Extension Availability in One Postgres Image** | Standard Postgres images lack one of the two extensions | Low | Use a multi-stage or custom Docker image (`postgis/postgis` + `pgvector` or `ankane/pgvector` with PostGIS installed) with automated initialization SQL in `docker-compose.yml`. |
| **Floating-Point Rounding in Group Budget Splits** | 3-way split of `$100.00` produces `$99.99` total, violating the 100% accuracy KPI | High (if using `float`) | Use Python `Decimal` with explicit cent-remainder allocation so per-person splits always sum **exactly** to `total_cost`. |
