# TRAVELMATE AI

AI-powered Real-Time Collaborative Trip Planning and Logistics Platform.

> **Official Specification:** Airbnb Product & Platform Engineering PRD v1.0 — *AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine*
> **Track:** Track A — Full-Stack (Python FastAPI + Native WebSockets + React + TypeScript + PostgreSQL/PostGIS + Redis)

---

## 1. Project Overview

**TravelMate AI** is a real-time, multiplayer **Trip War Room** that consolidates collaborative group itinerary planning, exact `Decimal` budget balancing, proactive conflict detection, and grounded AI recommendations into a single synchronized workspace. Co-travelers join shared Trip Rooms via invitation codes, co-edit day-by-day schedules with optimistic concurrency control, discuss plans in live group chat, and query a grounded **AI Travel Concierge** constrained strictly by budget ceilings, dietary requirements, operating hours, and geographic proximity.

---

## 2. Architecture & Technology Stack

- **Frontend**: React 18, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, React Router v6, Lucide Icons
- **Backend API**: Python 3.12+ (verified locally on Python 3.14), FastAPI, Pydantic v2, Uvicorn
- **Real-Time Sync**: Native FastAPI WebSockets (`ConnectionManager` in `backend/app/websocket/manager.py`, keyed by `trip_id`, single-use tickets, per-room monotonic event sequencing, reconnect `trip.sync.state` catch-up)
- **ORM & Migrations**: SQLAlchemy 2.0 + Alembic (5 linear migrations ending at `0005_postgis_spatial`)
- **Database & Spatial Layer**:
  - **Application Runtime (Verified)**: SQLite (local dev & fast automated tests) and PostgreSQL 16 + PostGIS 3.4 (`psycopg` 3 + `geoalchemy2`, executing `ST_DWithin` meter-based radius queries via `backend/app/services/spatial_service.py`, with automatic Haversine fallback on SQLite).
  - **Provisioned Infrastructure (Docker)**: `docker-compose.infrastructure.yml` provisions PostgreSQL 16.15 + PostGIS 3.4.3 + `pgvector` 0.8.6 + Redis 7.2.7.
  - **Not Yet Integrated at Runtime**: `pgvector` semantic vector retrieval (RAG currently runs the 384-dimensional deterministic `LexicalHashingVectorizer` baseline) and Redis Pub/Sub multi-worker WebSocket coordination (WebSockets currently run in-memory in a single backend worker).
- **Authentication & Security**: OAuth2 / JWT (`PyJWT`, access token `≤ 60m` + refresh token rotation), PBKDF2-HMAC-SHA256 password hashing, anti-spoofing identity enforcement, and server-enforced 4-role RBAC (`viewer`, `planner`, `leader`, `admin`).
- **Testing & Quality**:
  - **Backend**: Pytest + FastAPI `TestClient` (`272` tests across `16` modules)
  - **Frontend**: Node.js native test runner (`node --test --experimental-strip-types`, `138` tests across `11` suites), TypeScript (`tsc --noEmit`), Vite production build (`tsc -b && vite build`)

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for system diagrams and pipeline specifications.

---

## 3. Main Application Features

1. **Trip Rooms, Invitations & 4-Tier RBAC**:
   - Create trips (`POST /api/v1/trips`), automatically becoming Trip Leader with an initial `AB-XXXX` invitation code.
   - View, copy, regenerate (`planner` or `viewer` role), and revoke invitations inside the War Room (`TripInvitationPanel`), with strict server-side masking (`AB-****`) for non-leaders.
   - Join existing trips from the Dashboard via the **Join Trip** modal (`POST /api/v1/invitations/join`) with case-insensitive code validation and clear handling for invalid, expired, revoked, full, locked, or duplicate joins.
2. **Real-Time Collaborative Day-by-Day Itinerary Canvas**:
   - Multi-day schedule board (`drafting` → `voting` → `locked`), optimistic concurrency (`position_version` / HTTP `409` server-state absorption), live WebSocket broadcasting (`item.created`, `item.updated`, `item.moved`, `item.deleted`), and single-use WebSocket ticket authentication.
3. **Group Chat & Grounded AI Concierge**:
   - Persisted room chat (`GET/POST /api/v1/trips/{trip_id}/chat`) with real-time WebSocket delivery (`trip.chat.message`), `clientMessageId` deduplication, reconnect catch-up, and server-enforced muting.
   - Grounded AI Concierge (`POST /api/v1/trips/{trip_id}/ai/ask` and WS `trip.ai.ask`) combining lexical retrieval, deterministic hard-constraint filtering (budget ceiling, dietary tag superset, operating hours + 30m transit buffer, proximity radius), 40/30/30 ranking, explicit `venue_*` citations, and transparent disclosure of deterministic vs. live LLM synthesis.
4. **Live Budget Balancing & Proactive Conflict Detection**:
   - Exact `Decimal` even/weighted/custom per-person splits (`GET /api/v1/trips/{trip_id}/budget`), personal headroom monitoring, and real-time schedule-overlap / budget-breach alerts (`GET /api/v1/trips/{trip_id}/conflicts`).
5. **User Dashboard, Hybrid Recommendations & Trip Analytics**:
   - Personal preference profile, categorized Active/Past/Finalized trips, one-click Quick Rejoin, hybrid content + collaborative "Recommended for Your Group" rail, and a 5-card Trip Analytics modal with a verifiable 100% `Decimal` ledger audit receipt.

---

## 4. Prerequisites

- **Python**: 3.12+ (tested on 3.12 and 3.14)
- **Node.js**: 22+ and **npm** 10+
- **Docker Desktop / Docker Engine** (optional for local SQLite development; required for PostgreSQL 16 + PostGIS 3.4 + pgvector + Redis 7.2 infrastructure or containerized builds)
- **Local Ports**:
  - Backend API & WebSocket server: **`8001`** (explicitly avoids port `8000`)
  - Frontend Vite dev server: **`5173`** (proxies `/api` and `/ws` to `localhost:8001`)
  - Isolated Docker PostgreSQL: **`5432`** (loopback `127.0.0.1:5432`)
  - Isolated Docker Redis: **`6379`** (loopback `127.0.0.1:6379`)

---

## 5. Installation Instructions

### Backend Dependencies

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**POSIX (Linux / macOS):**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Frontend Dependencies

```bash
cd frontend
npm install
```

---

## 6. Backend Startup (Port `8001`)

> **Important:** The Vite frontend proxy (`frontend/vite.config.ts`) targets `http://localhost:8001` and `ws://localhost:8001`. Always start the TravelMate AI backend on port **`8001`**, keeping single-worker mode (`--workers 1`, the default for `uvicorn`) so in-memory WebSocket rooms and single-use tickets stay consistent.

**Windows (PowerShell) — using SQLite for quick local development:**
```powershell
cd backend
$env:DATABASE_URL = "sqlite:///./travelmate_dev.db"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

**POSIX (Linux / macOS):**
```bash
cd backend
DATABASE_URL="sqlite:///./travelmate_dev.db" uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

To run against PostgreSQL 16 + PostGIS instead of SQLite, set `DATABASE_URL` in `.env` (or your shell) to your `postgresql+psycopg://...` connection string after running Alembic migrations (Section 9).

---

## 7. Frontend Startup (Port `5173`)

**Windows (PowerShell) & POSIX:**
```bash
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser. Vite automatically proxies `/api/*` → `http://localhost:8001` and `/ws/*` → `ws://localhost:8001`.

---

## 8. Environment Configuration

Environment templates live at the repository root (placeholders only; real `.env*` files are excluded by `.gitignore`):

- `.env.example` — Local application development template
- `.env.infrastructure.example` — Isolated Docker PostgreSQL + Redis infrastructure template
- `.env.production.example` — Production Docker Compose deployment template

### Creating Local Configuration

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**POSIX:**
```bash
cp .env.example .env
```

### Key Variables

| Variable | Scope | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend | `postgresql+psycopg://...` (PostgreSQL/PostGIS) or `sqlite:///./travelmate_dev.db` |
| `JWT_SECRET_KEY` | Backend | Required ≥ 32-byte cryptographic secret for signing JWTs |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Backend | Short-lived access token lifetime (`≤ 60`, enforced by config validator) |
| `ALLOWED_ORIGINS` | Backend | Comma-separated CORS origins (default `http://localhost:5173,http://127.0.0.1:5173`) |
| `LLM_API_KEY` | Backend | Optional hosted OpenAI-compatible LLM key; when blank, runs deterministic grounded synthesis |
| `REDIS_URL` | Backend / Infra | Redis connection URI (provisioned in Docker; reserved for future multi-worker Pub/Sub) |
| `VITE_API_BASE_URL` | Frontend | Defaults to `/api/v1` (proxied to `:8001` by Vite in dev and Nginx in prod) |

> **Security Rule:** Never commit `.env`, `.env.infrastructure`, `.env.production`, API keys, or database passwords.

---

## 9. Database Setup & Alembic Migrations

TravelMate AI uses SQLAlchemy 2.0 models with a **5-revision linear Alembic migration chain** in `backend/alembic/versions/`:

1. `0001_initial_schema` — Core 13 application tables
2. `0002_add_trip_name` — Adds `trips.name`
3. `0003_add_trip_finalized_at` — Adds `trips.finalized_at`
4. `0004_core_schema_parity` — Reconciles 14 check constraints and 23 indexes with ORM definitions
5. `0005_postgis_spatial` *(head)* — Adds `venue_metadata.coordinates` (`POINT`, SRID 4326 on PostgreSQL; nullable `Text` fallback on SQLite) and the GiST expression index `idx_venue_metadata_coordinates_geog_gist`

### Inspect & Apply Migrations (Target an Isolated or New PostgreSQL Database)

**Windows (PowerShell):**
```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<target_db>"
python -m alembic heads
python -m alembic upgrade head
```

**POSIX:**
```bash
cd backend
DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<target_db>" alembic heads
DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<target_db>" alembic upgrade head
```

**Database Capability Matrix (Provisioned vs. Runtime):**

| Component | Docker Infrastructure | Application Runtime Status |
| --- | --- | --- |
| SQLite | N/A (embedded) | Active for local dev & automated test harness (Haversine proximity fallback) |
| PostgreSQL 16 | Provisioned (`16.15`) | Verified via Alembic `0001`–`0005` + `psycopg` 3 driver |
| PostGIS 3.4 | Provisioned (`3.4.3`) | Integrated (`spatial_service.py` `ST_DWithin` + GiST index, verified in `test_postgis_spatial.py`) |
| `pgvector` | Provisioned (`0.8.6`) | **Not yet integrated** into runtime retrieval (uses 384-dim lexical baseline) |
| Redis 7.2 | Provisioned (`7.2.7`) | **Not yet integrated** into WebSocket Pub/Sub or ticket sharing |

---

## 10. Docker Infrastructure Startup

### Isolated PostgreSQL + PostGIS + pgvector + Redis Stack (Recommended for Local Infra)

1. Copy `.env.infrastructure.example` to `.env.infrastructure` and set local dev passwords.
2. Start the isolated infrastructure services (bound strictly to `127.0.0.1`):

```bash
docker compose -f docker-compose.infrastructure.yml --env-file .env.infrastructure up -d
```

3. Verify container health:

```bash
docker ps --filter "name=travelmate-"
```

### Full-Stack Compose Files

- `docker-compose.yml` — Development stack (PostgreSQL/PostGIS, Redis, Backend on `127.0.0.1:8001`, Frontend on `:5173`).
- `docker-compose.prod.yml` — Production-oriented stack (PostgreSQL/PostGIS, authenticated Redis with `REDISCLI_AUTH` healthcheck, hardened non-root single-worker FastAPI on `127.0.0.1:8001`, Nginx SPA + reverse proxy on `:80`). Validate with:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production.example config
```

---

## 11. Running Backend Tests

Backend tests run against an isolated in-memory SQLite database (`StaticPool`), requiring no external DB or Redis daemon.

**Windows (PowerShell):**
```powershell
python -m pytest backend/tests -q
```
*(If Windows App Execution Aliases block `python`, invoke your installed 64-bit Python binary directly, e.g. `& "C:\Users\<User>\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest backend/tests -q`.)*

**POSIX:**
```bash
pytest backend/tests -q
```

- **Verified Full Regression Count**: **272 passed** across 16 test modules (including PostGIS spatial tests, invitation/RBAC tests, AI Concierge QA, conflict/budget Decimal tests, real-time WebSocket tests, and analytics reconciliation).

---

## 12. Running Frontend Tests

Frontend tests use Node.js's built-in test runner (`node --test --experimental-strip-types`):

```bash
cd frontend
npm test
```

- **Verified Full Regression Count**: **138 passed** across 11 suites (auth/token refresh, dashboard/rejoin, recommendations/interactions, analytics visualization & modal accessibility, trip creation, itinerary canvas, responsive navigation, War Room live panels, Group Chat & AI Concierge, and Invitations & Join-by-Code).

---

## 13. TypeScript Validation

```bash
cd frontend
npm run typecheck
```

Runs `tsc --noEmit` with strict mode enabled (**0 errors**).

---

## 14. Production Build

```bash
cd frontend
npm run build
```

Runs `tsc -b && vite build`, emitting production assets to `frontend/dist/`.

---

## 15. API Documentation & Health Endpoints

When the backend is running on port `8001`:

- **Swagger UI**: `http://127.0.0.1:8001/api/v1/docs`
- **ReDoc**: `http://127.0.0.1:8001/api/v1/redoc`
- **OpenAPI Schema**: `http://127.0.0.1:8001/api/v1/openapi.json`
- **System Health**: `http://127.0.0.1:8001/api/v1/health`
- **Liveness Probe**: `http://127.0.0.1:8001/api/v1/health/live`
- **Readiness Probe**: `http://127.0.0.1:8001/api/v1/health/ready`

Full contract reference: [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md).

---

## 16. WebSocket Functionality

- **Endpoint**: `ws://127.0.0.1:8001/api/v1/ws/trips/{trip_id}?ticket=<single-use-ticket>` (proxied via `/api` with `ws: true` on Vite `:5173`, and via `location /api/v1/ws/` on Nginx `:80`).
- **Authentication**: Clients request a short-lived (60s), single-use ticket via `POST /api/v1/trips/{trip_id}/ws-ticket` using their Bearer JWT so access tokens never appear in WebSocket query strings.
- **Supported Events**: Presence (`trip.presence.update`), board mutations (`item.created`, `item.updated`, `item.moved`, `item.deleted`, `item.locked`), chat (`trip.chat.message`), AI Concierge (`trip.ai.ask` / `trip.ai.suggestion`), conflict/budget notices, and reconnect catch-up (`trip.sync.state` returning committed board state and `recentChat`).
- **Worker Constraint**: `ConnectionManager` stores active sockets, room sequences, and single-use tickets **in process memory**. Production and local deployments **must run with `--workers 1`** until Redis Pub/Sub and shared ticket storage are implemented.

---

## 17. Known Limitations

1. **Single-Worker WebSocket Scope**: Multi-worker horizontal scaling (`--workers > 1`) is **not** supported yet because `ConnectionManager` is process-local (no Redis Pub/Sub fan-out or Redis-backed WS ticket store yet). `backend/Dockerfile.prod` is explicitly pinned to `--workers 1` to prevent split-brain WebSocket rooms and ticket mismatches.
2. **Deterministic Grounded Concierge Default**: When `LLM_API_KEY` is omitted, the AI Concierge uses its deterministic grounded synthesizer and labels responses honestly as **Deterministic Grounded Mode** in the UI. Live external LLM calls require configuring `LLM_API_KEY` and incur external network latency.
3. **Lexical RAG Baseline (No Runtime `pgvector` Yet)**: Although `pgvector 0.8.6` is provisioned in `docker-compose.infrastructure.yml`, runtime retrieval uses the 384-dimensional `LexicalHashingVectorizer` baseline rather than database-side `pgvector` HNSW/IVFFlat queries.
4. **Catalog Seed Scope**: The repository ships with an authored 20-venue Lisbon dataset (`data/destinations/lisbon.json`). Additional destinations require ingestion via the admin catalog ingestion endpoint/scripts.
5. **Pre-8.4.5 SQLite Databases**: `Venue.coordinates` is marked `deferred=True` in the SQLAlchemy ORM so legacy SQLite files without the `0005_postgis_spatial` column continue operating cleanly via Haversine fallback.

---

## 18. Current Development vs. Production Readiness

| Area | Status | Notes |
| --- | --- | --- |
| Core End-to-End App Flows (Auth, RBAC, Trips, Invitations, Join-by-Code, Itinerary Canvas, Group Chat, Grounded AI Concierge, Budget, Conflicts, Recommendations, Analytics) | **Ready for Submission & Live Demo** | Verified by 272 backend tests, 138 frontend tests, 0 TS errors, clean Vite build, and live two-user browser verification across desktop & mobile (`1280×800`, `375×812`, `320×640`). |
| PostgreSQL 16 + PostGIS 3.4 Schema & Spatial Queries | **Verified in Isolated Docker Infra** | Alembic `0001`–`0005` + `ST_DWithin` GiST index verified on PostgreSQL 16.15 / PostGIS 3.4.3. |
| Single-Node Containerized Deployment (`--workers 1`) | **Ready with Single-Worker Constraint** | Hardened non-root backend image, Nginx reverse proxy, authenticated Redis healthcheck, and port `8001` consistency verified. |
| Multi-Worker Horizontal Scaling & Semantic Vector Search | **Deferred Post-Submission** | Requires Redis Pub/Sub + shared WS ticket store and `pgvector` retrieval wiring (deliberately not claimed as complete). |

---

## Documentation Index

- [System Architecture](docs/ARCHITECTURE.md)
- [REST API & WebSocket Specification](docs/API_SPECIFICATION.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [Requirements Analysis](docs/REQUIREMENTS_ANALYSIS.md)
- [Benchmark Report](docs/BENCHMARK_REPORT.md)
- [Project Retrospective](docs/PROJECT_RETROSPECTIVE.md)
