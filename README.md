# TRAVELMATE AI

AI-powered Real-Time Collaborative Trip Planning and Logistics Platform.

> **Official Specification:** Airbnb Product & Platform Engineering PRD — *AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine*
> **Selected Track:** Track A — Full-Stack (Option C: Python FastAPI + Native WebSockets + React + PostgreSQL)

---

## 1. Project Overview

**TravelMate AI** is a real-time, multiplayer **Trip War Room** designed to eliminate fragmented group trip planning across spreadsheets and chat threads. Co-travelers collaborate concurrently on a synchronized day-by-day itinerary canvas, run live timed votes on contested slots, balance group budgets with 100% deterministic accuracy, and query a grounded **AI Travel Concierge** powered by Retrieval-Augmented Generation (RAG) and deterministic hard-constraint filtering (budget ceiling, dietary tags, operating hours, and PostGIS geospatial proximity).

### Core Epics & Capabilities
1. **Epic 1 — Real-Time Collaborative Trip Board & War Room**:
   - Room creation, invite codes (`AB-XXXX`), capacity limits, and 4-tier RBAC (`viewer`, `planner`, `leader`, `admin`).
   - Authoritative board state machine (`drafting` → `voting` → `locked`) with lock-free optimistic concurrency (`position_version`) and `< 100ms` WebSocket sync drift.
   - Real-time group chat, typing indicators, reactions, presence tracking, and deterministic Leader disconnect handling.
2. **Epic 2 — Live AI Concierge & Logistics Engine**:
   - Deterministic hard-constraint matcher enforcing **Budget Ceiling**, **Dietary Tag Superset**, **Operating Hours (+ 30m transit buffer)**, and **Geospatial Proximity (`<= 2 km` default via PostGIS)**.
   - Weighted candidate ranking (**40% proximity + 30% rating + 30% budget headroom**) and grounded RAG Q&A (`pgvector`) citing source venue metadata (`suggestedVenueId`, `sourceEvents`).
   - Proactive `< 1s` schedule overlap and budget breach conflict detection, plus contested-slot timed voting.
3. **Epic 3 — User Dashboard, Recommendations & Co-Traveler Analytics**:
   - Hybrid content-based + collaborative filtering recommendation engine (`Precision@5 >= 0.60`).
   - 100%-accurate `Decimal` budget-balancing engine (even & weighted splits), post-trip session analytics, and validated Admin venue dataset upload.

---

## 2. Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router v6, Lucide Icons
- **Backend**: Python 3.12, FastAPI, Pydantic v2, Uvicorn
- **Real-Time Sync**: Native FastAPI WebSockets (`ConnectionManager` + Redis Pub/Sub ready)
- **Database & Spatial**: PostgreSQL 16 + PostGIS (`geoalchemy2`)
- **Vector Search & AI**: `pgvector` + Grounded RAG & Deterministic Constraint Engine
- **ORM & Migrations**: SQLAlchemy 2.0 + Alembic
- **Caching**: Redis 7
- **Authentication & Security**: OAuth2 / JWT (`PyJWT`, `<= 60m` access token + refresh flow) + 4-Role RBAC (`viewer`, `planner`, `leader`, `admin`)
- **Testing**: Pytest, FastAPI `TestClient`, `httpx`
- **Containerization**: Docker & Docker Compose

---

## 3. Repository Structure

```text
travelmate-ai/
├── backend/
│   ├── alembic/                    # Alembic migration environment & versions
│   ├── app/
│   │   ├── api/v1/                 # Versioned REST endpoints (/api/v1/health, etc.)
│   │   ├── core/                   # Environment config, JWT/RBAC, exception handlers
│   │   ├── database/               # SQLAlchemy 2.0 Base, engine, and session dependency
│   │   ├── models/                 # SQLAlchemy ORM models
│   │   ├── schemas/                # Pydantic v2 request/response models
│   │   ├── services/               # Domain & business logic services
│   │   ├── websocket/              # Native FastAPI WebSocket ConnectionManager
│   │   ├── ai_engine/
│   │   │   ├── rag/                # Dataset ingestion & pgvector retrieval
│   │   │   ├── concierge/          # Grounded Q&A synthesis & citation formatter
│   │   │   ├── constraints/        # Hard constraint matcher & 40/30/30 ranker
│   │   │   ├── conflict_detection/ # Real-time schedule & budget conflict detector
│   │   │   └── recommendations/    # Hybrid content + collaborative filtering model
│   │   ├── utils/                  # Geospatial, time-window, and Decimal helpers
│   │   └── main.py                 # FastAPI application factory & entry point
│   ├── docker/
│   │   └── init-extensions.sql     # PostGIS & pgvector initialization script
│   ├── tests/                      # Pytest automated test suite
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/             # Reusable UI components (Navbar, etc.)
│   │   ├── context/                # Authentication & RBAC state context
│   │   ├── layouts/                # Responsive application layouts
│   │   ├── pages/                  # Dashboard & Trip War Room views
│   │   ├── services/               # Typed REST & WebSocket API client layer
│   │   ├── types/                  # Shared TypeScript interfaces
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── Dockerfile
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── vite.config.ts
├── data/
│   └── destinations/
│       └── lisbon.json             # Sample destination venue/transit/weather dataset
├── docs/
│   ├── reference/                  # Authoritative 21-page Airbnb PRD specification
│   ├── REQUIREMENTS_ANALYSIS.md    # Complete functional, non-functional & KPI traceability
│   ├── IMPLEMENTATION_ROADMAP.md   # 4-week milestone & verification roadmap
│   ├── DATABASE_DESIGN.md          # ER diagram, PostGIS/pgvector indexes & concurrency
│   ├── API_SPECIFICATION.md        # REST API & WebSocket event envelope contracts
│   └── ARCHITECTURE.md             # 5-layer system architecture & design decisions
├── docker-compose.yml              # Local stack: Postgres (PostGIS/pgvector), Redis, Backend, Frontend
├── .env.example                    # Environment configuration template (placeholders only)
├── .gitignore
└── README.md
```

---

## 4. Environment Configuration

1. Copy `.env.example` to `.env` at the repository root:
   ```bash
   cp .env.example .env
   ```
2. Update placeholder values in `.env` (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `LLM_API_KEY`).
   > **Security Note:** Never commit `.env` or real secrets to version control.

---

## 5. Installation & Development Commands

### Option A — Docker Compose (Full Local Stack)
```bash
docker compose up --build
```
- **Backend API**: `http://localhost:8000/api/v1/health`
- **Swagger UI Docs**: `http://localhost:8000/api/v1/docs`
- **Frontend UI**: `http://localhost:5173`

### Option B — Local Manual Setup

#### 1. Backend (Python FastAPI)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 2. Run Backend Tests (Pytest)
```bash
cd backend
pytest
```

#### 3. Frontend (React + TypeScript + Vite)
```bash
cd frontend
npm install
npm run dev
```

#### 4. Frontend Typecheck & Production Build
```bash
cd frontend
npm run typecheck
npm run build
```

---

## 6. Architecture & Specification Documentation

- [Requirements Analysis](docs/REQUIREMENTS_ANALYSIS.md)
- [Implementation Roadmap (4-Week Plan)](docs/IMPLEMENTATION_ROADMAP.md)
- [Database Design (PostgreSQL + PostGIS + pgvector)](docs/DATABASE_DESIGN.md)
- [API & WebSocket Specification](docs/API_SPECIFICATION.md)
- [System Architecture](docs/ARCHITECTURE.md)
