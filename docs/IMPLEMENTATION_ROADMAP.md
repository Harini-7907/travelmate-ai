# Implementation Roadmap — 4-Week Delivery Plan

> Aligned with **PRD Section 11 (Four-Week Delivery Plan)**, **Section 12 (Deliverables & Evidence)**, and **Section 15 (Evaluation Rubric Weighting)**.

---

## 1. Milestone Overview

```mermaid
flowchart LR
    W1["Week 1: Foundation, Auth, RBAC & Venue Catalog"] --> W2["Week 2: WebSocket Board Sync Gateway & AI Concierge RAG"]
    W2 --> W3["Week 3: Voting Engine, Budget Math, Recommendations & Dashboard"]
    W3 --> W4["Week 4: Hardening, Load Testing, RBAC Audit & Demo Evidence"]
```

---

## 2. Detailed Weekly Execution Plan

### Week 1 — Foundation, Auth, RBAC & Seeded Destination Catalog
**Objective:** Scaffold the monorepo, container infrastructure (PostgreSQL + PostGIS + `pgvector`, Redis), authentication + 4-tier RBAC, and core Trip & Venue Catalog REST APIs.

| Deliverable / Task | Module / Path | Verification Criteria |
| :--- | :--- | :--- |
| **W1.1 Monorepo & Infrastructure** | `backend/`, `frontend/`, `docker-compose.yml`, `.env.example` | FastAPI & Vite servers start cleanly; `/api/v1/health` returns `200 OK`. |
| **W1.2 Database Schema & Alembic Migrations** | `backend/app/models/`, `backend/alembic/` | Tables created for `users`, `trips`, `trip_participants`, `venue_metadata`, `venue_dietary_tags`, `itinerary_items`, `item_votes`, `chat_messages`, `interactions`. |
| **W1.3 JWT Authentication & 4-Tier RBAC** | `backend/app/core/security.py`, `backend/app/api/v1/auth.py` | Register, login (`<= 1h` access token), token refresh, and server-side RBAC enforcement (`viewer`, `planner`, `leader`, `admin`). |
| **W1.4 Destination Venue Dataset & Seeder** | `data/destinations/lisbon.json`, `data/destinations/kyoto.json` | Seeded venues cover all dietary tags (`vegetarian`, `vegan`, `halal`, `gluten-free`), budget tiers, operating hours, and coordinates. |
| **W1.5 Core REST Endpoints** | `POST /api/v1/trips`, `GET /api/v1/destinations/{destination}/venues` | Proximity query (`near=lat,lng&radiusKm=2`) returns accurately filtered venues. |

---

### Week 2 — Real-Time Board Sync Gateway & AI Concierge Engine (Epics 1 & 2 Core)
**Objective:** Deliver the multiplayer WebSocket synchronization gateway (< 100ms drift, optimistic concurrency) and the hard-constraint + RAG AI Concierge Engine.

| Deliverable / Task | Module / Path | Verification Criteria |
| :--- | :--- | :--- |
| **W2.1 Room-Keyed WebSocket Sync Gateway** | `backend/app/websocket/manager.py`, `backend/app/websocket/gateway.py` | JWT handshake validation, room join/leave, `trip.presence.update`, `trip.sync.ping`/`pong`, and < 2s full state snapshot on join/reconnect. |
| **W2.2 Optimistic Concurrency Board State Machine** | `backend/app/services/board_state_machine.py` | Lifecycle transitions (`drafting` → `voting` → `locked`), `position_version` check on move, deterministic conflict rejection on concurrent edits, Leader disconnect freeze. |
| **W2.3 Real-Time Chat & Moderation** | `backend/app/websocket/handlers/chat.py` | `trip.chat.message` with typing indicators, reactions, and Trip Leader moderation controls (mute, kick, lock room, leadership transfer, lock override). |
| **W2.4 Deterministic Hard-Constraint Matcher** | `backend/app/ai_engine/constraints/matcher.py` | Enforces Budget Ceiling, Dietary Tag superset, Operating Hours (+ 30m transit buffer), and Geospatial Proximity (`<= 2km` default), plus 40/30/30 weighted ranking. |
| **W2.5 RAG Ingestion & Grounded Concierge Q&A** | `backend/app/ai_engine/rag/`, `backend/app/ai_engine/concierge/` | `POST /api/v1/trips/{id}/ai/ask` and `trip.ai.suggestion` return grounded responses citing `suggestedVenueId` and `sourceEvents` with 0 hallucinations. |

---

### Week 3 — Voting Engine, Conflict Detection, Budget Math & Personalization (Epics 2 & 3)
**Objective:** Complete proactive conflict detection, contested-slot timed voting, 100%-accurate budget balancing, the hybrid recommendation engine, session analytics, and admin upload.

| Deliverable / Task | Module / Path | Verification Criteria |
| :--- | :--- | :--- |
| **W3.1 Proactive Schedule & Budget Conflict Detector** | `backend/app/ai_engine/conflict_detection/detector.py` | Async background check emits `trip.board.conflict` (`overlap` or `budgetBreach`) within `< 1s` of conflicting pin/move in ≥ 95% of test cases. |
| **W3.2 Contested-Slot Timed Voting Engine** | `backend/app/services/vote_service.py` | `trip.vote.open`, `trip.vote.cast` (1 vote/user/item), AI Concierge vote tally, `trip.vote.resolved` broadcast, and atomic board slot update. |
| **W3.3 Budget-Balancing Engine** | `backend/app/services/budget_service.py` | Exact `Decimal` even splits, custom weighted splits, per-person running totals, and category headroom with 100% reconciliation accuracy. |
| **W3.4 Hybrid Recommendation Engine** | `backend/app/ai_engine/recommendations/hybrid_model.py` | Content-based + collaborative filtering (`co_traveled_with`) achieving `Precision@5 >= 0.60` on held-out interaction test set; updates dynamically on new interactions. |
| **W3.5 User Dashboard, Session Analytics & Admin Upload** | `backend/app/api/v1/analytics.py`, `backend/app/api/v1/admin.py`, `frontend/src/pages/` | Personal dashboard, event-log-reconciled session analytics, and validated Admin JSON/YAML dataset upload endpoint & UI. |

---

### Week 4 — Hardening, Performance Benchmarking & Submission Evidence
**Objective:** Execute full automated test suites, run multi-client WebSocket load & concurrency benchmarks, audit security/RBAC, and package final submission evidence.

| Deliverable / Task | Module / Path | Verification Criteria |
| :--- | :--- | :--- |
| **W4.1 Automated Test Suite Completion** | `backend/tests/` | Unit & integration tests covering: (1) board state machine & concurrent moves, (2) 20+ AI constraint compliance scenarios, (3) budget math accuracy, (4) 4-role server-side RBAC, (5) admin dataset validation. |
| **W4.2 Multi-Client Sync Drift & Latency Benchmark** | `backend/tests/performance/` | Scripted multi-traveler WebSocket simulation measuring and recording Sync Drift (`< 100ms`), REST P95 (`< 200ms`), and AI Concierge P95 (`< 3s`). |
| **W4.3 Security & Clean Repo Audit** | Repository-wide | Verify zero hardcoded secrets in Git history, input sanitization against XSS/injection, and JWT expiration/refresh enforcement. |
| **W4.4 End-to-End Demo & Retrospective** | `docs/` | Recorded walkthrough / scripted runner demonstrating live multi-session board sync, AI Concierge cited Q&A, conflict resolution, and contested-slot voting, plus project retrospective. |
