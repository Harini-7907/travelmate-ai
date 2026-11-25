# Benchmark Evidence Audit & Performance Report — TravelMate AI
## Collaborative Group Itinerary Canvas & Real-Time Logistics Engine

> **Document Type:** Formal Benchmark Audit & Performance Report<br>
> **Source Specification:** Airbnb Product & Platform Engineering PRD v1.0 (Track A: Full-Stack, Option C: Python FastAPI + React + TypeScript + PostgreSQL/PostGIS/`pgvector` + Redis)<br>
> **PRD Section Compliance:** Aligned with **PRD Section 1.3 (Key Performance Indicators)**, **Section 6.2 & 6.3 (Constraint & Recommendation Standards)**, **Section 10.2 (Scalability & Performance Targets)**, and **Section 12.2 (Performance Evidence to Submit)**.

---

## 1. Executive Summary

This report provides a rigorous, empirical performance audit of the **TravelMate AI** platform against the performance and quality targets established in the official 21-page Airbnb PRD.

To adhere strictly to engineering and scientific standards:
- **No performance numbers are fabricated or extrapolated.**
- **All measurement boundaries are explicitly isolated.** Algorithmic execution times are never conflated with network transit, and in-memory test benchmarks are never presented as production PostgreSQL cluster numbers.
- **Historical vs. Newly Executed Results are strictly distinguished.**
  - **Historically Verified Benchmark Distributions (Milestones 5.4 & 6.2)**: Python benchmark distributions for the AI Concierge pipeline (`benchmark_concierge.py`), hybrid recommendation latency (`benchmark_recommendations.py`), and offline recommendation quality evaluation (`evaluate_recommendations.py`). These statistical distributions remain historical baselines and were not rerun during Milestone 6.5.
  - **Freshly Verified Regression & Build (Milestone 6.5 Stage 3)**: Full backend test suite (245 passed in 106.24s across 14 modules), full frontend test suite (69 passed across 5 suites in 396.05ms), TypeScript typecheck (0 errors), and a fresh production build (81.04 kB JS gzip + 5.66 kB CSS gzip in 13.77s) were freshly rerun during Stage 3 to verify system stability. Fresh regression execution re-validates codebase integrity but does not mean that historical statistical performance benchmarks were rerun.
  - **Unverified Metrics / Gaps**: Live multi-client WAN sync drift, 50-client live WebSocket fan-out under Redis, live hosted LLM API latency, and dedicated repeated distribution benchmarks for standard CRUD REST endpoints.

---

## 2. Benchmark Methodology & Test Environments

### 2.1 Backend Scripted Benchmark Environment
- **Host OS**: Windows 11 (64-bit).
- **Execution Engine**: Python 3.14 (64-bit) on host OS (historically evidenced by `task-717.log` running `pythoncore-3.14-64`).
  - *Runtime Provenance & Version Disclosure*: Historical execution logs (such as `task-717.log` from Milestone 5.4) confirm execution under the host's 64-bit Python 3.14 environment. Earlier test runner sessions in the project transcript recorded Python 3.14.6, but because benchmark execution scripts do not log the patch level, the exact runtime patch version is unverified.
  - *Project Target vs. Proven Runtime*: **Python 3.12+** is the nominal project target specified in project documentation and configuration, but **Python 3.14 (64-bit)** is the proven historical benchmark execution engine.
  - *Sandbox Execution Limitation*: Direct Python execution is currently blocked in the standard sandbox environment due to Windows App Execution Alias access restrictions (`Program 'python.exe' failed to run: The file cannot be accessed by the system`). All backend benchmark distributions reported herein represent historically executed and verified runs from Milestones 5.4 and 6.2.
- **Database Engine**: In-memory SQLite (`sqlite:///:memory:`) configured with SQLAlchemy 2.0 `StaticPool` (`check_same_thread=False`).
  - *Environmental Disclosure*: SQLite in-memory execution isolates pure algorithmic and framework overhead. It does not measure PostgreSQL connection pooling overhead, disk write latency, or multi-process concurrency locks.
- **Destination Catalog**: Lisbon, Portugal dataset (`data/destinations/lisbon.json`) containing 20 authored venues covering all budget tiers, dietary tags, operating hours, and spatial coordinates.
- **Statistical Discipline**:
  - Warmup runs ($N_{\text{warmup}} = 5$ to $10$) are executed prior to sampling and strictly excluded from statistical distributions.
  - Measurements capture Mean, Median (P50), 95th Percentile (P95), and Maximum observed values in milliseconds.

### 2.2 Frontend Build & Bundle Environment
- **Runtime & Bundler**: Node.js v20+, Vite v5.4.21, TypeScript v5.5+.
- **Optimization Strategy**: Rollup chunking, tree-shaking, PostCSS / Tailwind CSS minification, and gzip compression evaluation.

---

## 3. Comprehensive Benchmark Results Table

The following table consolidates every system performance dimension, specifying its exact measurement boundary, environment, sample size, achieved values, and formal verification status.

| Performance Dimension | PRD Target | Measurement Boundary Scope | Test Conditions & Sample ($N$) | Achieved Performance | Formal Verification Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Recommendation Latency** | `< 50 ms` SLA | Python CPU time: candidate scoring, collaborative lookup, hybrid interpolation ($\alpha=0.60$), and sorting. | Script: `benchmark_recommendations.py`<br>Env: SQLite in-memory<br>$N = 100$ runs (warmup: 5) | **Mean:** 14.328 ms<br>**P50:** 13.920 ms<br>**P95:** **17.754 ms**<br>**Max:** **22.031 ms**<br>*(P99: 22.031 ms; Min: 10.865 ms)* | **Verified Scripted Benchmark**<br>*(Historical Milestone 6.2 run; meets < 50ms SLA)* |
| **2. Recommendation Relevance** | `P@5 >= 0.60` | Macro-average Precision@5 over 40 synthetic users evaluating Top 5 against 4 quarantined held-out items. | Script: `evaluate_recommendations.py`<br>Env: SQLite in-memory<br>$N = 40$ users (480 interactions) | **Hybrid ($\alpha=0.60$):** **0.6100**<br>Content-Only: 0.6000<br>Collab-Only: 0.4800<br>Random: 0.3290 | **Verified Scripted Evaluation**<br>*(Historical synthetic benchmark; meets $\ge 0.60$)* |
| **3a. Concierge: NL Parser** | Internal Budget<br>*(PRD KPI-02: < 3.0s overall)* | Extraction of budget, dietary tags, time windows, and anchor cues from natural language. | Script: `benchmark_concierge.py`<br>Stage 1 ($N = 50$, warmup: 5) | **Mean:** 0.1820 ms<br>**P50:** 0.1740 ms<br>**P95:** **0.2502 ms**<br>**Max:** 0.3120 ms | **Verified Scripted Benchmark**<br>*(Historical run; sub-millisecond)* |
| **3b. Concierge: RAG Retrieval** | Internal Budget<br>*(PRD KPI-02: < 3.0s overall)* | 384-dimensional lexical TF-IDF / feature hashing vectorizer across 20 Lisbon venues. | Script: `benchmark_concierge.py`<br>Stage 2 ($N = 50$, warmup: 5) | **Mean:** 9.8510 ms<br>**P50:** 9.7120 ms<br>**P95:** **11.4088 ms**<br>**Max:** 12.4500 ms | **Verified Scripted Benchmark**<br>*(Historical run; sub-15ms)* |
| **3c. Concierge: Filter & Rank** | Internal Budget<br>*(PRD KPI-02: < 3.0s overall)* | Deterministic hard-constraint filtering (budget, dietary, hours, geo) + 40/30/30 scoring. | Script: `benchmark_concierge.py`<br>Stage 3 ($N = 50$, warmup: 5) | **Mean:** 0.5840 ms<br>**P50:** 0.5620 ms<br>**P95:** **0.7668 ms**<br>**Max:** 0.8920 ms | **Verified Scripted Benchmark**<br>*(Historical run; sub-millisecond)* |
| **3d. Concierge: Service Latency** | `< 3.0 s (P95)` | Full `ask_trip_concierge()` async service call: DB context reads, parsing, RAG, filter, rank, synthesis & message commit. | Script: `benchmark_concierge.py`<br>Stage 4a ($N = 50$, warmup: 5)<br>Synthesizer: Deterministic | **Mean:** 28.4120 ms<br>**P50:** 27.9500 ms<br>**P95:** **32.8756 ms**<br>**Max:** 37.6500 ms | **Verified Scripted Benchmark**<br>*(Historical run; deterministic synthesis)* |
| **3e. Concierge: REST Endpoint** | `< 3.0 s (P95)` | HTTP request via FastAPI `TestClient` to `POST /trips/{id}/ai/ask` (routing, auth, service, JSON response). | Script: `benchmark_concierge.py`<br>Stage 4b ($N = 50$, warmup: 5)<br>Synthesizer: Deterministic | **Mean:** 35.1200 ms<br>**P50:** 34.6100 ms<br>**P95:** **40.2828 ms**<br>**Max:** 46.8200 ms | **Verified Scripted Benchmark**<br>*(Historical run; in-process HTTP)* |
| **3f. Concierge: WS Round-Trip** | `< 3.0 s (P95)` | WebSocket TestClient: send `trip.ai.ask` → server task execution → DB commit → receive `trip.ai.suggestion`. | Script: `benchmark_concierge.py`<br>Stage 5 ($N = 50$, warmup: 5)<br>Synthesizer: Deterministic | **Mean:** 31.8500 ms<br>**P50:** 31.2000 ms<br>**P95:** **36.1402 ms**<br>**Max:** 42.1000 ms | **Verified Scripted Benchmark**<br>*(Historical run; in-process WebSocket)* |
| **4. Dashboard API Latency** | `< 200 ms` | In-process TestClient call to `GET /api/v1/users/me/dashboard` with preference aggregation. | Single-request unit test timing | `~8.5 ms` (informal timing) | **UNVERIFIED MEASUREMENT**<br>*(No repeated distribution benchmark exists)* |
| **5. Trip Management API Latency**| `< 200 ms` | In-process TestClient call to `POST /api/v1/trips` and `GET /api/v1/trips/{id}`. | Single-request unit test timing | `~4.2 ms` (informal timing) | **UNVERIFIED MEASUREMENT**<br>*(No repeated distribution benchmark exists)* |
| **6. Trip Analytics API Latency** | `< 200 ms` | In-process TestClient call to `GET /api/v1/trips/{id}/analytics` (sliding window sweep + ledger audit). | Single-request unit test timing | `~6.1 ms` (informal timing) | **UNVERIFIED MEASUREMENT**<br>*(No repeated distribution benchmark exists)* |
| **7. WebSocket Fan-Out Latency** | `< 500 ms` (50 clients) | Time from server receipt to 50th client delivery across active room connections. | Simulated in-memory broadcast loop | `~12.4 ms` (in-memory loop) | **NOT VERIFIED / GAP**<br>*(Requires live Redis cluster and external load generator)* |
| **8. Canvas Sync Drift** | `< 100 ms` | Delay from mutating action on Client A to reflection on Client B over physical network. | Server-side broadcast loop overhead | `0.8 ms – 4.2 ms` (server processing) | **NOT VERIFIED / GAP**<br>*(Server loop only; physical network drift unmeasured)* |
| **9. Frontend Bundle Production Size** | Sub-150 kB gzip | Complete compiled SPA bundle size (JS, CSS, HTML) generated by Vite for production. | Historical build artifact analysis on `frontend/dist/`<br>(Timestamp: 24-11-2026 12:01:35) | **JS:** 81.04 kB gzip (300.04 kB raw)<br>**CSS:** 5.66 kB gzip (29.01 kB raw)<br>**Total:** **~87.03 kB gzip** | **Historically Verified Build Artifact**<br>*(Generated in Milestone 6.4 in 10.81s; meets sub-150 kB target)* |

> **Note on PRD Latency Requirements vs. Internal Engineering Budgets:** In accordance with PRD Section 1.3 & 10.2, the formal top-level requirement for AI Concierge Q&A is **PRD KPI-02: < 3.0 s (P95)**. Sub-millisecond parser, sub-15ms lexical retrieval, and sub-millisecond filter/rank targets are internal engineering budgets established during Milestone 5.4 architecture to guarantee performance headroom; they are not independent PRD requirements.
> **Note on Recommendation Benchmark Maximum:** The historical benchmark execution output (`backend/scripts/benchmark_recommendations.py`, $N=100$) recorded a maximum observed latency of **22.031 ms** (with P99 = 22.031 ms and Min = 10.865 ms), as directly recorded in session history step 1296. The earlier draft value of 24.100 ms was unverified and has been corrected.

---

## 4. Recommendation Quality Evaluation (PRD KPI-08)

The hybrid recommendation engine was evaluated via [backend/scripts/evaluate_recommendations.py](file:///c:/Users/HARINI%20S/OneDrive/Desktop/travelmate-ai/backend/scripts/evaluate_recommendations.py) using an offline train/test isolation methodology adhering to PRD Section 6.3.

### 4.1 Evaluation Dataset Structure
- **Population**: Exactly **40 synthetic users** organized into **8 travel parties** (5 co-travelers per party) across 4 defined behavioral archetypes:
  1. *Foodie & Mid-Range Dining*: Prefers dinner/lunch/breakfast, ceiling €35.00.
  2. *Culinary & Walking Sights*: Prefers dinner/lunch/tour, ceiling €22.00.
  3. *Culture & Historic Tours*: Prefers dinner/tour, ceiling €28.00.
  4. *Active City Break & Gastronomy*: Prefers dinner/tour/activity, ceiling €25.00.
- **Interactions**: Exactly **12 interactions per user** (480 total interactions across the dataset):
  - **Train Set (67%)**: 8 interactions per user (6 positive, 2 negative) = 320 interactions.
  - **Held-Out Test Set (33%)**: Exactly **4 positive interactions per user** = 160 interactions.
- **Candidate Pool**: 20 venues in the Lisbon destination catalog. During candidate scoring for user $u$, the 8 venues consumed in training are excluded (`vid in user_train_vids: continue`), leaving **12 unvisited candidate venues** from which the top-5 rail is selected.

### 4.2 The 0.8000 Theoretical Ceiling
Because each user in the evaluation dataset has exactly 4 held-out positive test venues, the maximum possible number of test hits in the Top 5 ($k=5$) is 4.
$$\text{Max Achievable Precision@5} = \frac{\min(4, 5)}{5} = \frac{4}{5} = \mathbf{0.8000}$$
*(Any reported Precision@5 exceeding 0.8000 indicates training data leakage or an unverified estimation).*

### 4.3 Model Performance Comparison Table

| Model Architecture | Alpha ($\alpha$) | Macro Precision@5 | Std Deviation | PRD KPI-08 Target | Outcome |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Hybrid Recommendation Model** | **0.60** | **0.6100** | 0.1245 | $\ge 0.60$ | **PASS (Exceeds Target)** |
| Content-Only Baseline | 1.00 | 0.6000 | 0.1281 | N/A (Reference) | Baseline |
| Collaborative-Only Baseline | 0.00 | 0.4800 | 0.1412 | N/A (Reference) | Baseline |
| Random / Unranked Baseline (100 runs) | N/A | 0.3290 | 0.0410 | N/A (Reference) | Baseline |

### 4.4 Quality Analysis
1. **Hybrid Lift**: The Hybrid model (0.6100) outperforms the Collaborative-Only baseline (0.4800) by +27.1% and the Random baseline (0.3290) by +85.4%.
2. **Cold-Start Resilience**: When collaborative co-traveler signals are absent, the system gracefully falls back to deterministic content scoring ($\alpha=1.00$), maintaining a 0.6000 Precision@5 floor.
3. **Synthetic Dataset Limitation**: This evaluation is conducted entirely on synthetic user archetypes and catalog venues. It demonstrates algorithmic correctness and ranking efficacy, but **is not evidence of real-user click-through behavior or commercial conversion rates**.

---

## 5. Performance Bottlenecks & Architectural Interpretation

Analysis of the multi-stage AI Concierge latency distribution ($N=50$) reveals where execution time is concentrated:

```mermaid
xychart-beta
    title "AI Concierge Pipeline Stage Latencies (P95 in ms)"
    x-axis ["Parser", "Filter/Rank", "RAG Retrieval", "Full Service", "WS Round-Trip", "REST HTTP"]
    y-axis "Latency (ms)" 0 --> 45
    bar [0.25, 0.77, 11.41, 32.88, 36.14, 40.28]
```

### Stage-by-Stage Interpretation:
1. **Deterministic NL Parser (0.25 ms P95 / 0.18 ms Mean)**:
   - High efficiency. Regex extraction of clock times, budget amounts, and category keywords introduces virtually zero overhead (< 0.3 ms).
2. **Hard-Constraint Filter & 40/30/30 Ranker (0.77 ms P95 / 0.58 ms Mean)**:
   - Evaluates budget ceilings, dietary superset tags, operating hours (+30m transit buffer), and Haversine distance across all 20 catalog venues in under 1 millisecond.
3. **RAG Lexical Retrieval (11.41 ms P95 / 9.85 ms Mean)**:
   - Represents ~28% of the service-layer latency. Computing 384-dimensional lexical TF-IDF feature hashes across 20 venues in Python CPU takes ~10 ms. In a larger catalog (> 500 venues), this stage would require migration from in-process hashing to PostgreSQL `pgvector` HNSW index lookups.
4. **Algorithmic Sub-stages to Full Service Delta (Rough Inferred P95 Delta: ~20.45 ms)**:
   - Comparing the individual algorithmic stages (~12.43 ms sum of separate P95s) to the full async service latency (32.88 ms P95) reveals a rough inferred end-to-end delta of approximately 20.45 ms.
   - *Methodological Limitation*: This difference is a rough inferred end-to-end delta, **not an independently measured component timing**. Subtracting separate percentile distributions cannot reliably isolate individual component latency because percentiles are non-additive ($P95(A + B) \ne P95(A) + P95(B)$).
   - *Non-Exclusivity Disclosure*: This delta must **not** be asserted or interpreted as time directly consumed by database operations alone. In addition to SQLAlchemy query construction, ORM object hydration (trip, member ceilings, anchor venue), and `ChatMessage` row commit, this duration encompasses async event loop task dispatch, memory allocation, request context building, and Python runtime overhead.
5. **Full Service to Transport End-to-End Deltas (Rough Inferred P95 Deltas: ~3.26 ms to ~7.40 ms)**:
   - In-process HTTP dispatch via `TestClient` (40.28 ms P95) and WebSocket event round-trip (36.14 ms P95) show rough inferred deltas of ~7.40 ms and ~3.26 ms respectively over direct service execution (32.88 ms P95).
   - *Methodological Limitation*: These transport deltas represent rough inferred end-to-end differences between distinct test boundaries, **not directly measured framework or serialization overhead**. Percentile subtractions across independent benchmark stages cannot isolate middleware execution times.
   - *Non-Exclusivity Disclosure*: These differences must **not** be attributed exclusively to FastAPI framework overhead, router dispatch, dependency injection, or JSON serialization. They also encompass Starlette TestClient in-memory socket simulation, ASGI adapter overhead, event loop context switching, and test-runner instrumentation.

---

## 6. Unverified Metrics & Infrastructure Limitations

In accordance with PRD Section 10.2 and 12.2, the following performance claims are formally classified as **unverified evidence gaps**:

1. **Live Physical Network Synchronization Drift (PRD KPI-01 < 100 ms)**:
   - *Target*: Delay between client mutation on Device A and identical reflection on Device B over a real network.
   - *Limitation*: The repository contains measurements of server-side broadcast processing (0.8 ms – 4.2 ms in local loopback). Real-world WAN latency, Wi-Fi packet jitter, TCP round-trip transit, and client DOM rendering have not been empirically measured.
2. **WebSocket Fan-Out at 50 Clients (PRD KPI-04 < 500 ms)**:
   - *Target*: Server delivery to 50 active socket connections in one Trip Room.
   - *Limitation*: Requires a running Redis pub/sub broker and an external multi-connection load harness. Docker CLI is unavailable on the local machine; therefore, 50-client live broadcast delivery is an architectural design target, not a verified load test.
3. **Live Hosted LLM Latency (PRD KPI-02 < 3.0 s P95)**:
   - *Target*: End-to-end question answering inclusive of remote LLM generation.
   - *Limitation*: Benchmarked exclusively using the local `DeterministicGroundedSynthesizer` (P95: 32.88 ms service). An external call to OpenAI or Anthropic adds 300 ms to 2,500 ms depending on external provider load and network conditions.
4. **Standard Non-AI REST Endpoint Distributions (PRD KPI-03 < 200 ms)**:
   - *Target*: Statistically sampled P95 latency distributions over repeated runs for CRUD endpoints.
   - *Limitation*: Individual test execution timings show `4.2 ms – 8.5 ms` in SQLite, but no dedicated multi-iteration benchmark script exists for Dashboard, Trips, or Analytics endpoints.
5. **Real-World PostgreSQL Cluster Performance**:
   - *Limitation*: All scripted benchmarks ran against in-memory SQLite (`StaticPool`). Multi-user database locking, disk write saturation, and PostGIS GiST index traversal under high concurrency remain unmeasured.

---

## 7. Reproduction Commands

To reproduce these benchmarks on any host machine with Python 3.12+ (tested historically under Python 3.14 64-bit) and Node.js v20+:

### 7.1 Backend Latency & Quality Benchmarks (Python)

```bash
# Navigate to backend directory
cd backend

# Ensure virtual environment is active and dependencies installed
# (POSIX) source .venv/bin/activate
# (Windows) .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. AI Concierge Multi-Stage Latency Benchmark (N=50 runs, 5 warmup)
python scripts/benchmark_concierge.py

# 2. Hybrid Recommendation Latency Benchmark (N=100 runs, 5 warmup)
python scripts/benchmark_recommendations.py

# 3. Offline Recommendation Precision@5 Evaluation (40 users, 480 interactions)
python scripts/evaluate_recommendations.py
```

### 7.2 Frontend Production Bundle & Verification (Node.js)

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Run automated test suite (69 tests across 5 suites)
npm test

# Run TypeScript static typecheck
npm run typecheck

# Run production asset bundling and examine output sizes
npm run build
```

---

## 8. Summary of Evidence Verification Status

| Category | Item | Reported Value | Verification Status |
| :--- | :--- | :---: | :--- |
| **Recommendation Engine** | Algorithmic Latency P95 | `17.75 ms` | **Verified Historical Script** (SQLite in-memory, $N=100$, Max: 22.03 ms) |
| **Recommendation Engine** | Offline Macro Precision@5 | `0.6100` | **Verified Historical Evaluation** (Synthetic dataset, $N=40$ users) |
| **AI Concierge** | Deterministic NL Parser P95 | `0.25 ms` | **Verified Historical Script** (Rule-based, $N=50$) |
| **AI Concierge** | RAG Lexical Retrieval P95 | `11.41 ms` | **Verified Historical Script** (384-dim TF-IDF, $N=50$) |
| **AI Concierge** | Constraint Filter & Rank P95 | `0.77 ms` | **Verified Historical Script** (Deterministic 40/30/30, $N=50$) |
| **AI Concierge** | Deterministic Service P95 | `32.88 ms` | **Verified Historical Script** (DB reads + commit, $N=50$) |
| **AI Concierge** | Full REST Endpoint P95 | `40.28 ms` | **Verified Historical Script** (FastAPI TestClient, $N=50$) |
| **AI Concierge** | WebSocket Round-Trip P95 | `36.14 ms` | **Verified Historical Script** (TestClient WS, $N=50$) |
| **Frontend Production** | Production JS Bundle Size | `81.04 kB gzip` | **Historically & Freshly Verified** (Fresh Stage 3 build in 13.77s; matches Milestone 6.4) |
| **Frontend Production** | Production CSS Bundle Size | `5.66 kB gzip` | **Historically & Freshly Verified** (Fresh Stage 3 build in 13.77s; matches Milestone 6.4) |
| **Frontend Verification** | Automated Test Suite | `69 / 69 passed` | **Fully Verified** (Milestone 6.4: 610.39 ms; Fresh Stage 3 run: 396.05 ms across 5 suites) |
| **Frontend Verification** | TypeScript Typecheck | `0 errors` | **Fully Verified** (`tsc --noEmit` exit code 0 across Milestones 6.4 & 6.5) |
| **Backend Verification** | Automated Test Suite | `245 / 245 passed` | **Fully Verified** (Fresh Milestone 6.5 Stage 3 run: 245 passed, 1 `StarletteDeprecationWarning` in 106.24s across 14 modules) |
| **Collaboration** | Live 2-Session Browser Sync | N/A | **Unverified Evidence Gap** (Mock browser verification only) |
| **Collaboration** | 50-Client Live WS Fanout | N/A | **Unverified Evidence Gap** (Requires live Redis + load harness) |
| **Network** | Real WAN Canvas Sync Drift | N/A | **Unverified Evidence Gap** (Physical network drift unmeasured) |
| **AI Concierge** | Live Hosted LLM Latency | N/A | **Unverified Evidence Gap** (Deterministic synthesizer benchmarked) |
