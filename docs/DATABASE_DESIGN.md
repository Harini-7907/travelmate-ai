# Database Design — TravelMate AI

> Designed for **PostgreSQL 16 + PostGIS + `pgvector`**, managed via **SQLAlchemy 2.0 (Async/Sync ORM)** and **Alembic** migrations, supplemented by **Redis** for room state caching and low-latency WebSocket pub/sub.

---

## 1. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o{ TRIPS : "leads (leader_user_id)"
    USERS ||--o{ TRIP_PARTICIPANTS : "joins"
    TRIPS ||--o{ TRIP_PARTICIPANTS : "has members"
    TRIPS ||--o{ ITINERARY_ITEMS : "contains schedule"
    VENUE_METADATA ||--o{ VENUE_DIETARY_TAGS : "tagged with"
    VENUE_METADATA ||--o{ ITINERARY_ITEMS : "pinned as"
    USERS ||--o{ ITINERARY_ITEMS : "pinned by"
    ITINERARY_ITEMS ||--o{ ITEM_VOTES : "contested in"
    USERS ||--o{ ITEM_VOTES : "casts"
    TRIPS ||--o{ CHAT_MESSAGES : "logs"
    USERS ||--o{ CHAT_MESSAGES : "authors"
    USERS ||--o{ INTERACTIONS : "generates"
    TRIPS ||--o{ INTERACTIONS : "context for"
    TRIPS ||--o{ BUDGET_RECORDS : "tracks financial records"
    BUDGET_RECORDS ||--o{ BUDGET_SPLITS : "split into"
    USERS ||--o{ BUDGET_SPLITS : "allocated to"
    ITINERARY_ITEMS ||--o{ BUDGET_RECORDS : "costed in"

    USERS {
        uuid id PK
        varchar email UK
        varchar password_hash
        varchar display_name
        varchar role "viewer | planner | leader | admin"
        numeric budget_ceiling
        jsonb dietary_tags
        timestamptz created_at
    }

    TRIPS {
        uuid id PK
        varchar name "e.g. Lisbon Autumn War Room"
        varchar invite_code UK "e.g. AB-7Q2K"
        uuid leader_user_id FK
        varchar destination
        date start_date
        date end_date
        numeric total_budget
        varchar status "drafting | live | finalized | leader_disconnected"
        int max_participants
        boolean is_locked
        timestamptz finalized_at "Nullable, set when trip finalized"
        timestamptz created_at
    }

    TRIP_PARTICIPANTS {
        uuid trip_id PK, FK
        uuid user_id PK, FK
        varchar room_role "viewer | planner | leader"
        numeric personal_budget_ceiling
        numeric weight_share "default 1.0 for weighted splits"
        boolean is_muted
        timestamptz joined_at
    }

    VENUE_METADATA {
        uuid id PK
        varchar external_id UK "e.g. v_3391"
        varchar destination
        varchar name
        varchar category "dinner | tour | lodging | transit | activity"
        numeric price_per_person
        time hours_open
        time hours_close
        double lat
        double lng
        geography location "PostGIS POINT(lng, lat)"
        double rating "0.0 to 5.0 for 30% ranking weight"
        text description
        vector embedding "pgvector(384) for RAG similarity"
    }

    VENUE_DIETARY_TAGS {
        uuid venue_id PK, FK
        varchar tag PK "vegetarian | vegan | halal | gluten-free | kosher | nut-free"
    }

    ITINERARY_ITEMS {
        uuid id PK
        uuid trip_id FK
        uuid venue_id FK
        int day_index
        time start_time
        time end_time
        varchar lifecycle_stage "drafting | voting | locked"
        uuid pinned_by_user_id FK
        int position_version "Optimistic concurrency counter"
        varchar split_type "even | weighted | custom"
        numeric custom_cost_override
        timestamptz vote_closes_at
        timestamptz updated_at
    }

    ITEM_VOTES {
        uuid itinerary_item_id PK, FK
        uuid user_id PK, FK
        uuid choice_venue_id FK
        timestamptz cast_at
    }

    BUDGET_RECORDS {
        uuid id PK
        uuid trip_id FK
        uuid itinerary_item_id FK "Nullable"
        uuid recorded_by_user_id FK "Nullable"
        varchar category
        varchar record_type "allocation | expense | adjustment"
        varchar split_type "even | weighted | custom"
        numeric total_amount "Exact Decimal(12,2)"
        varchar currency
        timestamptz created_at
    }

    BUDGET_SPLITS {
        uuid id PK
        uuid budget_record_id FK "Nullable"
        uuid itinerary_item_id FK "Nullable"
        uuid user_id FK
        numeric allocated_amount "Exact Decimal(12,2)"
        numeric weight_used "Decimal(8,4)"
        timestamptz created_at
    }

    CHAT_MESSAGES {
        uuid id PK
        uuid trip_id FK
        uuid user_id FK "Nullable for AI/system/conflict"
        varchar msg_type "chat | ai_answer | system | conflict"
        text body
        jsonb metadata "Reactions, sourceEvents, conflict details"
        bigint ts
        timestamptz created_at
    }

    INTERACTIONS {
        uuid id PK
        uuid user_id FK
        uuid trip_id FK
        uuid venue_id FK
        varchar destination
        varchar category
        boolean liked
        jsonb co_traveled_with "Array of co-traveler user IDs"
        timestamptz created_at
    }
```

---

## 2. PostgreSQL Extensions & Indexing Strategy

### Required Extensions
1. **`postgis`**: Provides accurate spherical distance calculations (`ST_DWithin`, `ST_DistanceSphere`) for the **2 km anchor proximity constraint** (`FR-2.4`) and the **40% proximity ranking score** (`FR-2.5`).
2. **`vector` (`pgvector`)**: Stores dense semantic embeddings (`vector(384)`) of venue descriptions, transit notes, and weather advisories for low-latency RAG retrieval (`FR-2.6`, `FR-2.7`).
3. **`uuid-ossp` / `pgcrypto`**: Generates collision-free UUID primary keys across distributed WebSocket workers.

### High-Performance Indexes
| Table | Index Definition | Query Accelerated |
| :--- | :--- | :--- |
| `venue_metadata` | `CREATE INDEX idx_venue_dest_coords ON venue_metadata (destination, lat, lng);` | Destination catalog lookup & bounding-box proximity filter (`GET /api/v1/destinations/{destination}/venues`). |
| `venue_metadata` | `CREATE INDEX idx_venue_location_gist ON venue_metadata USING GIST (location);` | PostGIS `ST_DWithin` radius queries around an anchor event. |
| `venue_metadata` | `CREATE INDEX idx_venue_embedding_hnsw ON venue_metadata USING hnsw (embedding vector_cosine_ops);` | Semantic RAG retrieval for natural-language AI Concierge questions. |
| `itinerary_items` | `CREATE INDEX idx_itinerary_trip_day ON itinerary_items (trip_id, day_index, start_time);` | Fast board state assembly and `< 1s` schedule overlap conflict detection. |
| `chat_messages` | `CREATE INDEX idx_chat_trip_ts ON chat_messages (trip_id, ts ASC);` | Session chat history pagination and post-trip analytics reconciliation. |
| `interactions` | `CREATE INDEX idx_interactions_user_dest ON interactions (user_id, destination, category);` | Hybrid recommendation engine training & user preference profile aggregation. |
| `budget_records` | `CREATE INDEX ix_budget_records_trip_category ON budget_records (trip_id, category);` | Trip budget ledger lookup and category expenditure breakdown. |
| `budget_splits` | `CREATE INDEX ix_budget_splits_user_item ON budget_splits (user_id, itinerary_item_id);` | Per-participant budget split reconciliation and headroom tracking. |

---

## 3. Optimistic Concurrency Control (Lock-Free Board Updates)

Per **PRD Section 7.2 & Section 9.4**, database row locks (`SELECT ... FOR UPDATE`) are **never** used to serialize concurrent drag-and-drop moves on the itinerary canvas. Instead:

1. Every row in `itinerary_items` maintains an integer `position_version` (initialized to `1`).
2. When a planner moves or edits an item, the client payload must include `expectedPositionVersion`.
3. The server executes an atomic conditional update:
   ```sql
   UPDATE itinerary_items
   SET day_index = :new_day,
       start_time = :new_start,
       end_time = :new_end,
       position_version = position_version + 1,
       updated_at = NOW()
   WHERE id = :item_id
     AND trip_id = :trip_id
     AND lifecycle_stage = 'drafting'
     AND position_version = :expected_position_version
   RETURNING *;
   ```
4. **If 1 row is returned**: The move succeeds; the server updates the in-memory/Redis room snapshot and broadcasts `trip.board.update` with `positionVersion = expected + 1` to all connected clients in `< 100ms`.
5. **If 0 rows are returned**: A concurrent edit already incremented `position_version` (or locked the item). The write fails fast without blocking, and the server immediately sends an explicit conflict notification + the current authoritative item state to the losing client so its UI reconciles cleanly.

---

## 4. Redis Caching & Real-Time State Layout

| Key Pattern | TTL | Purpose |
| :--- | :--- | :--- |
| `trip:{tripId}:board` | `24h` (write-through) | Authoritative in-memory snapshot of active itinerary items, `position_version` counters, and active votes for `< 100ms` reads and `< 2s` join resyncs. |
| `trip:{tripId}:presence` | `60s` (heartbeat refreshed) | Set of connected `{userId, role, socketId, lastPingMs}` entries for live room presence. |
| `trip:{tripId}:budget` | `24h` | Cached running per-person budget totals and headroom, recomputed atomically on board mutations. |
| `ws:channel:trip:{tripId}` | Pub/Sub stream | Multi-worker WebSocket broadcast bus ensuring horizontal scalability across processes. |

---

## 5. Alembic Database Migration History & Schema Evolution

The database schema is managed incrementally through Alembic migration revisions in `backend/alembic/versions/`:

### 5.1 Revision `0001_initial_schema` (`0001_initial_schema.py`)
- **Initial Baseline Schema**: Creates 11 core application tables:
  - `users`: Core identity, password hash, role (`viewer`, `planner`, `leader`, `admin`), personal budget ceiling, and dietary tags.
  - `trips`: Core trip metadata, destination, date window, total group budget, status (`drafting`, `live`, `finalized`, `leader_disconnected`), and unique invite code (`AB-XXXX`).
  - `trip_participants`: Many-to-many room membership mapping user IDs to room roles and individual split weights.
  - `venue_metadata`: Local destination catalog venues with pricing, operating hours, coordinates, ratings, and PostGIS geography / pgvector vector columns.
  - `venue_dietary_tags`: One-to-many dietary suitability tags associated with catalog venues.
  - `itinerary_items`: Pinned schedule events with day index, start/end clock times, lifecycle stage (`drafting`, `voting`, `locked`), and `position_version` optimistic concurrency counter.
  - `item_votes`: Contested-slot participant votes with composite PK `(itinerary_item_id, user_id)`.
  - `budget_records`: Authoritative trip budget ledger entries (`allocation`, `expense`, `adjustment`).
  - `budget_splits`: Exact `Decimal(12,2)` distributions assigned to participants.
  - `chat_messages`: Persistent room chat, AI answer citations, conflict alerts, and system notices.
  - `interactions`: User-venue affinity logs (`liked: true/false`) with `co_traveled_with` co-traveler context for recommendation filtering.

### 5.2 Revision `0002_add_trip_name` (`0002_add_trip_name.py`)
- **Revises**: `0001_initial_schema`
- **Schema Modification**: Adds explicit `name` column (`String(160)`, nullable=False, default="My Trip") to `trips` table to support human-readable war room identifiers.

### 5.3 Revision `0003_add_trip_finalized_at` (`0003_add_trip_finalized_at.py`)
- **Revises**: `0002_add_trip_name`
- **Schema Modification**: Adds `finalized_at` column (`DateTime(timezone=True)`, nullable=True) to `trips` table.
- **Analytics Alignment**: Supports deterministic calculation of planning duration in post-trip session analytics (`GET /api/v1/trips/{trip_id}/analytics`), ensuring duration is frozen upon finalization rather than tracking mutable `Trip.updated_at`.
