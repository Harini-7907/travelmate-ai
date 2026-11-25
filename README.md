# TRAVELMATE AI

AI-powered Real-Time Collaborative Trip Planning and Logistics Platform.

> **Official Specification:** Airbnb Product & Platform Engineering PRD v1.0 — *AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine*
> **Selected Track:** Track A — Full-Stack (Option C: Python FastAPI + Native WebSockets + React + TypeScript + PostgreSQL/PostGIS/`pgvector` + Redis)

---

## 1. Project Overview

**TravelMate AI** is a real-time, multiplayer **Trip War Room** designed to eliminate fragmented group trip planning across spreadsheets, chat threads, and manual budget calculations. Co-travelers collaborate concurrently on a synchronized day-by-day itinerary canvas, run live timed votes on contested slots, balance group budgets with 100% deterministic accuracy, and query a grounded **AI Travel Concierge** powered by Retrieval-Augmented Generation (RAG) and deterministic hard-constraint filtering (budget ceiling, dietary tags, operating hours, and PostGIS geospatial proximity).

### Core Epics & Capabilities
1. **Epic 1 — Real-Time Collaborative Trip Board & War Room (Weight: 25%)**:
   - Trip room creation, unique invite codes (`AB-XXXX`), participant capacity limits, and 4-tier server-side RBAC (`viewer`, `planner`, `leader`, `admin`).
   - Authoritative board state machine (`drafting` → `voting` → `locked`) with lock-free optimistic concurrency (`position_version`) and low-overhead WebSocket state synchronization.
   - Real-time group chat, typing indicators, emoji reactions, presence tracking, and deterministic Leader disconnect handling.
2. **Epic 2 — Live AI Concierge & Logistics Engine (Weight: 30%)**:
   - Deterministic hard-constraint matcher enforcing **Budget Ceiling**, **Dietary Tag Superset**, **Operating Hours (+ 30m transit buffer)**, and **Geospatial Proximity (`<= 2 km` default via PostGIS)**.
   - Weighted candidate ranking (**40% proximity + 30% rating + 30% budget headroom**) and grounded RAG Q&A citing source venue metadata (`suggestedVenueId`, `sourceEvents`).
   - Proactive schedule overlap and budget breach conflict detection, plus contested-slot timed voting.
3. **Epic 3 — User Dashboard, Recommendations & Co-Traveler Analytics (Weight: 10%)**:
   - User home base dashboard with personal preference profile, categorized trips (Active, Past, Finalized), and secure Quick Rejoin via single-use WebSocket tickets.
   - Hybrid recommendation engine (content-based + collaborative filtering) serving a personalized "Recommended for Your Group" rail that updates dynamically on user interactions.
   - Post-trip session analytics modal with 5 cards: planning duration, AI usage, conflict metrics, budget accounting, and a verifiable 100% exact `Decimal` ledger reconciliation receipt.

---

## 2. Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router v6, Lucide Icons
- **Backend API**: Python 3.12, FastAPI, Pydantic v2, Uvicorn
- **Real-Time Sync**: Native FastAPI WebSockets (`ConnectionManager` keyed by `trip_id`, Redis Pub/Sub ready)
- **Database & Spatial**: PostgreSQL 16 + PostGIS (`geoalchemy2`)
- **Vector Search & Embeddings**: PostgreSQL `pgvector` + modular 384-dimensional lexical/embedding vectorizer
- **ORM & Migrations**: SQLAlchemy 2.0 + Alembic (3 migrations: `0001_initial_schema`, `0002_add_trip_name`, `0003_add_trip_finalized_at`)
- **Caching & Room State**: Redis 7
- **Authentication & Security**: OAuth2 / JWT (`PyJWT`, short-lived `≤ 60m` access token + refresh flow), PBKDF2-HMAC-SHA256 password hashing, and server-enforced 4-role RBAC
- **Testing**:
  - *Frontend*: Node.js native test runner (`node --test`), TypeScript compiler (`tsc --noEmit`), Vite production build
  - *Backend*: Pytest, FastAPI `TestClient`, SQLAlchemy in-memory SQLite test harness
- **Containerization**: Docker & Docker Compose

---

## 3. Repository Structure

```text
travelmate-ai/
├── backend/
│   ├── alembic/                    # Alembic migration environment & versions (0001, 0002, 0003)
│   ├── app/
│   │   ├── api/v1/                 # Versioned REST endpoints (health, auth, trips, collaboration, users, recommendations)
│   │   ├── core/                   # Environment config, JWT/RBAC, exceptions, structured logging
│   │   ├── database/               # SQLAlchemy 2.0 Base, engine, and session dependency
│   │   ├── models/                 # SQLAlchemy ORM models (User, Trip, VenueMetadata, ItineraryItem, Interaction, etc.)
│   │   ├── schemas/                # Pydantic v2 request/response models
│   │   ├── services/               # Domain services (trip, auth, budget, collaboration, dashboard, analytics)
│   │   ├── websocket/              # Native FastAPI WebSocket ConnectionManager & event gateway
│   │   ├── ai_engine/
│   │   │   ├── rag/                # Dataset ingestion & 384-dim lexical retrieval vectorizer
│   │   │   ├── concierge/          # Grounded Q&A synthesis, parser (EUR-only), citations guard
│   │   │   ├── constraints/        # Hard constraint matcher & 40/30/30 candidate ranker
│   │   │   ├── conflict_detection/ # Real-time schedule overlap & budget breach detector
│   │   │   └── recommendations/    # Hybrid content + collaborative filtering model & offline eval
│   │   ├── utils/                  # Geospatial, time-window, and Decimal arithmetic helpers
│   │   └── main.py                 # FastAPI application factory & lifespan hooks
│   ├── docker/
│   │   └── init-extensions.sql     # PostGIS & pgvector initialization script
│   ├── scripts/                    # Performance benchmark & offline evaluation scripts
│   ├── tests/                      # Pytest automated test suite (14 test modules, 245 tests)
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/             # Reusable UI components (Navbar, TripCard, RecommendationRail, AnalyticsModal, etc.)
│   │   │   └── analytics/          # 5 analytics metric cards & modal dialog
│   │   ├── context/                # Authentication & RBAC state context (with 401 token refresh queue)
│   │   ├── layouts/                # Responsive application layouts
│   │   ├── pages/                  # DashboardPage & WarRoomPage views
│   │   ├── services/               # Typed REST & WebSocket API client layer (api.ts)
│   │   ├── types/                  # Shared TypeScript interfaces (index.ts)
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── tests/                      # Frontend automated unit & integration test suites (5 test files, 69 tests)
│   ├── Dockerfile
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── vite.config.ts
├── data/
│   └── destinations/
│       └── lisbon.json             # Authored Lisbon destination catalog (20 venues, full dietary & pricing coverage)
├── docs/
│   ├── reference/                  # Authoritative 21-page Airbnb PRD specification
│   ├── REQUIREMENTS_ANALYSIS.md    # Complete functional, non-functional & KPI traceability
│   ├── IMPLEMENTATION_ROADMAP.md   # 4-week milestone & verification roadmap
│   ├── DATABASE_DESIGN.md          # ER diagram, PostGIS/pgvector indexes, and migration history
│   ├── API_SPECIFICATION.md        # Comprehensive REST API & WebSocket event contracts
│   ├── ARCHITECTURE.md             # 5-layer system architecture & design decisions
│   ├── PERFORMANCE_BENCHMARKS.md   # Measured benchmark distributions & measurement boundaries
│   └── PROJECT_RETROSPECTIVE.md    # PRD-aligned engineering retrospective & evidence review
├── docker-compose.yml              # Local container stack: Postgres (PostGIS/pgvector), Redis, Backend, Frontend
├── .env.example                    # Environment configuration template (placeholders only, zero secrets)
├── .gitignore
└── README.md
```

---

## 4. Environment Configuration

1. Copy `.env.example` to `.env` at the repository root:
   ```bash
   cp .env.example .env
   ```
2. Update placeholder values in `.env` as required for your environment:
   - `JWT_SECRET_KEY`: Set a secure 256-bit cryptographic key.
   - `DATABASE_URL`: Connection string for PostgreSQL (or SQLite fallback for tests).
   - `REDIS_URL`: Connection string for Redis pub/sub.
   - `LLM_API_KEY`: API key for external hosted LLM provider (optional; deterministic fallback synthesizer runs when omitted).

> **Security Invariant:** Never commit `.env` or real cryptographic secrets to version control.

---

## 5. Installation & Setup Instructions

### Option A — Docker Compose (Containerized Production Target)

> **Note:** Requires Docker and Docker Compose installed on the host machine.

```bash
# Build and start all 4 services (PostgreSQL, Redis, Backend, Frontend)
docker compose up --build
```
- **Backend Health Check**: `http://localhost:8000/api/v1/health`
- **Interactive Swagger Docs**: `http://localhost:8000/api/v1/docs`
- **Frontend Application**: `http://localhost:5173`

---

### Option B — Local Manual Setup (Windows & POSIX)

#### 1. Backend Setup (Python 3.12 + FastAPI)

**POSIX (Linux / macOS):**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 2. Frontend Setup (React 18 + Vite)

```bash
cd frontend
npm install
npm run dev
```
The frontend will start at `http://localhost:5173`.

---

## 6. Testing, Verification & Benchmarks

### 6.1 Frontend Test Suite & Static Quality Audits

The frontend includes **69 automated tests** across 5 test suites covering authentication, token refresh queueing, user dashboard, quick rejoin ticket acquisition, recommendation rails, optimistic interactions, analytics cards, and modal keyboard focus-trap accessibility:

```bash
# Run all 69 frontend automated unit & integration tests
npm --prefix frontend test

# Run TypeScript static typecheck (zero emit)
npm --prefix frontend run typecheck

# Run Vite production asset bundling
npm --prefix frontend run build
```

**Suite Breakdown (69 Tests Total):**
- `tests/auth_and_api_client.test.ts` (11 tests): Auth lifecycle, token rotation, 401 thundering-herd queue, error normalization.
- `tests/dashboard_and_rejoin.test.ts` (10 tests): Categorized trips, profile affinities, single-use ticket security, War Room currency state machine.
- `tests/recommendation_and_interactions.test.ts` (15 tests): Category filtering, anti-spoofing payloads, optimistic rollback, rejection highlights, ISO currency resolution.
- `tests/analytics_visualization.test.ts` (15 tests): Duration, AI usage, conflict lifecycle, exact budget variance, 100% ledger status, ISO currency formatting.
- `tests/analytics_modal.test.ts` (18 tests): Trip ID targeting, focus trap wrapping (Tab/Shift+Tab), Escape dismissal, backdrop click containment, opener focus restoration.

---

### 6.2 Backend Automated Test Suite (Pytest)

The backend test suite covers data models, RBAC authorization, board state transitions, RAG retrieval, 100% constraint compliance, Decimal budget balancing, and trip analytics reconciliation across **14 test modules** (245 tests):

```bash
# Standard / POSIX execution:
cd backend
pytest

# Windows execution (when python is mapped via App Execution Alias or restricted sandboxed shell):
cd backend
& "C:\Users\<User>\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest
```
- **Verified Regression Result (Milestone 6.5 Stage 3):** **245 passed, 1 warning (`StarletteDeprecationWarning` in fastapi testclient) in 106.24s** across all 14 test modules (0 failures, 0 skipped).
- **Historical Regression Baseline:** 245 passed, 1 warning in 14.82s (Milestone 6.3 remediation).
- **Execution Mode:** Uses an isolated, in-memory SQLite test engine (`StaticPool`) so tests execute without requiring a running PostgreSQL or Redis instance. Requires host socket permissions for in-process `TestClient` ASGI dispatch.

---

### 6.3 Performance Benchmarks & Offline Recommendation Evaluation

Reproducible benchmark scripts are located in `backend/scripts/`:

```bash
cd backend

# 1. AI Concierge Multi-Stage Latency Benchmark (Warmup: 5, Samples: 50)
python scripts/benchmark_concierge.py

# 2. Hybrid Recommendation Engine Latency Benchmark (Warmup: 10, Samples: 100)
python scripts/benchmark_recommendations.py

# 3. Offline Recommendation Precision@5 Evaluation (40 users, 480 interactions)
python scripts/evaluate_recommendations.py
```

**Measured Latency Baseline (Historical Scripted Benchmarks):**
- **AI Concierge Deterministic Service P95**: `32.88 ms` (PRD target: `< 3.0 s`)
- **AI Concierge REST Endpoint P95**: `40.28 ms` (PRD target: `< 3.0 s`)
- **AI Concierge WebSocket Round-Trip P95**: `36.14 ms` (PRD target: `< 3.0 s`)
- **Hybrid Recommendation Generation P95**: `17.75 ms` (Mean: `14.33 ms`, PRD SLA: `< 50 ms`)
- **Offline Recommendation Relevance**: **Macro Precision@5 = 0.6100** on synthetic benchmark (PRD target: `≥ 0.60`)

---

## 7. Current Infrastructure Disclosures & Known Limitations

To maintain strict scientific and engineering accuracy, the following environment boundaries and limitations are explicitly disclosed:

1. **Docker & Container Daemons:**
   - The `docker` CLI was not installed in the local sandbox test environment. Consequently, multi-container orchestration (`docker compose up`) and live PostgreSQL/Redis daemon processes were **not live-tested in this local session**.
   - Container configuration (`Dockerfile`, `docker-compose.yml`, `init-extensions.sql`) is authored and syntactically validated for containerized deployment.
2. **Dual-Mode Backend Engine:**
   - The backend was specifically designed with a dual-mode persistence layer: full PostgreSQL 16 + PostGIS + `pgvector` for production deployments, with seamless in-memory SQLite fallbacks for automated test suites and reproducible benchmarks.
3. **Local Windows Execution & Regression Verification:**
   - On Windows, when `python.exe` is referenced through Windows App Execution Aliases, execution inside restricted sandboxed process tokens is blocked by OS alias access restrictions. Directly targeting the installed 64-bit Python binary (`& "C:\...\pythoncore-3.14-64\python.exe" -m pytest`) with socket permissions executed all **245 backend tests across 14 modules** cleanly in 106.24s during Milestone 6.5 Stage 3.
   - All 69 frontend tests across 5 suites passed natively in Node.js (396.05ms) alongside a fresh 87.03 kB gzip production build (13.77s).
4. **Live Multi-Session & Fan-Out Evidence:**
   - PRD Section 12.2 requires proof of two physical browser sessions concurrently synchronizing across a live WebSocket network.
   - Frontend UI verification was performed using contract-accurate mock browser test harnesses. A live multi-client WAN demonstration and 50-client live WebSocket fanout under Redis pub/sub remain an **unverified evidence gap** in this local standalone environment.
5. **Hosted LLM Network Latency:**
   - Deterministic benchmarks evaluate the local RAG, constraint-matching, and grounded synthesis pipeline (< 45ms P95). Real-world hosted LLM API calls (OpenAI/Anthropic) introduce 300ms–2500ms of external network latency depending on remote provider availability.

---

## 8. Documentation References

- [System Architecture Blueprint](docs/ARCHITECTURE.md)
- [REST API & WebSocket Event Specification](docs/API_SPECIFICATION.md)
- [Database Schema & Migration Design](docs/DATABASE_DESIGN.md)
- [Requirements Traceability Matrix](docs/REQUIREMENTS_ANALYSIS.md)
- [Implementation Roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Engineering Retrospective & Evidence Audit](docs/PROJECT_RETROSPECTIVE.md)
- [Benchmark Evidence Audit & Performance Report](docs/BENCHMARK_REPORT.md)
- [Final PRD Acceptance & Compliance Report](docs/FINAL_ACCEPTANCE_REPORT.md)
- [Final Evidence & Verification Index](docs/FINAL_EVIDENCE_INDEX.md)
- [Project Completion & Closure Report](docs/PROJECT_COMPLETION_REPORT.md)
