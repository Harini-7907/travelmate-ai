<!-- ========================================================================
     TRAVELMATE AI — FINAL COLLEGE PROJECT REPORT
     Prepared directly from verified repository artifacts, official 21-page
     Airbnb PRD v1.0, and read-only final acceptance audit evidence.
     ======================================================================== -->

# CHAPTER 1 — TITLE PAGE

<div align="center">

## **[INSERT INSTITUTION / UNIVERSITY NAME]**
### **[INSERT DEPARTMENT NAME, e.g., Department of Computer Science and Engineering]**

---

# **TRAVELMATE AI**
## **AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine**

*A Final Project Report Submitted in Partial Fulfillment of the Requirements for the Degree of*  
**[INSERT DEGREE NAME, e.g., Bachelor of Engineering / Bachelor of Technology in Computer Science and Engineering]**

---

### **Submitted By**
**[INSERT STUDENT FULL NAME]**  
**Register / Roll Number:** `[INSERT ROLL NUMBER]`

### **Under the Guidance of**
**[INSERT PROJECT GUIDE NAME]**  
**[INSERT GUIDE DESIGNATION, e.g., Assistant Professor / Associate Professor]**  
**[INSERT DEPARTMENT NAME]**

---

**Project Specification Track:** Track A — Full-Stack (Option C: Python FastAPI, Native WebSockets, React, TypeScript, PostgreSQL / PostGIS)  
**Academic Year:** `[INSERT ACADEMIC YEAR, e.g., 2025–2026]`  
**Month & Year of Submission:** `[INSERT MONTH & YEAR]`

</div>

---

# CHAPTER 2 — CERTIFICATE

> **[PLACEHOLDER — INSERT OFFICIAL INSTITUTIONAL CERTIFICATE ON COLLEGE LETTERHEAD]**

This is to certify that the project report entitled **"TravelMate AI — AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine"** is a bona fide record of the original work carried out by **[INSERT STUDENT FULL NAME]** (`[INSERT ROLL NUMBER]`) in partial fulfillment of the requirements for the award of the degree of **[INSERT DEGREE NAME]** in **[INSERT DEPARTMENT NAME]** at **[INSERT INSTITUTION / UNIVERSITY NAME]** during the academic year **[INSERT ACADEMIC YEAR]**.

| Role | Name & Designation | Signature & Date |
| :--- | :--- | :--- |
| **Project Guide** | `[INSERT GUIDE NAME, DESIGNATION]` | `_______________________` |
| **Head of Department** | `[INSERT HOD NAME, DESIGNATION]` | `_______________________` |
| **Internal Examiner** | `[INSERT INTERNAL EXAMINER]` | `_______________________` |
| **External Examiner** | `[INSERT EXTERNAL EXAMINER]` | `_______________________` |

**Institutional Seal:** `[INSERT SEAL]`

---

# CHAPTER 3 — DECLARATION

> **[PLACEHOLDER — STUDENT DECLARATION]**

I, **[INSERT STUDENT FULL NAME]** (`[INSERT ROLL NUMBER]`), hereby declare that the project work entitled **"TravelMate AI — AI Trip War Room: Collaborative Group Itinerary Canvas & Real-Time Logistics Engine"** submitted to **[INSERT INSTITUTION / UNIVERSITY NAME]** in partial fulfillment of the requirements for the degree of **[INSERT DEGREE NAME]** is an authentic record of my independent engineering work carried out under the supervision of **[INSERT PROJECT GUIDE NAME]**.

I further declare that this report accurately distinguishes implemented and empirically verified capabilities from partially implemented features and provisioned-only infrastructure components, and that the work contained herein has not been submitted previously to any other university or institution for the award of any degree or diploma.

**Place:** `[INSERT CITY]`  
**Date:** `[INSERT DATE]`  
**Signature of Student:** `_______________________`  
**Name:** `[INSERT STUDENT FULL NAME]`

---

# CHAPTER 4 — ACKNOWLEDGEMENT

> **[PLACEHOLDER — PERSONALIZE ACKNOWLEDGEMENTS BEFORE PRINTING]**

I express my sincere gratitude to **[INSERT PRINCIPAL / DIRECTOR NAME]**, Principal of **[INSERT INSTITUTION NAME]**, and **[INSERT HOD NAME]**, Head of the Department of **[INSERT DEPARTMENT NAME]**, for providing the academic environment and computational resources required to complete this project.

I am deeply indebted to my project guide, **[INSERT PROJECT GUIDE NAME]**, **[INSERT DESIGNATION]**, for continuous technical guidance, critical design reviews, and encouragement throughout the design, implementation, and verification phases of **TravelMate AI**.

I also thank the faculty members, laboratory staff, peers, and family members whose constructive feedback and support helped refine the architecture, test coverage, and documentation of this system.

**[INSERT STUDENT FULL NAME]**

---

# CHAPTER 5 — ABSTRACT

Group travel planning commonly fragments across spreadsheets, messaging applications, shared links, and manual cost calculations, leading to conflicting schedules, untracked budget overruns, and recommendations that violate participants' dietary or financial constraints. **TravelMate AI** addresses these challenges by implementing a full-stack, real-time collaborative **Trip War Room** modeled on the 21-page *Airbnb Product & Platform Engineering PRD v1.0 (Track A — Full-Stack, Option C)*.

The platform combines a **Python FastAPI** backend, a native **WebSocket** synchronization gateway, a **React 18 + TypeScript + Vite** responsive client, **SQLAlchemy 2.0** with a 5-revision **Alembic** schema chain, and **PostgreSQL 16 + PostGIS 3.4** spatial query support alongside SQLite compatibility for local development and automated testing. Core verified capabilities include JWT authentication with short-lived access tokens and refresh rotation, server-enforced four-tier Role-Based Access Control (`viewer`, `planner`, `leader`, `admin`), Trip Room creation and role-aware invitation/join-by-code workflows, a day-by-day collaborative itinerary canvas with optimistic concurrency control (`position_version`), persisted real-time group chat, a grounded **AI Travel Concierge** combining a 384-dimensional lexical retrieval baseline with deterministic hard-constraint filtering (budget ceiling, strict dietary tag superset, operating hours with 30-minute transit buffer, and PostGIS `ST_DWithin` / Haversine proximity) and 40/30/30 weighted ranking, cent-exact `Decimal` budget balancing, proactive schedule and budget conflict detection, a hybrid content-plus-collaborative recommendation rail (`Macro Precision@5 = 0.6100`), and a five-card Trip Analytics modal with verifiable 100% ledger reconciliation.

The finished system was rigorously evaluated through **272 passing backend automated tests** (16 modules), **138 passing frontend tests** (11 suites), **0 TypeScript compiler errors**, a clean Vite production bundle, isolated PostgreSQL 16.15 + PostGIS 3.4.3 migration and spatial query verification, and live two-user browser verification across desktop (`1280 × 800`), mobile (`375 × 812`), and small mobile (`320 × 640`) viewports. Against **49 extracted PRD requirements** (**47 applicable**, 2 not applicable to Track A Option C), TravelMate AI achieved **31 fully implemented and verified**, **7 implemented but partially verified**, **7 partially implemented**, and **2 not implemented**, corresponding to a **weighted implementation completion of 87.66%**, a **weighted verification completion of 75.02%**, and a **blended weighted PRD completion of 83.35%**. Architectural boundaries—specifically single-worker in-memory WebSocket state, deterministic lexical retrieval without runtime `pgvector` integration, provisioned-only Redis infrastructure without runtime Pub/Sub, and deterministic grounded Concierge synthesis when no external LLM key is configured—are explicitly documented.

**Keywords:** Collaborative Trip Planning, Real-Time WebSockets, Optimistic Concurrency Control, Grounded RAG, Deterministic Constraint Filtering, Exact Decimal Budget Balancing, PostGIS Spatial Queries, Role-Based Access Control.

---

# CHAPTER 6 — TABLE OF CONTENTS

- **Chapter 1** — Title Page
- **Chapter 2** — Certificate
- **Chapter 3** — Declaration
- **Chapter 4** — Acknowledgement
- **Chapter 5** — Abstract
- **Chapter 6** — Table of Contents (including List of Figures and List of Tables)
- **Chapter 7** — Introduction
- **Chapter 8** — Problem Statement
- **Chapter 9** — Objectives
- **Chapter 10** — Existing System and Its Limitations
- **Chapter 11** — Proposed System
- **Chapter 12** — Requirements Analysis
- **Chapter 13** — System Architecture
- **Chapter 14** — Technology Stack and Justification
- **Chapter 15** — Database Design and Data Models
- **Chapter 16** — Backend Design and API Architecture
- **Chapter 17** — Frontend Design and User Interface
- **Chapter 18** — Authentication, Authorization and RBAC
- **Chapter 19** — Real-Time Collaboration and WebSocket Architecture
- **Chapter 20** — AI Concierge and Recommendation Engine
- **Chapter 21** — Constraint Detection, Budget Management and Conflict Handling
- **Chapter 22** — Spatial Search and PostGIS Integration
- **Chapter 23** — Testing Methodology and Results
- **Chapter 24** — Implementation and Demonstration Evidence
- **Chapter 25** — PRD Acceptance and Requirement Traceability
- **Chapter 26** — Limitations and Known Gaps
- **Chapter 27** — Future Enhancements
- **Chapter 28** — Conclusion
- **Chapter 29** — References
- **Chapter 30** — Appendix: Important APIs, Test Evidence and Supporting Material

### List of Figures
- **Figure 1** — Five-Layer System Architecture and Runtime vs. Provisioned Infrastructure Boundaries (Chapter 13)
- **Figure 2** — Relational Database Entity-Relationship Diagram (Chapter 15)
- **Figure 3** — Authenticated REST Request & Single-Use WebSocket Ticket Handshake Sequence (Chapter 18)
- **Figure 4** — Two-User Real-Time Collaboration, Group Chat & Optimistic Concurrency Flow (Chapter 19)
- **Figure 5** — Seven-Step Grounded AI Concierge Orchestration Pipeline (Chapter 20)
- **Figure 6** — Grounded AI Concierge Panel with Deterministic Grounded Mode Disclosure and Venue Citations (Chapter 24)
- **Figure 7** — Invited Co-Traveler (`PLANNER`) War Room Demonstrating RBAC-Masked Invitation Code and 2-Participant Budget (Chapter 24)
- **Figure 8** — Trip Leader War Room Demonstrating Live Cross-Context WebSocket Chat Delivery and Recommendation Rail (Chapter 24)
- **Figure 9** — Persisted Group Chat Feed, Deduplicated Messaging, and Proactive Conflict Detector Panel (Chapter 24)
- **Figure 10** — Mobile (`375 × 812`) and Small Mobile (`320 × 640`) Responsive Views *(Optional Insertion Placeholder, Chapter 24)*

### List of Tables
- **Table 1** — Comparative Analysis: Conventional Trip Planning Tools vs. TravelMate AI (Chapter 10)
- **Table 2** — PRD Key Performance Indicators (KPIs) and Verified Status (Chapter 12)
- **Table 3** — Technology Stack Selection, Justification, and Runtime Status (Chapter 14)
- **Table 4** — Core Database Tables and Functional Responsibilities (Chapter 15)
- **Table 5** — Linear Alembic Migration History (`0001`–`0005`) (Chapter 15)
- **Table 6** — Core Backend REST API Endpoint Summary (`/api/v1`) (Chapter 16)
- **Table 7** — Frontend Architecture and Key Components (Chapter 17)
- **Table 8** — Server-Enforced Four-Tier RBAC Permission Matrix (Chapter 18)
- **Table 9** — Hybrid Recommendation Engine Offline Evaluation Comparison (Chapter 20)
- **Table 10** — Verified Automated Test, Typecheck, Build, and Configuration Validation Results (Chapter 23)
- **Table 11** — AI Concierge Multi-Stage Scripted Benchmark Distributions (Chapter 23)
- **Table 12** — Audited 21-Page PRD Weighted Acceptance Scorecard and Intermediate Domain Contributions (Chapter 25)
- **Table 13** — Summary Traceability of All 49 Extracted PRD Requirements (Chapter 25)
- **Table 14** — Ranked Limitations and Remaining Gaps Inventory (Chapter 26)

---

# CHAPTER 7 — INTRODUCTION

Coordinating multi-person travel requires simultaneous alignment across schedules, shared budgets, dietary restrictions, geographic feasibility, and participant preferences. Despite widespread digitization of individual booking flows, collaborative pre-trip planning remains largely manual and asynchronous. Travelers frequently maintain disconnected documents—a spreadsheet for expenses, a chat group for discussion, and separate browser bookmarks for candidate restaurants or activities—without a shared, constraint-aware source of truth.

**TravelMate AI** was engineered to solve this coordination problem as a single, integrated full-stack web application following **Track A (Full-Stack), Option C (Python FastAPI + Native WebSockets + React + TypeScript + PostgreSQL / PostGIS)** of the official 21-page *Airbnb Product & Platform Engineering PRD v1.0*. Rather than presenting static mockups or isolated scripts, TravelMate AI provides a complete multi-user workflow: users register and authenticate, create or join Trip Rooms via invitation codes, co-edit a synchronized day-by-day itinerary canvas, exchange real-time chat messages, query a grounded AI Travel Concierge that enforces deterministic hard constraints over an authored Lisbon destination catalog (`20` structured venues), track exact `Decimal` per-person budget splits, inspect proactive schedule and budget conflict alerts, browse dynamically updated hybrid recommendations, and audit completed or active planning sessions through a five-card analytics dashboard.

Equally important to the engineering rigor of this project is transparent boundary reporting. Throughout this report, implemented and empirically verified capabilities are strictly separated from partially implemented features and provisioned-only infrastructure components (such as Docker-provisioned `pgvector` and Redis services that are not yet wired into runtime application queries or multi-worker Pub/Sub).

---

# CHAPTER 8 — PROBLEM STATEMENT

Existing collaborative travel planning workflows suffer from five interrelated structural deficiencies identified in Section 1.1 of the official PRD:

1. **Fragmented Planning Surfaces:** Itinerary drafts, expense spreadsheets, and participant discussions live in separate tools, preventing co-travelers from seeing a unified, live representation of the trip.
2. **Silent Concurrent Edit Conflicts:** When two participants attempt to reschedule or modify the same itinerary activity simultaneously, naive CRUD systems silently overwrite one user's change without surfacing an explicit version conflict or authoritative state reconciliation.
3. **Error-Prone Manual Budget Math:** Recalculating even or weighted per-person shares after every schedule change is tedious, and floating-point approximations (`float`) introduce penny-rounding drift where individual shares fail to sum cleanly to total expenditure.
4. **Delayed Conflict Discovery:** Overlapping activity time slots, insufficient transit buffers between consecutive venues, and personal or group budget ceiling breaches are typically discovered late rather than flagged automatically as items are pinned.
5. **Ungrounded, Constraint-Blind AI Suggestions:** Generic conversational AI interfaces frequently hallucinate nonexistent venues, prices, or opening hours, and fail to enforce strict group-level constraints—such as ensuring a restaurant satisfies *every* attending traveler's dietary tags while remaining within the group's tightest per-person budget ceiling and geographic proximity radius.

---

# CHAPTER 9 — OBJECTIVES

The engineering objectives of **TravelMate AI** are directly aligned with Sections 1.2, 1.3, 4.1, and 6 of the official PRD:

1. **Deliver a Real-Time Collaborative Trip War Room:** Build a synchronized day-by-day itinerary canvas supporting trip creation, role-scoped invitation codes, join-by-code onboarding, optimistic concurrency (`position_version`), and live WebSocket synchronization across concurrent user sessions.
2. **Enforce Deterministic Hard-Constraint AI Grounding:** Implement a seven-step AI Concierge pipeline where deterministic filtering (budget ceiling, strict dietary tag superset, operating hours with 30-minute transit buffer, and proximity radius) and 40/30/30 weighted ranking strictly govern candidate eligibility before answer synthesis, guaranteeing 100% constraint compliance and explicit `venue_*` source citations.
3. **Guarantee 100% Exact Budget Reconciliation:** Eliminate floating-point drift by executing all group budget calculations, even/weighted/custom splits, headroom checks, and post-trip ledger audits using exact Python `Decimal` arithmetic.
4. **Provide Proactive Conflict Detection and Personalization:** Automatically detect schedule overlaps and budget ceiling breaches on itinerary changes, serve a hybrid content-plus-collaborative recommendation rail (`Precision@5 >= 0.60`), and expose a five-card session analytics modal.
5. **Enforce Server-Side Security and Four-Tier RBAC:** Protect HTTP REST and WebSocket entry points using short-lived JWT access tokens (`<= 60 minutes`), refresh rotation, single-use WebSocket handshake tickets, PBKDF2-HMAC-SHA256 password hashing, anti-spoofing identity checks, and server-enforced roles (`viewer`, `planner`, `leader`, `admin`).
6. **Validate Spatial Indexing and Full-Stack Quality Empirically:** Verify PostgreSQL 16 + PostGIS 3.4 `ST_DWithin` spatial queries and GiST indexing on isolated Docker infrastructure, maintain comprehensive backend and frontend automated test suites, and confirm two-user real-time collaboration across desktop and mobile viewports.

---

# CHAPTER 10 — EXISTING SYSTEM AND ITS LIMITATIONS

Conventional tools used for group travel planning generally fall into three categories: shared documents/spreadsheets, consumer chat applications, and single-owner travel itinerary portals. Table 1 summarizes their architectural limitations relative to the requirements of a real-time constraint-aware Trip War Room.

**Table 1: Comparative Analysis — Conventional Trip Planning Tools vs. TravelMate AI**

| Evaluation Criterion | Spreadsheets & Shared Docs | Group Messaging Apps | Single-Owner Travel Apps | TravelMate AI (Proposed System) |
| :--- | :--- | :--- | :--- | :--- |
| **Live Multiplayer Itinerary Canvas** | Generic grid; no schedule semantics or item lifecycle | None (linear text scroll) | Single-owner edits; others view-only | Synchronized day-by-day board with `drafting`/`voting`/`locked` stages and `position_version` conflict detection |
| **Concurrent Edit Protection** | Cell-level overwrite without domain rules | Not applicable | Not supported | Deterministic optimistic concurrency (`expectedVersion`, HTTP `409` + server state absorption) |
| **Budget Split Accuracy** | Manual formulas prone to human & float drift | Manual mental arithmetic | Basic totals without group ceilings | 100% exact `Decimal` even/weighted/custom splits with personal & group headroom monitoring |
| **Proactive Conflict Detection** | None | None | Rare or static only | Automated schedule-overlap and budget-breach detector refreshing on itinerary mutations |
| **Grounded Constraint-Aware AI** | None | Generic chatbots prone to hallucination | Unconstrained editorial lists | Hard-constraint filter (budget, dietary superset, hours + 30m buffer, proximity) + explicit `venue_*` citations |
| **Access Control (RBAC)** | Coarse edit/view link | Flat membership | Owner vs. viewer only | Server-enforced 4-tier RBAC (`viewer`, `planner`, `leader`, `admin`) across HTTP and WebSockets |

---

# CHAPTER 11 — PROPOSED SYSTEM

**TravelMate AI** introduces a unified, full-stack **AI Trip War Room** designed around a strict separation between real-time synchronization, deterministic domain logic, and grounded AI recommendation synthesis.

### Key Capabilities of the Proposed System
1. **Role-Aware Trip Room Onboarding:** Trip creators automatically assume the `leader` role and receive a unique `AB-XXXX` invitation code. Leaders view, copy, regenerate (scoped to `planner` or `viewer`), and revoke invitation codes inside the War Room (`TripInvitationPanel`), while non-leaders see server-masked codes (`AB-****`). Invited travelers enter codes via the Dashboard **Join Trip** modal (`JoinTripModal`) with case-insensitive validation and clear error guidance for invalid, expired, revoked, full, locked, or duplicate joins.
2. **Synchronized War Room Canvas & Group Chat:** Authenticated members co-edit a multi-day itinerary board (`DayByDayCanvas`) connected via single-use ticket WebSockets (`/api/v1/ws/trips/{trip_id}`), backed by persisted real-time group chat (`ChatAndConciergePanel`) with `clientMessageId` deduplication and `trip.sync.state` reconnect catch-up.
3. **Grounded AI Concierge with Honest Synthesis Transparency:** Participants ask natural-language questions (with optional category and EUR budget ceiling filters). The backend enforces group-wide hard constraints, ranks eligible catalog venues via the 40/30/30 formula, persists the answer to `chat_messages`, broadcasts `trip.ai.suggestion`, and renders explicit `venue_*` citation pills alongside an explicit synthesis mode badge (`Deterministic Grounded Mode` when no external LLM key is configured, or `Grounded LLM` when an external provider is enabled).
4. **Live Budget Balancing, Conflict Detection, Recommendations & Analytics:** Every itinerary mutation refreshes the `Decimal` Budget Summary (`BudgetSummaryPanel`) and Proactive Conflict Detector (`ConflictDetectorPanel`). Outside or within trips, users interact with a personalized Dashboard (`DashboardPage`), a dynamically updating Hybrid Recommendation Rail (`RecommendationRail`), and an accessible five-card Trip Analytics Modal (`AnalyticsModal`) containing a 100% reconciled budget ledger receipt.

---

# CHAPTER 12 — REQUIREMENTS ANALYSIS

All functional, architectural, security, performance, and deliverable requirements were extracted from the complete 21-page Airbnb PRD v1.0 and mapped against the repository in `FINAL_PRD_ACCEPTANCE_MATRIX.md`.

### 12.1 Functional Scope by PRD Epic
- **Epic 1 — Real-Time Collaborative Trip Board & War Room (PRD Weight: 25%):** Covers Trip Room creation and invitation/join flows (`FR-1.1`), per-item lifecycle state machine (`FR-1.2`), optimistic concurrency updates (`FR-1.3`), persisted real-time group chat (`FR-1.4`), presence and reconnect resync (`FR-1.5`), deterministic leader disconnect handling (`FR-1.6`), and leader moderation controls (`FR-1.7`).
- **Epic 2 — Live AI Concierge & Logistics Engine (PRD Weight: 30%):** Covers deterministic hard-constraint filtering across budget ceilings (`FR-2.1`), dietary tag supersets (`FR-2.2`), operating hours with transit buffer (`FR-2.3`), and geographic proximity (`FR-2.4`); 40/30/30 candidate ranking (`FR-2.5`); destination dataset ingestion (`FR-2.6`); grounded conversational RAG Q&A (`FR-2.7`); proactive conflict detection (`FR-2.8`); contested-slot timed voting (`FR-2.9`); and exact `Decimal` budget balancing (`FR-2.10`).
- **Epic 3 — User Dashboard, Recommendations & Co-Traveler Analytics (PRD Weight: 10%):** Covers personal dashboard and quick rejoin (`FR-3.1`), hybrid content-plus-collaborative recommendations (`FR-3.2`), post-trip session analytics and ledger reconciliation (`FR-3.3`), and admin destination dataset upload with boundary validation (`FR-3.4`).

### 12.2 Non-Functional Requirements & KPI Targets
Section 1.3 and Section 10 of the PRD define strict quantitative KPIs and security/observability requirements. Table 2 records every PRD KPI alongside its actual measured status in TravelMate AI.

**Table 2: PRD Key Performance Indicators (KPIs) and Verified Status**

| KPI ID | Metric | PRD Target | Actual Measured Result | Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| **KPI-01** | Itinerary Canvas Sync Drift | `< 100 ms` (local network) | `0.8 ms–4.2 ms` server loopback broadcast; live two-user browser delivery confirmed without reload | Implemented, Partially Verified *(no automated WAN DOM drift sweep)* |
| **KPI-02** | AI Concierge Response Latency | `< 3.0 s` (P95) | `32.88 ms` service / `40.28 ms` REST / `36.14 ms` WS P95 (deterministic); `30–58 ms` live browser | Implemented, Partially Verified *(external hosted LLM network transit unmeasured)* |
| **KPI-03** | Non-AI REST API Latency | `< 200 ms` (P95) | `3.77 ms` (`/health`), `14.97 ms` (`/venues`), `17.75 ms` P95 recommendations | Fully Verified |
| **KPI-04 / 05** | Room Capacity & 50-Client WS Fan-Out | `50` planners/room; `< 500 ms` fan-out | Schema supports `max_participants <= 50`; room-keyed `ConnectionManager` | Implemented, Partially Verified *(no 50-client load benchmark; single worker)* |
| **KPI-06** | Budget Reconciliation Accuracy | `100%` exact | `100%` verified via Python `Decimal` across 21 conflict/budget & 22 analytics tests | Fully Verified |
| **KPI-07** | Constraint Match Validity | `100%` across `>= 20` requests | `100%` (0 violations) across 72 constraint & concierge tests | Fully Verified |
| **KPI-08** | Recommendation Relevance | `Precision@5 >= 0.60` | **Macro `Precision@5 = 0.6100`** (quarantined 40-user / 480-interaction eval; ceiling `0.8000`) | Fully Verified |

---

# CHAPTER 13 — SYSTEM ARCHITECTURE

TravelMate AI implements the five-layer architecture defined in PRD Section 7.1, enforcing strict logical separation between the **Board Sync Gateway** (`backend/app/websocket/`) and the **AI Concierge & Logistics Engine** (`backend/app/ai_engine/`) so high-frequency schedule and chat updates are never blocked by AI query orchestration. Figure 1 illustrates the complete runtime architecture alongside the explicit boundary separating active runtime services from Docker-provisioned-only infrastructure.

![Figure 1: Five-Layer System Architecture and Explicit Runtime vs. Provisioned Infrastructure Boundaries](report_assets/fig01_architecture.png)

**Figure 1: Five-Layer System Architecture and Explicit Runtime vs. Provisioned Infrastructure Boundaries**

<details>
<summary>Editable Mermaid Source — Figure 1 (also archived at <code>docs/report_assets/diagrams/fig01_architecture.mmd</code>)</summary>

```mermaid
flowchart TB
    subgraph ClientLayer["1. CLIENT LAYER — React 18 + TypeScript + Vite (:5173 dev / Nginx :80 prod)"]
        DashUI["DashboardPage<br/>Preference Profile, Trip Cards, JoinTripModal, RecommendationRail"]
        WarRoomUI["WarRoomPage<br/>DayByDayCanvas, TripInvitationPanel, BudgetSummaryPanel,<br/>ConflictDetectorPanel, ChatAndConciergePanel, AnalyticsModal"]
    end

    subgraph GatewayLayer["2. APPLICATION API & REAL-TIME GATEWAY — FastAPI (:8001, Single Worker)"]
        REST["Versioned REST API (/api/v1)<br/>Auth/RBAC, Trips, Invitations, Board, Budget, Conflicts, AI, Analytics, Admin"]
        WSGateway["WebSocket Gateway (/api/v1/ws/trips/{tripId})<br/>In-Memory ConnectionManager, Single-Use Tickets, Event Sequencing"]
    end

    subgraph AIEngineLayer["3. AI CONCIERGE & LOGISTICS ENGINE (backend/app/ai_engine/)"]
        RAG["384-Dim Lexical Retrieval Baseline<br/>(LexicalHashingVectorizer + lisbon.json)"]
        Constraints["Deterministic Hard-Constraint Matcher<br/>(Budget, Dietary Superset, Hours + 30m Buffer, Proximity)"]
        Ranker["40/30/30 Weighted Ranker & Grounded Synthesizer<br/>(Deterministic Mode or Optional Hosted LLM + ID Guard)"]
        ConflictDet["Proactive Conflict Detector<br/>(Schedule Overlaps & Budget Breaches)"]
        RecEngine["Hybrid Recommendation Engine<br/>(Content Similarity + Co-Traveler Collaborative Filtering)"]
    end

    subgraph DomainLayer["4. CORE DOMAIN SERVICES (backend/app/services/)"]
        CoreSvc["TripService, AuthService, CollaborationService,<br/>BudgetService (Decimal), SpatialService (PostGIS/Haversine),<br/>DashboardService, AnalyticsService"]
    end

    subgraph PersistenceLayer["5. PERSISTENCE & PROVISIONED INFRASTRUCTURE"]
        ActiveDB[("Active Runtime DB<br/>SQLite (Local Dev/Tests) or<br/>PostgreSQL 16 + PostGIS 3.4 (Verified)")]
        ProvisionedInfra[("Provisioned in Docker Only — Not Wired at Runtime<br/>pgvector 0.8.6 & Redis 7.2.7")]
    end

    DashUI & WarRoomUI -- "HTTP REST + Bearer JWT" --> REST
    WarRoomUI -- "WebSocket + Single-Use Ticket" --> WSGateway
    REST --> CoreSvc & AIEngineLayer
    WSGateway --> CoreSvc & ConflictDet & Ranker
    RAG --> Constraints --> Ranker
    CoreSvc & AIEngineLayer --> ActiveDB
    ProvisionedInfra -. "Provisioned & Healthy in docker-compose.infrastructure.yml<br/>(Deferred for Post-Submission Runtime Integration)" .- GatewayLayer
```

</details>

### Architectural Deployment Topology
- **Local Development:** Vite dev server listens on port `5173` and proxies `/api` (including `/api/v1/ws/*` via `ws: true`) to FastAPI running on `127.0.0.1:8001` (preserving host port `8000` untouched).
- **Containerized Target (`docker-compose.prod.yml`):** Nginx listens on port `80`, serves the compiled SPA bundle, and reverse-proxies `/api/v1/ws/` (with WebSocket `Upgrade` headers and `86400s` timeouts), `/ws/`, and `/api/` to `backend:8001`.
- **Single-Worker WebSocket Constraint:** Because `ConnectionManager` maintains active sockets, room sequences, and single-use tickets in process memory, `backend/Dockerfile.prod` is explicitly pinned to `--workers 1` until Redis Pub/Sub and shared ticket storage are integrated.

---

# CHAPTER 14 — TECHNOLOGY STACK AND JUSTIFICATION

TravelMate AI follows **Track A, Option C** of PRD Section 8. Table 3 details each technology, its architectural justification, and its exact verified runtime status.

**Table 3: Technology Stack Selection, Justification, and Runtime Status**

| Layer | Technology & Version | Engineering Justification | Runtime Status |
| :--- | :--- | :--- | :--- |
| **Frontend UI** | React `18.3.1`, TypeScript `5.6.3`, Vite `5.4.10`, Tailwind CSS `3.4.14`, React Router `6.27.0`, Lucide Icons | Strict compile-time schema alignment (`tsc --noEmit`), fast HMR, compact production bundle (`109.52 kB` JS + `6.91 kB` CSS gzip), and responsive utility styling down to `320 px` | Fully integrated & verified |
| **Backend API** | Python `3.12+` (verified locally on `3.14.6`), FastAPI `>=0.115.0`, Pydantic v2, Uvicorn | Native ASGI async WebSockets alongside typed REST endpoints, automatic OpenAPI Swagger/ReDoc generation, and strict schema validation | Fully integrated & verified |
| **ORM & Migrations** | SQLAlchemy `2.0.35+`, Alembic `1.13.3+`, `psycopg` `3.2+`, `pg8000` | Dual-mode SQLite/PostgreSQL portability, parameterized queries preventing SQL injection, and deterministic linear schema evolution (`0001`–`0005`) | Fully integrated & verified |
| **Spatial Engine** | PostgreSQL `16.15`, PostGIS `3.4.3`, GeoAlchemy2 `0.15.2+` | Meter-accurate spherical `ST_DWithin` radius filtering accelerated by a GiST geography index on PostgreSQL, with automatic Haversine fallback on SQLite | Fully integrated & verified on isolated Docker Postgres |
| **Vector Extension** | `pgvector` `0.8.6` (Docker) + 384-dim `LexicalHashingVectorizer` (Python) | `pgvector` provisioned in Docker PostgreSQL for future neural embeddings; deterministic lexical hashing provides reproducible, zero-dependency RAG retrieval today | **Provisioned in Docker; runtime uses lexical hashing** |
| **Cache / Broker** | Redis `7.2.7-alpine` (Docker) | Provisioned with authenticated `REDISCLI_AUTH` healthcheck for future horizontal WebSocket fan-out and ticket sharing | **Provisioned in Docker; not wired into runtime** |
| **Security** | `PyJWT >=2.9.0`, PBKDF2-HMAC-SHA256 (`hashlib.pbkdf2_hmac`, 600,000 iterations) | OWASP-compliant password hashing, short-lived JWT access tokens (`<= 60m`), refresh rotation, and server-side RBAC | Fully integrated & verified |
| **Testing** | Pytest `9.2.0` (`TestClient`), Node.js native `node --test --experimental-strip-types` | Zero-overhead native test execution across 272 backend and 138 frontend tests without external browser/DB flakiness | Fully integrated & verified |

---

# CHAPTER 15 — DATABASE DESIGN AND DATA MODELS

The relational data model resides in `backend/app/models/` (`user.py`, `destination.py`, `trip.py`, `itinerary.py`, `budget.py`, `collaboration.py`, `enums.py`) and is managed by a 5-revision linear Alembic migration chain. Figure 2 depicts the 13 relational tables and their foreign-key relationships, while Table 4 summarizes each table's primary keys, constraints, and responsibilities.

![Figure 2: Relational Database Entity-Relationship Diagram](report_assets/fig02_erd.png)

**Figure 2: Relational Database Entity-Relationship Diagram (13 Tables Implemented in SQLAlchemy 2.0)**

<details>
<summary>Editable Mermaid Source — Figure 2 (also archived at <code>docs/report_assets/diagrams/fig02_erd.mmd</code>)</summary>

```mermaid
erDiagram
    USERS ||--o{ TRIPS : "leads (leader_user_id)"
    USERS ||--o{ TRIP_PARTICIPANTS : "participates"
    TRIPS ||--o{ TRIP_PARTICIPANTS : "has members"
    TRIPS ||--o{ TRIP_INVITATIONS : "issues codes"
    USERS ||--o{ TRIP_INVITATIONS : "invites"
    DESTINATIONS ||--o{ TRIPS : "hosts"
    DESTINATIONS ||--o{ VENUE_METADATA : "catalogs"
    VENUE_METADATA ||--o{ VENUE_DIETARY_TAGS : "tagged with"
    TRIPS ||--o{ ITINERARY_ITEMS : "schedules"
    VENUE_METADATA ||--o{ ITINERARY_ITEMS : "pinned as"
    USERS ||--o{ ITINERARY_ITEMS : "pinned by"
    ITINERARY_ITEMS ||--o{ ITEM_VOTES : "contested via"
    USERS ||--o{ ITEM_VOTES : "casts"
    TRIPS ||--o{ BUDGET_RECORDS : "records ledger"
    ITINERARY_ITEMS ||--o{ BUDGET_RECORDS : "linked item"
    BUDGET_RECORDS ||--o{ BUDGET_SPLITS : "allocates"
    USERS ||--o{ BUDGET_SPLITS : "owes share"
    TRIPS ||--o{ CHAT_MESSAGES : "persists chat & AI"
    USERS ||--o{ CHAT_MESSAGES : "authors"
    USERS ||--o{ INTERACTIONS : "logs affinity"
    TRIPS ||--o{ INTERACTIONS : "trip context"
    VENUE_METADATA ||--o{ INTERACTIONS : "rated venue"

    USERS {
        varchar36 id PK
        varchar email UK
        varchar password_hash
        varchar display_name
        varchar role "viewer|planner|leader|admin"
        numeric budget_ceiling "Decimal(12,2)"
        json dietary_tags
    }

    DESTINATIONS {
        varchar36 id PK
        varchar slug UK
        varchar name UK
        varchar currency
        float default_lat
        float default_lng
    }

    TRIPS {
        varchar36 id PK
        varchar name
        varchar invite_code UK "AB-XXXX"
        varchar36 leader_user_id FK
        varchar36 destination_id FK
        date start_date
        date end_date
        numeric total_budget "Decimal(12,2)"
        varchar status "drafting|live|finalized|leader_disconnected"
        int max_participants "1..50"
        boolean is_locked
        timestamptz finalized_at
    }

    TRIP_PARTICIPANTS {
        varchar36 trip_id PK, FK
        varchar36 user_id PK, FK
        varchar room_role "viewer|planner|leader|admin"
        numeric personal_budget_ceiling
        numeric weight_share "Decimal(8,4)"
        boolean is_muted
    }

    TRIP_INVITATIONS {
        varchar36 id PK
        varchar36 trip_id FK
        varchar token UK
        varchar assigned_role "viewer|planner"
        varchar status "pending|accepted|declined|expired|revoked"
        varchar invitee_email
        timestamptz expires_at
    }

    VENUE_METADATA {
        varchar36 id PK
        varchar external_id UK "e.g. v_3391"
        varchar36 destination_id FK
        varchar category
        numeric price_per_person "Decimal(12,2)"
        time hours_open
        time hours_close
        float lat
        float lng
        geometry coordinates "SRID 4326 POINT (PG) / Text deferred (SQLite)"
        float rating
        json embedding "384-dim lexical vector"
    }

    ITINERARY_ITEMS {
        varchar36 id PK
        varchar36 trip_id FK
        varchar36 venue_id FK
        int day_index
        time start_time
        time end_time
        varchar lifecycle_stage "drafting|voting|locked"
        int position_version "Optimistic lock counter"
        varchar split_type "even|weighted|custom"
        numeric custom_cost_override
    }
```

</details>

**Table 4: Core Database Tables and Functional Responsibilities**

| Table Name | Primary Key | Key Constraints & Indexes | Functional Responsibility |
| :--- | :--- | :--- | :--- |
| `users` | `id` (UUID) | Unique `email`; `ix_users_email_role`; non-negative `budget_ceiling` | User accounts, PBKDF2 password hashes, global RBAC roles, dietary tags |
| `destinations` | `id` (UUID) | Unique `slug`, `name`; valid lat/lng check constraints | Destination metadata, authoritative currency, weather/transit metadata |
| `venue_metadata` | `id` (UUID) | Unique `external_id`; price/rating/hours/lat/lng checks; GiST index on `(coordinates::geography)` | Destination catalog venues, spatial points, 384-dim JSON lexical vectors |
| `venue_dietary_tags` | `(venue_id, tag)` | Composite PK; `ix_venue_dietary_tags_tag` | Normalized dietary tags (`vegetarian`, `vegan`, `halal`, `gluten-free`, etc.) |
| `trips` | `id` (UUID) | Unique `invite_code`; date range, budget, capacity (`1..50`) checks | Trip War Room metadata, status lifecycle, lock state, `finalized_at` timestamp |
| `trip_participants` | `(trip_id, user_id)` | Valid `room_role`, positive `weight_share`, non-negative ceiling | Room-scoped membership, RBAC role, split weight, mute status |
| `trip_invitations` | `id` (UUID) | Unique `token`; valid status & role checks; `ix_trip_invitations_trip_status` | Shareable invitation codes, expiry timestamps, revocation lifecycle |
| `itinerary_items` | `id` (UUID) | `idx_itinerary_trip_day`; `position_version` counter; `start_time < end_time` | Pinned schedule cards, optimistic concurrency version, lifecycle stage |
| `item_votes` | `(itinerary_item_id, user_id)` | Composite PK preventing duplicate votes | Contested-slot participant ballots |
| `budget_records` | `id` (UUID) | `Decimal(12,2)` total; `ix_budget_records_trip_category` | Authoritative financial ledger entries (`allocation`, `expense`, `adjustment`) |
| `budget_splits` | `id` (UUID) | `Decimal(12,2)` allocated share; `ix_budget_splits_user_item` | Per-participant exact split rows reconciled to 100% of total expenditure |
| `chat_messages` | `id` (UUID) | `idx_chat_trip_ts`; JSON `metadata_json` | Persisted group chat, AI Concierge answers + citations, conflict notices |
| `interactions` | `id` (UUID) | `idx_interactions_user_dest`; `co_traveled_with` JSON | User-venue like/dislike telemetry powering hybrid recommendations |

### Alembic Migration Chain & Dual-Mode Compatibility
Table 5 records the verified five-step migration chain (`alembic heads` → `0005_postgis_spatial (head)`). All five migrations were verified sequentially (`upgrade head` and `downgrade` checks) against an isolated PostgreSQL 16.15 + PostGIS 3.4.3 database in Milestones 8.4.3–8.4.5. Furthermore, `Venue.coordinates` is declared `deferred=True` in `backend/app/models/destination.py` so pre-8.4.5 SQLite databases lacking the `coordinates` column remain queryable without schema mutations.

**Table 5: Linear Alembic Migration History (`backend/alembic/versions/`)**

| Revision ID | Parent Revision | Key Schema Changes |
| :--- | :--- | :--- |
| `0001_initial_schema` | *(base)* | Creates the core 13 application tables, primary/foreign keys, and named unique constraints |
| `0002_add_trip_name` | `0001_initial_schema` | Adds human-readable `trips.name` (`String(160)`) |
| `0003_add_trip_finalized_at` | `0002_add_trip_name` | Adds `trips.finalized_at` (`DateTime(timezone=True)`) for deterministic analytics duration |
| `0004_core_schema_parity` | `0003_add_trip_finalized_at` | Reconciles 14 check constraints and 23 non-redundant B-tree indexes with SQLAlchemy ORM models |
| `0005_postgis_spatial` *(head)* | `0004_core_schema_parity` | Adds `venue_metadata.coordinates` (`POINT`, SRID 4326 on PostgreSQL; nullable `Text` fallback on SQLite) and GiST index `idx_venue_metadata_coordinates_geog_gist` |


---

# CHAPTER 16 — BACKEND DESIGN AND API ARCHITECTURE

The FastAPI backend (`backend/app/`) uses a modular, versioned architecture mounted under `/api/v1` (`backend/app/api/v1/router.py`). Request processing separates HTTP routing (`api/v1/*.py`), Pydantic v2 camelCase schema validation (`schemas/*.py`), transactional business logic (`services/*.py`), AI/constraint orchestration (`ai_engine/`), and WebSocket event dispatch (`websocket/`).

### 16.1 Middleware, Error Envelopes & Observability
Every HTTP request passes through CORS middleware (`ALLOWED_ORIGINS`) and `SecurityHeadersAndCorrelationMiddleware` (`backend/app/main.py`), which attaches:
- `X-Correlation-ID` (propagated into structured JSON logs via `app/core/logging.py`),
- `X-Process-Time` (millisecond request timing), and
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`).

Domain exceptions (`AppException`, `AuthenticationException`, `PermissionDeniedException`, `NotFoundException`, `ConflictException` in `backend/app/core/exceptions.py`) serialize to a uniform JSON envelope (`{ error: { code, message, details, path, timestamp } }`) so frontend clients handle structured error codes (`STALE_ITEM_VERSION`, `USER_MUTED`, `DUPLICATE_TRIP_MEMBERSHIP`, `INVALID_INVITATION_CODE`, `UNSUPPORTED_CURRENCY`) deterministically without leaking stack traces.

### 16.2 Core REST API Inventory
Table 6 summarizes the primary implemented REST endpoint groups exposed via Swagger UI (`/api/v1/docs`) and ReDoc (`/api/v1/redoc`).

**Table 6: Core Backend REST API Endpoint Summary (`/api/v1`)**

| Router Module | Key Endpoints | Primary Responsibility | Auth / RBAC |
| :--- | :--- | :--- | :--- |
| `health.py` | `GET /health`, `/health/live`, `/health/ready` | Service status, liveness probe, and DB `SELECT 1` readiness probe (`503` on failure) | Public |
| `auth.py` | `POST /auth/register`, `/login`, `/refresh`; `GET /auth/me`, `/permissions`; `PATCH /auth/users/{id}/role` | Registration, JWT login, refresh rotation, capability matrix, Admin role promotion | Public (register/login/refresh); Bearer JWT; Admin for role updates |
| `trips.py` | `POST/GET /trips`; `GET/PATCH/DELETE /trips/{id}`; `GET/POST/DELETE /trips/{id}/invitations`; `GET/PATCH/DELETE /trips/{id}/members`; `GET /trips/{id}/analytics` | Trip lifecycle, role-aware invitations (masked for non-leaders), participant moderation, post-trip analytics | Authenticated; room `viewer`+ for read; `leader`/`admin` for mutations |
| `invitations.py` | `POST /invitations/join` | Case-insensitive invitation validation, duplicate/capacity/expiry checks, membership creation | Authenticated user |
| `collaboration.py` | `GET/POST /trips/{id}/items`; `PATCH/DELETE /trips/{id}/items/{item_id}`; `PATCH .../move`, `.../lock`; `POST .../vote/open`, `.../vote`, `.../vote/resolve`; `GET/POST /trips/{id}/chat`; `GET /trips/{id}/budget`, `/conflicts`; `POST /trips/{id}/ws-ticket`; `GET /destinations/{dest}/venues` | Itinerary CRUD with `expectedVersion` optimistic concurrency, voting engine, persisted chat, Decimal budget, conflict evaluation, single-use WS tickets, spatial venue catalog | Room `viewer`+ (read/chat/ticket); `planner`+ (board edits/votes); `leader`+ (locks/open vote) |
| `concierge.py` | `POST /trips/{id}/ai/ask` | Grounded AI Concierge Q&A with deterministic hard-constraint filtering, 40/30/30 ranking, persistence, and WS broadcast | Room `viewer`+ (with anti-spoofing user/trip verification) |
| `users.py` | `GET /users/me/dashboard`; `POST /interactions` | Categorized trips, travel preference profile, Quick Rejoin metadata, JWT-bound like/dislike telemetry | Authenticated user |
| `recommendations.py` | `GET /recommendations` | Hybrid content + collaborative venue recommendations with category filtering and constraint rejection highlights | Authenticated user |
| `admin.py` | `POST /admin/destinations/upload`, `/seed` | Validated destination dataset ingestion (price, dietary tags, coordinates, operating hours) | `admin` only (`403` for non-admin) |

---

# CHAPTER 17 — FRONTEND DESIGN AND USER INTERFACE

The Track A client (`frontend/src/`) is a responsive **React 18 + TypeScript + Vite** single-page application styled with a cohesive dark-slate Tailwind CSS design system. State management prioritizes strict route-bound isolation (preventing stale currency or trip data when switching rooms), typed API wrappers (`frontend/src/services/api.ts`), and pure domain modules (`chatConcierge.ts`, `invitations.ts`, `itinerary.ts`, `currency.ts`) that are unit-tested independently in Node.js.

**Table 7: Frontend Architecture and Key Components**

| Area | Primary Modules (`frontend/src/`) | Implemented UI Capabilities |
| :--- | :--- | :--- |
| **App Shell & Routing** | `App.tsx`, `layouts/AppLayout.tsx`, `components/Navbar.tsx`, `components/ErrorBoundary.tsx` | Client-side routes (`/`, `/war-room`, `/war-room/:tripId`), responsive mobile drawer navigation (`320 px`–`1280 px`), section-level error boundaries |
| **Auth & Session Layer** | `context/AuthContext.tsx`, `components/AuthModal.tsx`, `services/api.ts` | Tab-isolated `sessionStorage` tokens, single-flight 401 refresh queue (anti-thundering-herd), login/register modal |
| **Dashboard & Onboarding** | `pages/DashboardPage.tsx`, `components/PreferenceProfileCard.tsx`, `components/TripCard.tsx`, `components/CreateTripModal.tsx`, `components/JoinTripModal.tsx` | Categorized Active/Past/Finalized trips, Quick Rejoin WS ticket acquisition, Trip Creation modal, Join-by-Code modal with duplicate-submit guard & error mapping |
| **War Room Core** | `pages/WarRoomPage.tsx`, `components/itinerary/DayByDayCanvas.tsx`, `ItineraryItemCard.tsx`, `AddItineraryItemModal.tsx`, `useWarRoomSocket.ts` | Day-by-day schedule canvas (`Day 1 → dayIndex 0`), inline time editing, day moving, Leader lock/unlock, HTTP 409 state absorption, single shared WebSocket |
| **Invitations, Budget & Conflicts** | `TripInvitationPanel.tsx`, `BudgetSummaryPanel.tsx`, `ConflictDetectorPanel.tsx` | Role-aware invite code display/copy/regenerate/revoke (masked `AB-****` for non-leaders), exact Decimal splits & headroom, active/resolved conflict cards refreshing on itinerary mutations |
| **Group Chat & AI Concierge** | `ChatAndConciergePanel.tsx`, `services/chatConcierge.ts` | 2-tab responsive panel (`AI Concierge` & `Group Chat`), grounded `venue_*` citation pills, source venue cards, honest `Deterministic Grounded Mode` vs. `Grounded LLM` banner, deduplicated live chat |
| **Recommendations & Analytics** | `RecommendationRail.tsx`, `RecommendationCard.tsx`, `RejectionHighlightsModal.tsx`, `components/analytics/AnalyticsModal.tsx` (+ 5 cards) | Dynamic category-filtered recommendation rail with optimistic like/dislike rollback, WAI-ARIA focus-trapped 5-card analytics modal with ledger audit receipt |

---

# CHAPTER 18 — AUTHENTICATION, AUTHORIZATION AND RBAC

Security is enforced strictly on the backend across both HTTP REST dependencies (`backend/app/api/deps.py`) and the WebSocket handshake (`backend/app/websocket/gateway.py`).

### 18.1 Password Hashing, JWT Lifecycle & Anti-Spoofing
- **Password Storage:** Passwords are hashed server-side using OWASP-recommended **PBKDF2-HMAC-SHA256** (`600,000` iterations, random per-user salt, constant-time `hmac.compare_digest` verification in `backend/app/core/security.py`).
- **Short-Lived JWT Tokens:** Access tokens are signed via `PyJWT` (`HS256`) with a Pydantic config validator enforcing `ACCESS_TOKEN_EXPIRE_MINUTES <= 60` (PRD Section 10.1), paired with 7-day refresh tokens and a frontend single-flight 401 refresh queue (`frontend/src/services/api.ts`).
- **Single-Use WebSocket Tickets:** To prevent JWT leakage in URL logs or browser history, clients call `POST /api/v1/trips/{trip_id}/ws-ticket` with their Bearer token to receive a 60-second single-use ticket (`wst_*`), which is immediately consumed and invalidated upon WebSocket handshake (`ConnectionManager.consume_ticket`).
- **Identity Anti-Spoofing:** Endpoints such as `POST /api/v1/interactions` and `POST /api/v1/trips/{trip_id}/ai/ask` derive identity strictly from the verified JWT and reject mismatched client-supplied `userId`/`tripId` payloads with `403`.

Figure 3 outlines the end-to-end authentication flow from REST login through single-use WebSocket ticket issuance and handshake consumption.

![Figure 3: Authenticated REST Request & Single-Use WebSocket Ticket Handshake Sequence](report_assets/fig03_auth_ws_handshake.png)

**Figure 3: Authenticated REST Request & Single-Use WebSocket Ticket Handshake Sequence**

<details>
<summary>Editable Mermaid Source — Figure 3 (also archived at <code>docs/report_assets/diagrams/fig03_auth_ws_handshake.mmd</code>)</summary>

```mermaid
sequenceDiagram
    actor User
    participant Client as React SPA (api.ts + useWarRoomSocket)
    participant API as FastAPI REST (/api/v1)
    participant WS as WebSocket Gateway (/api/v1/ws)

    User->>Client: Sign In (email, password)
    Client->>API: POST /api/v1/auth/login
    API-->>Client: 200 OK { accessToken (<=60m), refreshToken (7d), user }

    User->>Client: Open Trip War Room
    Client->>API: POST /api/v1/trips/{tripId}/ws-ticket (Bearer accessToken)
    API->>API: Verify JWT + Trip Room Membership (viewer+)
    API-->>Client: 201 Created { ticket: "wst_...", expiresIn: 60, wsUrl }

    Client->>WS: Upgrade ws://.../api/v1/ws/trips/{tripId}?ticket=wst_...
    WS->>WS: Consume & invalidate single-use ticket
    WS-->>Client: trip.sync.state { board, recentChat, presence, currentSequence }
```

</details>

### 18.2 Four-Tier RBAC Matrix
Table 8 summarizes the server-enforced permission matrix implemented in `backend/app/core/security.py`, `backend/app/api/deps.py`, and `backend/app/services/trip_service.py`. Public registration (`POST /api/v1/auth/register`) forbids self-assignment of privileged `leader` or `admin` roles, and invitation creation rejects role escalation (`403 ROLE_ESCALATION_FORBIDDEN`).

**Table 8: Server-Enforced Four-Tier RBAC Permission Matrix**

| Operation | `viewer` | `planner` | `leader` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| View trip board, budget summary, conflicts, chat history, analytics | Allowed | Allowed | Allowed | Allowed |
| Send group chat message (when not muted) & query AI Concierge | Allowed | Allowed | Allowed | Allowed |
| Add, edit, move, or delete `drafting` itinerary items | Denied (`403`) | Allowed | Allowed | Allowed |
| Cast vote on contested slot (backend API/WS) | Denied (`403`) | Allowed | Allowed | Allowed |
| View unmasked invite code, copy, regenerate (`planner`/`viewer`), or revoke invitations | Masked (`AB-****`) | Masked (`AB-****`) | Allowed | Allowed |
| Lock/unlock itinerary items, override lock, moderate room, update/close trip | Denied (`403`) | Denied (`403`) | Allowed | Allowed |
| Upload/seed destination venue datasets (`/api/v1/admin/destinations/*`) | Denied (`403`) | Denied (`403`) | Denied (`403`) | Allowed |

---

# CHAPTER 19 — REAL-TIME COLLABORATION AND WEBSOCKET ARCHITECTURE

Real-time collaboration is orchestrated by `ConnectionManager` (`backend/app/websocket/manager.py`) and `gateway.py` (`backend/app/websocket/gateway.py`) at `/api/v1/ws/trips/{trip_id}`.

### 19.1 Event Envelope, Concurrency Control & Deduplication
All WebSocket frames follow a typed envelope `{ event, tripId, payload, ts, sequence }` with per-room monotonically increasing sequence numbers and a 500-event ring buffer for reconnect replay:
- **Board Mutations & Optimistic Concurrency:** Every `itinerary_items` row maintains an integer `position_version` counter. Mutations carry `expectedVersion`; stale writes are rejected deterministically with HTTP `409 STALE_ITEM_VERSION` (returning `details.currentItem`) or WS `trip.board.conflict` so the losing client absorbs authoritative server state without silent overwrites.
- **Single Shared Socket Architecture:** In the frontend, `DayByDayCanvas` owns a single `useWarRoomSocket` connection per room and forwards `trip.chat.message`, `trip.ai.suggestion`, reconnect `recentChat`, and connection status through `WarRoomPage` to `ChatAndConciergePanel`, avoiding duplicate sockets or wasted single-use tickets.
- **Duplicate Message Prevention:** `ChatAndConciergePanel` merges REST responses, live WebSocket broadcasts, and reconnect `recentChat` snapshots via `mergeChatMessages()`, deduplicating on both server `id`/`messageId` and `metadata.clientMessageId`.

Figure 4 illustrates the verified two-user collaboration workflow across isolated browser contexts, including invitation acceptance, deduplicated live chat broadcast, and optimistic concurrency conflict handling.

![Figure 4: Two-User Real-Time Collaboration, Group Chat & Optimistic Concurrency Flow](report_assets/fig04_two_user_collab.png)

**Figure 4: Two-User Real-Time Collaboration, Group Chat & Optimistic Concurrency Flow**

<details>
<summary>Editable Mermaid Source — Figure 4 (also archived at <code>docs/report_assets/diagrams/fig04_two_user_collab.mmd</code>)</summary>

```mermaid
sequenceDiagram
    actor Leader as User 1 (Leader — Context 1)
    actor Planner as User 2 (Planner — Context 2)
    participant API as FastAPI + DB
    participant WS as In-Memory ConnectionManager (1 Worker)

    Leader->>WS: Connected to /api/v1/ws/trips/{tripId} (Live)
    Planner->>API: POST /api/v1/invitations/join { inviteCode: "AB-TML2" }
    API-->>Planner: 200 OK (Assigned role: planner)
    Planner->>WS: Connect with single-use ticket -> receives trip.sync.state

    Planner->>API: POST /api/v1/trips/{tripId}/chat { body, clientMessageId }
    API->>API: Commit ChatMessage row to DB
    API->>WS: broadcast_to_room(tripId, "trip.chat.message", msg)
    API-->>Planner: 201 Created (deduplicated by clientMessageId)
    WS-->>Planner: trip.chat.message (ignored duplicate)
    WS-->>Leader: trip.chat.message (rendered live without reload)

    Note over Leader,WS: Concurrent item move with stale expectedVersion returns 409 + currentItem
```

</details>

### 19.2 Explicit Runtime Concurrency Disclosure
`ConnectionManager` stores active WebSocket sockets, room sequences, presence maps, and single-use tickets **in process memory**. Although Redis `7.2.7` is provisioned and healthy in Docker infrastructure, **Redis Pub/Sub and shared ticket storage are not implemented in runtime code**. Consequently, the backend operates in **single-worker mode** (`--workers 1` in `backend/Dockerfile.prod`) to prevent split-brain broadcasts or cross-worker ticket rejections.

---

# CHAPTER 20 — AI CONCIERGE AND RECOMMENDATION ENGINE

### 20.1 Seven-Step Grounded AI Concierge Pipeline
The AI Concierge (`backend/app/ai_engine/concierge/service.py`) serves both `POST /api/v1/trips/{trip_id}/ai/ask` and WebSocket `trip.ai.ask` through a single deterministic orchestration pipeline (`ask_trip_concierge()`), illustrated in Figure 5, ensuring that **neither lexical retrieval nor an LLM ever decides venue eligibility**.

![Figure 5: Seven-Step Grounded AI Concierge Orchestration Pipeline](report_assets/fig05_ai_concierge_pipeline.png)

**Figure 5: Seven-Step Grounded AI Concierge Orchestration Pipeline**

<details>
<summary>Editable Mermaid Source — Figure 5 (also archived at <code>docs/report_assets/diagrams/fig05_ai_concierge_pipeline.mmd</code>)</summary>

```mermaid
flowchart LR
    S1["1. JWT Auth,<br/>Anti-Spoofing &<br/>Room Membership"] --> S2["2. Deterministic<br/>NL Parser<br/>(EUR-Only Safety)"]
    S2 --> S3["3. Trip-Scoped<br/>Anchor Resolution"]
    S3 --> S4["4. 384-Dim Lexical<br/>RAG Retrieval<br/>(lisbon.json)"]
    S4 --> S5["5. Hard-Constraint<br/>Filter (Budget, Diet,<br/>Hours+30m, Geo)"]
    S5 --> S6["6. 40/30/30<br/>Weighted Ranker"]
    S6 --> S7["7. Grounded Synthesis<br/>+ ID Guard -> DB Commit<br/>-> WS Broadcast"]
```

</details>

1. **Deterministic NL Parser (`parser.py`):** Extracts category, `Decimal` EUR budget ceilings, dietary tags, time windows, and anchor cues. Foreign currencies (`USD`/`\$`, `INR`/`₹`, `GBP`/`£`, etc.) are never silently treated as `EUR`; the service returns `needsClarification: true` (or `422` on explicit non-EUR `currency` requests).
2. **Retrieval Baseline (`retriever.py`):** Computes relevance across the 20-venue Lisbon catalog (`data/destinations/lisbon.json`) using a deterministic 384-dimensional `LexicalHashingVectorizer`. *Disclosure:* This is a lexical baseline; neural embeddings and PostgreSQL `pgvector` runtime queries are not yet implemented.
3. **Hard-Constraint Filter & 40/30/30 Ranker (`matcher.py`, `ranker.py`):** Prunes every venue violating any active constraint, then ranks surviving candidates strictly via:
   $$\text{Score} = 0.40 \times S_{\text{proximity}} + 0.30 \times S_{\text{rating}} + 0.30 \times S_{\text{budget headroom}}$$
4. **Grounded Synthesis, Hallucination Guard & Honest Mode Disclosure (`llm_provider.py`):** When `LLM_API_KEY` is configured, an OpenAI-compatible provider may synthesize natural prose over *post-constraint* eligible candidates only, validated by `validate_structured_llm_output()` to reject any fabricated or unapproved venue IDs. When `LLM_API_KEY` is blank—or on provider timeout/error—the engine executes `DeterministicGroundedSynthesizer` and returns explicit metadata (`providerUsed: "deterministic"` or `fallbackUsed: true`), which the frontend discloses honestly as **`Deterministic Grounded Mode`** or **`Grounded Fallback Mode`** alongside explicit `venue_*` citation pills.

### 20.2 Hybrid Recommendation Engine & Offline Evaluation
The recommendation engine (`backend/app/ai_engine/recommendations/hybrid_model.py`) blends content-based preference matching (`75%` personal category affinity + `25%` catalog rating) with collaborative co-traveler affinity (`co_traveled_with` interaction logs) using interpolation weight $\alpha = 0.60$, filtered by active hard constraints and updating dynamically whenever `POST /api/v1/interactions` records a like or dislike.

Offline evaluation (`backend/scripts/evaluate_recommendations.py`, `test_recommendations_eval.py`) ran on a quarantined synthetic benchmark of **40 users** (8 travel parties, 480 total interactions: 8 train and 4 held-out positive test items per user; theoretical `Precision@5` ceiling = $4/5 = 0.8000$). Table 9 reports the verified comparison.

**Table 9: Hybrid Recommendation Engine Offline Evaluation (`test_recommendations_eval.py`)**

| Model Variant | Blending Weight ($\alpha$) | Macro `Precision@5` | Std. Deviation | PRD KPI-08 Target (`>= 0.60`) |
| :--- | :---: | :---: | :---: | :---: |
| **Hybrid Model (Deployed)** | `0.60` | **`0.6100`** | `0.1245` | **PASS** (+85.4% lift over random) |
| Content-Only Baseline | `1.00` | `0.6000` | `0.1281` | Cold-start fallback floor |
| Collaborative-Only Baseline | `0.00` | `0.4800` | `0.1412` | Reference |
| Random Unranked Baseline (100 runs) | N/A | `0.3290` | `0.0410` | Reference |

---

# CHAPTER 21 — CONSTRAINT DETECTION, BUDGET MANAGEMENT AND CONFLICT HANDLING

### 21.1 Deterministic Hard-Constraint Rules
Every candidate venue evaluated by `filter_candidates()` (`backend/app/ai_engine/constraints/matcher.py`) must satisfy four mandatory hard rules across all active trip members, recording structured `RejectionReasonDetail` codes for excluded venues:
1. **Budget Ceiling (`BUDGET_CEILING_EXCEEDED`):** `venue.price_per_person <= min(explicit_override, min_member_ceiling, trip.total_budget / member_count)` using exact `Decimal`.
2. **Dietary Superset (`MISSING_DIETARY_TAGS`):** `required_group_dietary_tags.issubset(venue.dietary_tags)`—a single missing dietary tag disqualifies the venue.
3. **Operating Hours + Transit Buffer (`OUTSIDE_OPERATING_HOURS`):** `[requested_start - 30m, requested_end + 30m]` must fall within `[hours_open, hours_close]`, including overnight windows.
4. **Proximity Radius (`OUTSIDE_PROXIMITY_RADIUS`):** Distance from the anchor itinerary item must satisfy `distance_km <= radius_km` (default `2.0 km`).

### 21.2 Exact `Decimal` Budget Balancing & Reconciliation
`BudgetService` (`backend/app/services/budget_service.py`) eliminates IEEE-754 floating-point drift by executing all monetary math in Python `Decimal` (`ROUND_HALF_UP`). For even splits and weighted splits (Hamilton largest-remainder allocation), cent remainders are distributed deterministically so participant shares always sum **exactly** to total scheduled expenditure (`100%` reconciliation verified across `BudgetSummaryPanel.tsx` and the Trip Analytics ledger audit receipt).

### 21.3 Proactive Conflict Detection & Contested-Slot Voting
- **Proactive Conflict Detector (`backend/app/ai_engine/conflict_detection/detector.py`):** Evaluates same-day itinerary overlaps (accounting for the transit buffer) and both group and per-participant budget ceiling breaches, surfacing active and resolved conflict histories via `GET /api/v1/trips/{trip_id}/conflicts` and `ConflictDetectorPanel.tsx`.
- **Contested-Slot Timed Voting:** Fully implemented on the backend (`collaboration_service.py` + WS `trip.vote.open`/`cast`/`resolve`) with composite-key anti-duplicate ballots (`item_votes`), supermajority/plurality tallying, and atomic board updates; frontend voting UI buttons remain a documented partial-implementation gap (Chapter 26).

---

# CHAPTER 22 — SPATIAL SEARCH AND POSTGIS INTEGRATION

To upgrade geographic radius filtering from Python-only Haversine loops to database-level spatial indexing on PostgreSQL (Milestone 8.4.5), TravelMate AI implements a dual-dialect spatial layer in `backend/app/services/spatial_service.py` backed by migration `0005_postgis_spatial.py`:

- **Schema & GiST Index:** Adds `venue_metadata.coordinates` as `GeoAlchemy2 Geometry(geometry_type='POINT', srid=4326, spatial_index=False)` on PostgreSQL (and nullable deferred `Text` on SQLite) alongside the explicit geography expression index `idx_venue_metadata_coordinates_geog_gist` (`USING GIST ((coordinates::geography))`).
- **Parameterized `ST_DWithin` Execution:** On PostgreSQL sessions, `query_venues_within_radius()` validates WGS84 coordinate bounds (`-90 <= lat <= 90`, `-180 <= lng <= 180`, `0 < radius_km <= 20050`), builds `ST_SetSRID(ST_MakePoint(lng, lat), 4326)` (strict `longitude=X, latitude=Y` order), filters via `ST_DWithin(Venue.coordinates::geography, anchor::geography, radius_meters)`, and computes exact meter distances via `ST_Distance`.
- **Automatic SQLite Fallback:** On SQLite sessions (local dev and in-memory test runs), `spatial_service.py` automatically falls back to the reference Haversine formula with identical parameter validation and sorting semantics.
- **Verification Evidence:** All **14 tests** in `backend/tests/test_postgis_spatial.py` pass, and Milestone 8.4.5 independently verified `0005_postgis_spatial` upgrade/downgrade, coordinate backfill, `ST_DWithin` distance parity against Haversine, and GiST index creation against the isolated Docker **PostgreSQL 16.15 + PostGIS 3.4.3** instance.

---

# CHAPTER 23 — TESTING METHODOLOGY AND RESULTS

Verification combined four complementary layers: backend unit/integration pytest suites, frontend Node.js contract tests, static typechecking & Vite bundling, and live startup/browser integration tests.

### 23.1 Automated Test & Build Results
Table 10 consolidates the freshly verified automated test, typecheck, build, and Docker configuration validation results from the final audit.

**Table 10: Verified Automated Test, Typecheck, Build, and Configuration Validation Results**

| Verification Layer | Command / Suite | Exact Result | Scope & Notes |
| :--- | :--- | :--- | :--- |
| **Backend Regression Suite** | `pytest backend/tests -q` | **272 passed**, 0 failed, 0 skipped *(1 non-blocking Starlette deprecation warning)* | 16 modules: Auth/RBAC (11), AI Concierge QA & Stage 1 (45), Constraints & RAG (27), Conflicts & Budget (21), Dashboard & Interactions (19), Analytics Reconciliation (22), Realtime WS & Voting (7), Trips & Invitations (7), Hybrid Recommendations & Eval (15), DB Models (3), Day-Index Regression (11), Ingestion & Retrieval (3), PostGIS Spatial (14), Health & Middleware (67) |
| **Frontend Regression Suite** | `npm test` (`node --test --experimental-strip-types`) | **138 passed**, 0 failed, 0 skipped | 11 suites: Auth/API (11), Dashboard/Rejoin (10), Recommendations (15), Analytics Viz (15), Analytics Modal Focus Trap (18), Create Trip (12), Itinerary Canvas (21), Responsive Nav (8), War Room Live Panels (9), Chat & Concierge (10), Invitations & Join (9) — exact sum: 138 tests |
| **TypeScript Validation** | `npm run typecheck` (`tsc --noEmit`) | **PASS — 0 errors** | Strict TypeScript compilation across all frontend sources |
| **Frontend Production Build** | `npm run build` (`tsc -b && vite build`) | **PASS** (`1609` modules) | `dist/assets/index-DwLLEfeh.js` (`434.35 kB` raw / `109.52 kB` gzip) + CSS (`37.38 kB` raw / `6.91 kB` gzip) |
| **Alembic Migration Chain** | `alembic heads` & `alembic history` | **PASS** (`0005_postgis_spatial (head)`) | Verified linear 5-step chain (`0001`–`0005`) |
| **Docker Compose Validation** | `docker compose -f <file> config --quiet` | **PASS (exit `0` on all 3 files)** | Validated `docker-compose.yml`, `docker-compose.infrastructure.yml`, and `docker-compose.prod.yml` syntax and interpolation *(Production Docker images were NOT built and production deployment was NOT executed locally)* |

### 23.2 Scripted AI Concierge Performance Benchmarks
Table 11 records the historical scripted benchmark distributions (`backend/scripts/benchmark_concierge.py`, $N = 50$ samples after 5 warmup runs, in-memory SQLite, `DeterministicGroundedSynthesizer`).

**Table 11: AI Concierge Multi-Stage Scripted Benchmark Distributions (In-Memory SQLite, Deterministic Mode)**

| Pipeline Stage | Mean (ms) | P50 (ms) | P95 (ms) | Max (ms) | Boundary Disclosure |
| :--- | :---: | :---: | :---: | :---: | :--- |
| NL Preference Parser | `0.18` | `0.17` | `0.25` | `0.31` | CPU regex parsing only |
| 384-Dim Lexical RAG Retrieval | `9.85` | `9.71` | `11.41` | `12.45` | 20 Lisbon venues, Python CPU |
| Hard-Constraint Filter & 40/30/30 Rank | `0.58` | `0.56` | `0.77` | `0.89` | Deterministic Decimal + Haversine |
| Full `ask_trip_concierge()` Service | `28.41` | `27.95` | `32.88` | `37.65` | Includes DB reads + `ChatMessage` commit |
| WebSocket Round-Trip (`trip.ai.ask`) | `31.85` | `31.20` | `36.14` | `42.10` | In-process ASGI WebSocket |
| REST Endpoint (`POST /ai/ask`) | `35.12` | `34.61` | `40.28` | `46.82` | In-process FastAPI `TestClient`; external LLM adds network latency |

---

# CHAPTER 24 — IMPLEMENTATION AND DEMONSTRATION EVIDENCE

Live end-to-end demonstrations were executed against an isolated disposable SQLite database (`backend/.test_runtime/milestone_8_3.sqlite3`, leaving `backend/travelmate_dev.db` byte-for-byte untouched), with FastAPI on `127.0.0.1:8001` and Vite on `http://localhost:5173`.

### 24.1 Live Startup, Health & WebSocket Handshake Smoke Verification
- `GET http://127.0.0.1:8001/api/v1/health` → **HTTP `200`** (`status: "healthy"`)
- `GET http://127.0.0.1:8001/api/v1/health/live` → **HTTP `200`** (`status: "alive"`)
- `GET http://127.0.0.1:8001/api/v1/health/ready` → **HTTP `200`** (`status: "ready"`, `database: "up"`)
- `GET http://127.0.0.1:8001/api/v1/docs` → **HTTP `200`** (Swagger UI served)
- `POST /api/v1/trips/{trip_id}/ws-ticket` → **HTTP `201`** → live WebSocket connection to `/api/v1/ws/trips/{trip_id}?ticket=...` received initial `trip.sync.state` envelope (`TRIP_MATCH: True`)
- `GET http://127.0.0.1:5173/` → **HTTP `200`** (`631` bytes, React root mounted)

### 24.2 Live Two-User Browser Verification & Embedded Visual Evidence
Two genuinely isolated browser contexts (`Leader Invite Verifier` and `Joiner Two-User Verifier`) simultaneously verified the complete collaborative journey with **0 console errors** and **0 unexpected network failures**. Figures 6 through 9 present unmodified `1024 × 640` screenshots captured directly from these live sessions.

1. **Grounded AI Concierge Q&A & Citations (Figure 6):** Asking `"Suggest a vegetarian dinner spot under 25 EUR"` returned in `30 ms` with the explicit amber **`Deterministic Grounded Mode`** disclosure banner (*"Deterministic grounded synthesizer active (no external LLM configured). All recommendations remain strictly verified against venue metadata."*), five verified citation pills (`venue_3393`, `venue_3392`, `venue_3401`, `venue_3404`, `venue_3391`), and grounded venue cards (`Mouraria Halal Grill & Mezze`, `16.00 EUR`, `4.6`, `11:30–23:30`), rendered alongside the active `Proactive Conflict Detector` cards on the left.

![Figure 6: Grounded AI Concierge Panel with Deterministic Grounded Mode Disclosure and Venue Citations](report_assets/fig06_ai_concierge_grounded.png)

**Figure 6: Grounded AI Concierge Panel Demonstrating `Deterministic Grounded Mode` Disclosure, Explicit `venue_*` Citations, Grounded Source Cards, and Active Conflict Detection (`1024 × 640`)**

2. **Invite Code Display, Copy & Join-by-Code with RBAC Masking (Figure 7):**
   - **Context 1 (Leader — `test_leader_m839@example.com`):** Opened Lisbon War Room (`/war-room/af16683a-6a1d-495d-95d7-805d6d7ed487`), viewed active code **`AB-TML2`** (`PENDING`, `Expires in 6d 17h`), and clicked **Copy Code** (confirmed `"Copied!"` and `"Invitation code AB-TML2 copied to clipboard."`).
   - **Context 2 (Second User — `Maya Joiner`):** Registered via UI (`201`), verified invalid code `AB-0000` (`404 Invalid Invitation Code`), joined using lowercase **`ab-tml2`** (`200`, assigned role `PLANNER`), confirmed `"Lisbon Spring Getaway 2027"` appeared on her Dashboard (`Active (1)`, zero raw invite code exposed), verified duplicate join rejection (`409 Already a Member`), and opened the same War Room. As shown in Figure 7, the top-right `Trip Invitation` card enforces server-side RBAC masking (`2/8`, `AB-****`, `PENDING`, *"Only the Trip Leader can view, copy, or manage invitation codes for this room."*) with zero Copy or Regenerate controls, while granting `PLANNER` access to `+ Add Activity`, `Live Budget Summary` (`Participants: 2`, `€500.00` total vs. `€550.00` scheduled), `Proactive Conflict Detector`, and `Group Chat` (`Live`, `7 messages`).

![Figure 7: Invited Co-Traveler (Planner) War Room Demonstrating RBAC-Masked Invitation Code and 2-Participant Budget](report_assets/fig07_planner_war_room_rbac.png)

**Figure 7: Invited Co-Traveler (`PLANNER`) War Room Demonstrating Server-Masked Invitation Code (`AB-****`), Zero Leader Management Controls, `Realtime Synced` Itinerary Canvas, and 2-Participant Budget Summary (`1024 × 640`)**

3. **Simultaneous Real-Time WebSocket Chat Delivery & Recommendation Rail (Figure 8):**
   - Context 2 sent `"Hi Harini! Maya joined via AB-TML2!"` (`POST /chat` → `201`, rendered once).
   - Without reloading Browser Context 1, Figure 8 demonstrates that Maya Joiner's message (`05:38 AM`) arrived live over WebSocket inside the Leader's `Group Chat` feed directly beneath the persisted AI Concierge response (`SOURCES: venue_3393..venue_3391`), while the `Recommended for Your Group` hybrid recommendation rail below displays constraint-enforced Lisbon suggestions (`Castelo de Sao Jorge Guided Sunset Tour`, `Torre de Belem & Discoveries Monument Tour`, `Alfama Heritage Tram 28E Circuit`, `Group Budget & Diet Enforced`, `1 Excluded by Constraints`).

![Figure 8: Trip Leader War Room Demonstrating Live Cross-Context WebSocket Chat Delivery and Recommendation Rail](report_assets/fig08_leader_live_chat_sync.png)

**Figure 8: Trip Leader War Room Demonstrating Live Cross-Context WebSocket Receipt of Maya Joiner's Message Without Page Reload and Constraint-Filtered Hybrid Recommendation Rail (`1024 × 640`)**

4. **Persisted Group Chat Feed & Proactive Conflict Detector Verification (Figure 9):**
   - Figure 9 captures the War Room `Group Chat` panel after page reload alongside the `Proactive Conflict Detector`, verifying that the AI Concierge answer (`SOURCES: venue_3393..venue_3391`) and the user's message (`"Smoke test: Let's book dinner at 19:30!"`) persisted cleanly from the backend database with zero duplicate rendering (`Live` badge, `5 messages`), while the left pane surfaces deterministic schedule-overlap and budget-ceiling breach alerts.

![Figure 9: Persisted Group Chat Feed, Deduplicated Messaging, and Proactive Conflict Detector Panel](report_assets/fig09_group_chat_conflicts_panel.png)

**Figure 9: Persisted Group Chat Feed After Reload Showing Deduplicated Messaging, AI Citation Pills, `Live` WebSocket Status, and Proactive Conflict Detector Alerts (`1024 × 640`)**

5. **Responsive Multi-Viewport Verification (Figure 10 — Optional Placeholder):** Bounding-box and visual checks across **Desktop (`1280 × 800`)**, **Mobile (`375 × 812`)**, and **Small Mobile (`320 × 640`)** confirmed zero horizontal overflow and zero clipped controls on `WarRoomPage`, `TripInvitationPanel`, `ChatAndConciergePanel`, and `JoinTripModal`.
   > **[OPTIONAL PLACEHOLDER — Figure 10: Mobile (`375 × 812`) and Small Mobile (`320 × 640`) Responsive Views]**  
   > *Mobile viewports were empirically verified via bounding-box measurements during live runs; insert standalone mobile PNG captures here if required by your institutional print template.*

---

# CHAPTER 25 — PRD ACCEPTANCE AND REQUIREMENT TRACEABILITY

A strict read-only acceptance audit extracted **49 requirements** from the complete 21-page official PRD (**47 applicable** to Track A Option C and **2 not applicable**: Option B MongoDB document model and Track B Backend-Only substitutes).

### 25.1 Scoring Methodology & Intermediate Calculation
Each applicable requirement in domain $d$ (with PRD weight $w_d$, where $\sum_{d=1}^{6} w_d = 1.00$, and $N_d = F_d + PV_d + P_d + NI_d$ applicable requirements excluding `Not Applicable` items) was classified into one of four evidence-backed states and evaluated across three explicit formulas:

$$\text{Impl}_d = \frac{1.00\,F_d + 1.00\,PV_d + 0.50\,P_d + 0.00\,NI_d}{N_d}, \qquad \text{Weighted Impl} = \sum_{d=1}^{6} w_d \cdot \text{Impl}_d$$

$$\text{Verif}_d = \frac{1.00\,F_d + 0.50\,PV_d + 0.25\,P_d + 0.00\,NI_d}{N_d}, \qquad \text{Weighted Verif} = \sum_{d=1}^{6} w_d \cdot \text{Verif}_d$$

$$\text{Blended}_d = \frac{1.00\,F_d + 0.75\,PV_d + 0.50\,P_d + 0.00\,NI_d}{N_d}, \qquad \text{Weighted Blended} = \sum_{d=1}^{6} w_d \cdot \text{Blended}_d$$

where $F_d$ = Fully Implemented and Verified, $PV_d$ = Implemented but Partially Verified, $P_d$ = Partially Implemented, and $NI_d$ = Not Implemented. Table 12 displays the exact domain scores and weighted percentage-point contributions (`w × score`) verified by exact rational arithmetic.

**Table 12: Audited 21-Page PRD Weighted Acceptance Scorecard and Intermediate Domain Contributions**

| PRD Domain | Weight ($w_d$) | $N_d$ | $F$ | $PV$ | $P$ | $NI$ | Impl % (`w·Impl`) | Verif % (`w·Verif`) | Blended % (`w·Blend`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Epic 1 — Collaborative Trip Board & War Room** | 25% | 9 | 2 | 4 | 3 | 0 | 83.33% (`+20.83 pp`) | 52.78% (`+13.19 pp`) | 72.22% (`+18.06 pp`) |
| **2. Epic 2 — Live AI Concierge & Logistics Engine** | 30% | 12 | 9 | 1 | 2 | 0 | 91.67% (`+27.50 pp`) | 83.33% (`+25.00 pp`) | 89.58% (`+26.88 pp`) |
| **3. Epic 3 — Dashboard, Recommendations & Analytics** | 10% | 6 | 5 | 0 | 1 | 0 | 91.67% (`+9.17 pp`) | 87.50% (`+8.75 pp`) | 91.67% (`+9.17 pp`) |
| **4. Architecture, Data Modeling, Infra & APIs** | 15% | 7 | 5 | 0 | 0 | 2 | 71.43% (`+10.71 pp`) | 71.43% (`+10.71 pp`) | 71.43% (`+10.71 pp`) |
| **5. Security, RBAC, NFRs, Testing & Performance** | 10% | 9 | 7 | 1 | 1 | 0 | 94.44% (`+9.44 pp`) | 86.11% (`+8.61 pp`) | 91.67% (`+9.17 pp`) |
| **6. Deliverables, Evidence, Docker & Documentation** | 10% | 4 | 3 | 1 | 0 | 0 | 100.00% (`+10.00 pp`) | 87.50% (`+8.75 pp`) | 93.75% (`+9.38 pp`) |
| **WEIGHTED TOTAL (49 Extracted; 47 Applicable; 2 N/A)** | **100%** | **47** | **31** | **7** | **7** | **2** | **87.66%** *(exact: `87.6587%`)* | **75.02%** *(exact: `75.0198%`)* | **83.35%** *(exact: `83.3532%`)* |

*(Note: Displayed individual domain contributions are rounded to two decimal places; weighted totals are summed using exact rational fractions prior to final rounding, matching `FINAL_PRD_ACCEPTANCE_MATRIX.md` and `FINAL_SUBMISSION_GAP_REPORT.md` with zero discrepancy.)*

### 25.2 Requirement Traceability Summary
Table 13 summarizes the classification of all 49 extracted PRD requirements (full file-by-file details are preserved in `FINAL_PRD_ACCEPTANCE_MATRIX.md`).

**Table 13: Summary Traceability of All 49 Extracted PRD Requirements**

| Status | Count | Requirement IDs |
| :--- | :---: | :--- |
| **Fully Implemented and Verified** | **31** | `FR-1.1`, `AC-1.3`, `FR-2.1`, `FR-2.2`, `FR-2.3`, `FR-2.4`, `FR-2.5`, `FR-2.7`, `FR-2.8`, `FR-2.10`, `KPI-07`, `FR-3.1`, `FR-3.2`, `FR-3.3`, `KPI-06`, `KPI-08`, `ARCH-7.1`, `ARCH-7.2.2`, `ARCH-POSTGIS`, `ARCH-7.3-REST`, `ARCH-7.3.4-WS`, `NFR-10.1-JWT`, `NFR-10.1-RBAC`, `NFR-10.1-SANITIZE`, `NFR-10.1-SECRETS`, `NFR-10.2-REST`, `NFR-10.3-LOG`, `NFR-TEST`, `DEL-12.1-DOCS`, `DEL-12.2-EVIDENCE`, `DEL-13.1-READY` |
| **Implemented but Partially Verified** | **7** | `FR-1.2` (backend full, UI lacks voting triggers), `FR-1.3` (dropdown/inline edit vs. pointer drag-and-drop), `FR-1.6` (backend leader disconnect tested, no UI banner), `KPI-01` (loopback & live 2-user verified, no WAN DOM sweep), `KPI-02` (deterministic P95 `40.28 ms`, live external LLM unmeasured), `NFR-10.2-SCALE` (50-client design, no 50-client load test), `DEL-12.1-DOCKER` (Compose syntax & isolated infra verified, prod stack not live-booted) |
| **Partially Implemented** | **7** | `FR-1.4` (chat live/persisted; no typing indicators or emoji reactions), `FR-1.5` (Live status + resync; no online user roster UI), `FR-1.7` (backend moderation complete; UI exposes item locks/invites only), `FR-2.6` (lexical 384-dim RAG verified; no `pgvector` runtime query), `FR-2.9` (backend voting engine complete; no frontend voting UI), `FR-3.4` (Admin upload API verified; no React upload form), `NFR-10.3-HEALTH` (`/health/ready` live DB check; `/health` static Redis string) |
| **Not Implemented** | **2** | `ARCH-PGVECTOR` (runtime `pgvector` semantic retrieval), `ARCH-REDIS` (runtime Redis Pub/Sub & shared WS ticket store) |
| **Not Applicable** | **2** | `ARCH-7.2.1` (Option B MongoDB document schema), `DEL-TRACKB` (Track B Backend-Only substitute deliverables) |

---

# CHAPTER 26 — LIMITATIONS AND KNOWN GAPS

In keeping with strict engineering transparency, Table 14 classifies every known limitation and unbuilt item by priority and states whether it affects submission readiness. **Zero critical submission blockers remain.**

**Table 14: Ranked Limitations and Remaining Gaps Inventory**

| Priority Tier | Gap Description | Technical Explanation |
| :--- | :--- | :--- |
| **Critical Blocker** | *None (0 items)* | All core submission flows, two-user collaboration, grounded AI Concierge, invitations, budget math, conflicts, and documentation are verified. |
| **High Priority** | Contested-slot voting UI controls (`FR-2.9`); Participant moderation & online presence roster UI (`FR-1.5`, `FR-1.7`) | Backend APIs and WebSocket handlers are complete and tested; Track A frontend UI controls are not yet wired (demonstrable via Swagger UI and automated tests). |
| **Medium Priority** | Admin dataset upload React form (`FR-3.4`); Chat typing indicators & emoji reactions (`FR-1.4`); Pointer drag-and-drop (`FR-1.3`); `/api/v1/health` static Redis string (`NFR-10.3-HEALTH`); Guest hero copy mentioning `pgvector` (`DashboardPage.tsx:221`) | Narrow UI/observability polish items that do not impair core planning, security, or accuracy invariants. |
| **Not Implemented / Deferred** | Runtime `pgvector` semantic retrieval (`ARCH-PGVECTOR`); Runtime Redis Pub/Sub & shared WS tickets (`ARCH-REDIS`) | Both `pgvector 0.8.6` and `Redis 7.2.7` are provisioned and healthy in `docker-compose.infrastructure.yml`, but application code uses deterministic 384-dim lexical hashing and single-worker in-memory `ConnectionManager` (`--workers 1`). |
| **External Verification Bounds** | Live hosted LLM latency (`KPI-02`); 50-client concurrent load test (`KPI-04`); Production Docker image build & full `docker-compose.prod.yml` runtime boot (`DEL-12.1-DOCKER`) | Deterministic grounded synthesis runs by default when `LLM_API_KEY` is blank; production Compose files passed `docker compose config` validation without executing a live production container deployment. |

---

# CHAPTER 27 — FUTURE ENHANCEMENTS

1. **Redis Pub/Sub & Shared WebSocket State (Multi-Worker Scaling):** Replace in-memory dictionaries in `ConnectionManager` with Redis Pub/Sub room channels (`ws:channel:trip:{tripId}`) and Redis-backed TTL storage for single-use WebSocket tickets (`wst_*`), safely enabling `--workers > 1` horizontal scaling.
2. **PostgreSQL `pgvector` Semantic Retrieval (Milestone 8.4.6):** Migrate `venue_metadata.embedding` from JSON to native `VECTOR(384)` with an HNSW cosine index and plug a sentence-transformer or API embedding provider into `RetrievalVectorProvider`, upgrading lexical matching to true semantic retrieval while preserving deterministic hard-constraint gating.
3. **Full War Room Moderation, Voting & Presence UI:** Add frontend dialogs for opening/casting/resolving contested-slot votes, displaying the live online participant roster with ping latency, and exposing Leader moderation controls (mute, remove, leadership transfer, room finalization) plus an authenticated React Admin Dataset Upload screen.
4. **Multi-Destination Catalog & Deep-Link Invitations:** Expand beyond the 20-venue Lisbon dataset (`data/destinations/lisbon.json`), add `/join?code=AB-XXXX` shareable deep-link routing, and add one-click "Pin to Itinerary" buttons on grounded AI Concierge venue cards.
5. **Production Container CI & Load Benchmarking:** Automate full `docker-compose.prod.yml` container smoke tests, live PostgreSQL+Redis CI pipelines, and a 50-client WebSocket fan-out load test harness.

---

# CHAPTER 28 — CONCLUSION

**TravelMate AI** successfully demonstrates an end-to-end, full-stack **AI Trip War Room** that unifies real-time multiplayer itinerary collaboration, role-aware invitation workflows, exact `Decimal` budget balancing, proactive conflict detection, PostGIS spatial search, hybrid recommendations, and grounded constraint-enforced AI Concierge Q&A.

Against the complete 21-page Airbnb PRD v1.0, the project achieved **87.66% weighted implementation completion**, **75.02% weighted verification completion**, and **83.35% overall blended weighted completion** across 47 applicable requirements (`31` fully implemented and verified), backed by **272 passing backend tests**, **138 passing frontend tests**, **0 TypeScript errors**, a clean Vite production build, isolated PostgreSQL 16.15 + PostGIS 3.4.3 verification, and live two-user browser verification across desktop and mobile viewports. By explicitly separating empirically verified runtime capabilities from deferred scaling components (`pgvector` runtime search and Redis Pub/Sub), TravelMate AI delivers a rigorous, transparent, and demonstration-ready engineering capstone.

---

# CHAPTER 29 — REFERENCES

The following authoritative specifications and official technical references were directly consulted during design, implementation, and verification:

1. **Airbnb Product & Platform Engineering**, *Product Requirements Document: AI Trip War Room — Collaborative Group Itinerary Canvas & Real-Time Logistics Engine (v1.0)*, 21-Page Official Specification (`docs/reference/Airbnb_Project_Requirements.docx`).
2. **FastAPI Documentation** (Sebastián Ramírez), *FastAPI Web Framework — Dependencies, WebSockets, OpenAPI, and Testing*, https://fastapi.tiangolo.com/.
3. **Pydantic v2 Documentation**, *Data Validation and Settings Management using Python Type Annotations*, https://docs.pydantic.dev/.
4. **SQLAlchemy 2.0 Documentation**, *ORM Declarative Mapping, Deferred Column Loading, and Optimistic Concurrency*, https://docs.sqlalchemy.org/.
5. **Alembic Documentation**, *Database Migrations for SQLAlchemy*, https://alembic.sqlalchemy.org/.
6. **PostgreSQL 16 & PostGIS 3.4 Documentation**, *Geography Types, `ST_DWithin`, `ST_Distance`, and GiST Spatial Indexing*, https://www.postgresql.org/docs/16/ and https://postgis.net/docs/.
7. **GeoAlchemy2 Documentation**, *Spatial Database Integration with SQLAlchemy*, https://geoalchemy-2.readthedocs.io/.
8. **React 18, TypeScript, Vite & Tailwind CSS Documentation**, https://react.dev/, https://www.typescriptlang.org/docs/, https://vite.dev/, https://tailwindcss.com/docs/.
9. **IETF RFC 7519**, *JSON Web Token (JWT)*, and **PyJWT Documentation**, https://datatracker.ietf.org/doc/html/rfc7519.
10. **OWASP Cheat Sheet Series**, *Password Storage Cheat Sheet (PBKDF2-HMAC-SHA256 Iteration Recommendations)*, https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html.
11. **W3C WAI-ARIA Authoring Practices Guide (APG)**, *Dialog (Modal) Pattern & Keyboard Focus Management*, https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/.

---

# CHAPTER 30 — APPENDIX: IMPORTANT APIS, TEST EVIDENCE AND SUPPORTING MATERIAL

### Appendix A — Key API Request / Response Contracts

**1. Create Trip (`POST /api/v1/trips` → `201 Created`):**
```json
// Request
{
  "name": "Lisbon Spring Getaway 2027",
  "destination": "Lisbon, Portugal",
  "startDate": "2027-05-01",
  "endDate": "2027-05-05",
  "totalBudget": 500.00,
  "maxParticipants": 8
}
// Response excerpt: { "tripId": "...", "inviteCode": "AB-TML2", "myRoomRole": "leader", "status": "drafting" }
```

**2. Join Trip by Invitation Code (`POST /api/v1/invitations/join` → `200 OK`):**
```json
// Request
{ "inviteCode": "AB-TML2" }
// Response excerpt: { "tripId": "...", "membership": { "roomRole": "planner" }, "trip": { "name": "Lisbon Spring Getaway 2027", "participantCount": 2 } }
```

**3. Grounded AI Concierge Query (`POST /api/v1/trips/{trip_id}/ai/ask` → `200 OK`):**
```json
// Request
{
  "question": "Suggest a vegetarian dinner spot under 25 EUR",
  "category": "dinner",
  "budgetCeilingOverride": 25.00,
  "currency": "EUR"
}
// Response excerpt: { "suggestedVenueId": "v_3393", "sourceEvents": ["venue_3393", "venue_3392", "venue_3401", "venue_3404", "venue_3391"], "providerUsed": "deterministic", "fallbackUsed": false, "rejectedCount": 14 }
```

### Appendix B — Complete Test Suite Inventory

**Backend Pytest Modules (`272 passed`):**
1. `test_ai_concierge_qa.py` (`16`)
2. `test_ai_concierge_stage1.py` (`29`)
3. `test_auth_rbac.py` (`11`)
4. `test_conflicts_and_budget_engine.py` (`21`)
5. `test_constraint_engine_and_rag.py` (`27`)
6. `test_dashboard_and_interactions.py` (`19`)
7. `test_database_models.py` (`3`)
8. `test_day_index_regression.py` (`11`)
9. `test_health.py` (`67`)
10. `test_hybrid_recommendations.py` (`11`)
11. `test_milestone_5_1_ingestion_and_retrieval.py` (`3`)
12. `test_postgis_spatial.py` (`14`)
13. `test_realtime_war_room.py` (`7`)
14. `test_recommendations_eval.py` (`4`)
15. `test_trip_analytics_reconciliation.py` (`22`)
16. `test_trips_invitations_members.py` (`7`)

**Frontend Node Test Suites (`138 passed`):**
1. `auth_and_api_client.test.ts` (`11`)
2. `dashboard_and_rejoin.test.ts` (`10`)
3. `recommendation_and_interactions.test.ts` (`15`)
4. `analytics_visualization.test.ts` (`15`)
5. `analytics_modal.test.ts` (`18`)
6. `create_trip.test.ts` (`12`)
7. `itinerary_canvas.test.ts` (`21`)
8. `responsive_navigation.test.ts` (`8`)
9. `war_room_live_panels.test.ts` (`9`)
10. `chat_and_concierge.test.ts` (`10`)
11. `invitations_and_join.test.ts` (`9`)

### Appendix C — Supporting Repository Documentation & Artifacts
- `README.md` — Verified setup, startup (`:8001` backend / `:5173` frontend), testing, and deployment guide
- `docs/ARCHITECTURE.md` — Five-layer architecture and runtime vs. provisioned infrastructure boundaries
- `docs/API_SPECIFICATION.md` — Detailed REST and WebSocket payload schemas
- `docs/DATABASE_DESIGN.md` — Entity-relationship specifications and indexing design
- `docs/BENCHMARK_REPORT.md` — Scripted latency distributions and Precision@5 evaluation methodology
- `docs/PROJECT_RETROSPECTIVE.md` — Engineering decisions and remediation history
- `FINAL_PRD_ACCEPTANCE_MATRIX.md` & `FINAL_SUBMISSION_GAP_REPORT.md` — Final read-only 21-page PRD audit deliverables
