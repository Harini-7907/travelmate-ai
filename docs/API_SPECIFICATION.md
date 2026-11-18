# API & WebSocket Specification — TravelMate AI

> Complete contract for the **REST API (`/api/v1`)** and the **Real-Time WebSocket Sync Gateway (`/ws/trips/{tripId}`)** per **PRD Section 7.3**, **Section 6**, and **Section 10.1**.

---

## 1. Authentication & RBAC Model

### 1.1 JWT Authentication
- **Header**: `Authorization: Bearer <access_token>`
- **WebSocket Handshake**: `ws://localhost:8000/ws/trips/{tripId}?token=<access_token>`
- **Token Lifetime**: Access token `<= 60 minutes` (`3600s`); Refresh token `7 days`.

### 1.2 Four-Tier RBAC Matrix (Enforced Server-Side)

| Action / Endpoint | `viewer` | `planner` | `leader` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| View trip board, budget totals, chat history, presence | ✅ | ✅ | ✅ | ✅ |
| Pin / move / remove `drafting` itinerary items | ❌ (`403`) | ✅ | ✅ | ✅ |
| Cast vote on contested slot (`trip.vote.cast`) | ❌ (`403`) | ✅ | ✅ | ✅ |
| Ask AI Concierge questions (`POST /ai/ask`) | ✅ | ✅ | ✅ | ✅ |
| Open contested-slot vote (`trip.vote.open`) | ❌ (`403`) | ❌ (`403`) | ✅ | ✅ |
| Lock / unlock finalized item or override lock | ❌ (`403`) | ❌ (`403`) | ✅ | ✅ |
| Moderate room (mute, remove user, lock room, transfer Leader) | ❌ (`403`) | ❌ (`403`) | ✅ | ✅ |
| Upload & validate destination venue dataset (`/admin/destinations/upload`) | ❌ (`403`) | ❌ (`403`) | ❌ (`403`) | ✅ |

---

## 2. REST API Endpoints (`/api/v1`)

### 2.1 Health & Observability
#### `GET /api/v1/health`
Returns service readiness for container orchestrators and uptime checks.
```json
{
  "status": "healthy",
  "service": "travelmate-ai-backend",
  "version": "1.0.0",
  "components": {
    "api": "up",
    "database": "configured",
    "redis": "configured",
    "websocket_gateway": "up"
  },
  "timestamp": "2026-09-18T10:00:00Z"
}
```

---

### 2.2 Authentication & RBAC (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Register a user with `email`, `password`, `displayName`, `role`, `budgetCeiling`, `dietaryTags`; hashes password via OWASP PBKDF2-HMAC-SHA256 (`600,000` iterations) and returns `{ accessToken, refreshToken, tokenType: "bearer", expiresIn: 3600, user }`.
- `POST /api/v1/auth/login` — Authenticate credentials and receive `{ accessToken, refreshToken, tokenType: "bearer", expiresIn: 3600, user }`.
- `POST /api/v1/auth/refresh` — Exchange a valid `refreshToken` for a new short-lived `accessToken` (`<= 3600s`).
- `GET /api/v1/auth/me` — Return the authenticated user's profile and active RBAC role.
- `GET /api/v1/auth/permissions` — Return the authenticated user's active role and server-computed capability matrix (`can_view_board`, `can_pin_or_move_items`, `can_cast_vote`, `can_open_vote`, `can_lock_or_override_items`, `can_moderate_room`, `can_manage_venue_datasets`, `can_manage_user_roles`).
- `GET /api/v1/auth/roles/planner-access` — Server-enforced Planner+ check (`planner`, `leader`, `admin`; rejects `viewer` with `403`).
- `GET /api/v1/auth/roles/leader-access` — Server-enforced Leader+ check (`leader`, `admin`; rejects `viewer` and `planner` with `403`).
- `GET /api/v1/auth/roles/admin-access` — Server-enforced Admin-only check (`admin`; rejects `viewer`, `planner`, `leader` with `403`).
- `PATCH /api/v1/auth/users/{user_id}/role` — Admin-only endpoint to update a user's system-wide RBAC role.

---

### 2.3 Trip Room, Invitation & Participant Management (`/api/v1/trips` & `/api/v1/invitations`)

#### `POST /api/v1/trips` (Mandatory PRD Endpoint — Section 7.3.1)
Creates a new Trip Room, automatically assigns the authenticated creator as Trip Leader (`leader`), adds their `TripMembership` record, and issues a unique room invitation code (`AB-XXXX`).

**Request:**
```json
{
  "name": "Lisbon Autumn War Room",
  "destination": "Lisbon, Portugal",
  "startDate": "2026-11-10",
  "endDate": "2026-11-14",
  "totalBudget": 1200,
  "maxParticipants": 8
}
```

**Response `201 Created`:**
```json
{
  "id": "tr_44210",
  "tripId": "tr_44210",
  "name": "Lisbon Autumn War Room",
  "destination": "Lisbon, Portugal",
  "startDate": "2026-11-10",
  "endDate": "2026-11-14",
  "totalBudget": 1200.0,
  "maxParticipants": 8,
  "participantCount": 1,
  "inviteCode": "AB-7Q2K",
  "status": "drafting",
  "isLocked": false,
  "leaderUserId": "u_501",
  "myRoomRole": "leader",
  "createdAt": "2026-09-18T10:15:00Z",
  "updatedAt": "2026-09-18T10:15:00Z"
}
```

#### Complete Trip, Invitation & Member Endpoints

| Method & Endpoint | Required Permission | Status Codes & Error Codes | Description |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/trips` | Authenticated user | `201 Created`, `401`, `422` | Creates a Trip Room; creator automatically becomes `leader`. |
| `GET /api/v1/trips` | Authenticated user | `200 OK`, `401` | Lists only trips the current user belongs to (`{ trips: [...], total: N }`). |
| `GET /api/v1/trips/{trip_id}` | Trip Member (`viewer`+) or `admin` | `200 OK`, `403 NOT_TRIP_PARTICIPANT`, `404 TRIP_NOT_FOUND` | Retrieves full Trip Room metadata and caller's `myRoomRole`. |
| `PATCH /api/v1/trips/{trip_id}` | Trip `leader` or `admin` | `200 OK`, `400 INVALID_DATE_RANGE`, `403`, `404`, `409 CAPACITY_BELOW_CURRENT_MEMBERS` | Updates `name`, `destination`, `startDate`, `endDate`, `totalBudget`, `maxParticipants`, `status`, or `isLocked`. |
| `DELETE /api/v1/trips/{trip_id}?mode=delete\|close` | Trip `leader` or `admin` | `200 OK`, `403`, `404` | Deletes the trip (`mode=delete`) or finalizes/locks the trip and revokes pending invites (`mode=close`). |
| `POST /api/v1/invitations/join` | Authenticated user | `200 OK`, `400 INVITATION_EXPIRED` / `INVITATION_REVOKED`, `403 INVITATION_EMAIL_MISMATCH`, `404 INVALID_INVITATION_CODE`, `409 DUPLICATE_TRIP_MEMBERSHIP` / `PARTICIPANT_LIMIT_REACHED` | Joins a Trip Room via `inviteCode`; enforces expiry, revocation, duplicate prevention, and `maxParticipants`. |
| `POST /api/v1/trips/{trip_id}/invitations` | Trip `leader` or `admin` | `201 Created`, `403 ROLE_ESCALATION_FORBIDDEN`, `409 TRIP_CLOSED_OR_LOCKED` | Creates or regenerates (`regenerate=true`) a unique invitation code for `viewer` or `planner` roles. |
| `GET /api/v1/trips/{trip_id}/invitations` | Trip Member (`viewer`+) or `admin` | `200 OK`, `403`, `404` | Lists invitations for the trip; masks raw codes (`AB-****`) and invitee emails for non-leaders. |
| `DELETE /api/v1/trips/{trip_id}/invitations/{invitation_id}` | Trip `leader` or `admin` | `200 OK`, `403`, `404 INVITATION_NOT_FOUND` | Revokes an invitation (`status="revoked"`) and rotates the room's primary invite code if it matched. |
| `GET /api/v1/trips/{trip_id}/members` | Trip Member (`viewer`+) or `admin` | `200 OK`, `403`, `404` | Lists all participants with `roomRole`, `personalBudgetCeiling`, `weightShare`, `isMuted`, and `isLeader`. |
| `PATCH /api/v1/trips/{trip_id}/members/{user_id}` | Trip `leader` or `admin` | `200 OK`, `403 ROLE_ESCALATION_FORBIDDEN` / `LEADERSHIP_TRANSFER_REQUIRED`, `404 MEMBER_NOT_FOUND`, `409 LEADER_PROTECTION` | Updates a member's `roomRole` (`viewer`/`planner`), `weightShare`, `personalBudgetCeiling`, `isMuted`, or transfers leadership (`roomRole="leader", transferLeadership=true`). |
| `DELETE /api/v1/trips/{trip_id}/members/{user_id}` | Self (`viewer`/`planner`) or Trip `leader` / `admin` | `200 OK`, `403 INSUFFICIENT_ROOM_PERMISSIONS`, `404 MEMBER_NOT_FOUND`, `409 LEADER_CANNOT_BE_REMOVED` | Removes a participant (when called by Leader/Admin) or allows a non-leader member to leave safely; protects the active Trip Leader from removal without prior leadership transfer. |

---

### 2.4 Destination & Venue Catalog (`/api/v1/destinations`)

#### `GET /api/v1/destinations/{destination}/venues?near={lat,lng}&radiusKm={n}` (Mandatory PRD Endpoint — Section 7.3.2)
Returns venue metadata for a destination, optionally filtered by spatial proximity to an anchor coordinate.

**Response `200 OK`:**
```json
{
  "destination": "Lisbon, Portugal",
  "venues": [
    {
      "venueId": "v_3391",
      "name": "Taberna da Rua",
      "category": "dinner",
      "pricePerPerson": 22,
      "dietaryTags": ["vegetarian"],
      "hours": { "open": "11:00", "close": "22:00" },
      "coordinates": { "lat": 38.7139, "lng": -9.1394 }
    }
  ]
}
```

---

### 2.5 AI Travel Concierge & Deterministic Constraint Engine (`/api/v1/trips/{id}/ai`)

#### Deterministic Hard-Constraint Rejection Reason Codes
Every candidate venue excluded by `filter_candidates()` includes structured rejection details (`code`, `constraint`, `message`, `actual`, `required`):
- `CATEGORY_MISMATCH` (`category`): Venue category does not match requested category.
- `BUDGET_CEILING_EXCEEDED` / `MISSING_VENUE_PRICE` (`budget`): `price_per_person > effective_budget_ceiling` (where `effective_budget_ceiling` is the minimum across explicit request override, each participating traveler's personal ceiling, and the group ceiling).
- `MISSING_DIETARY_TAGS` (`dietary`): Venue tags do not contain the full union of active dietary requirements across all participating trip members.
- `OUTSIDE_OPERATING_HOURS` / `MISSING_OPERATING_HOURS` (`operating_hours`): Venue `[hours_open, hours_close]` does not contain `[requested_start - transit_buffer, requested_end + transit_buffer]`.
- `OUTSIDE_PROXIMITY_RADIUS` / `MISSING_VENUE_COORDINATES` / `MISSING_ANCHOR_COORDINATES` (`proximity`): Haversine distance from the anchor event exceeds `radiusKm` (default `2.0 km`).

#### Deterministic 40/30/30 Candidate Ranking Formula
Surviving candidates are scored and ranked by `rank_candidates()`:
$$\text{Score} = 0.40 \times \text{Proximity} + 0.30 \times \text{Rating} + 0.30 \times \text{BudgetHeadroom}$$
with component scores normalized to `[0.0, 1.0]` and deterministic tie-breaking (`final_score`, `proximity_score`, `rating_score`, `budget_headroom_score`, lowest `price_per_person`, `lexical_relevance`, ascending `venueId`).

#### `POST /api/v1/trips/{id}/ai/ask` (Mandatory PRD Endpoint — Section 7.3.3)
Submits a traveler's natural-language, constraint-bound question to the AI Concierge Engine. Filters candidates strictly through hard constraints (budget ceiling, dietary tags, operating hours + 30m transit buffer, and 2 km anchor proximity), ranks via 40% proximity / 30% rating / 30% budget headroom, and generates a grounded answer citing source venue IDs.

**Request:**
```json
{
  "userId": "u_733",
  "question": "Suggest a dinner spot near our 5 PM tour under $25/person",
  "anchorItemId": "it_9012"
}
```

**Response `200 OK`:**
```json
{
  "answer": "Taberna da Rua is a 6-minute walk from your 5 PM tour, has a vegetarian option, and runs about $22 per person.",
  "suggestedVenueId": "v_3391",
  "sourceEvents": ["venue_3391"],
  "generatedAt": "2026-09-18T10:24:47Z"
}
```

---

### 2.6 User Dashboard, Recommendations & Analytics (Epic 3)
- `GET /api/v1/users/me/dashboard` — Returns past/active trips, aggregated preference profile (budget range, dietary tags, top categories), and quick-rejoin rooms.
- `GET /api/v1/recommendations?tripId={id}` — Returns ranked *"Recommended for Your Group"* rail driven by the hybrid content-based + collaborative filtering model.
- `POST /api/v1/interactions` — Records user/group venue interaction (`liked`, `category`, `coTraveledWith`) and refreshes recommendations.
- `GET /api/v1/trips/{tripId}/analytics` — Returns planning duration, peak concurrent planners, total AI Concierge questions asked, conflicts flagged/resolved, and final per-person budget breakdown reconciled with the event log.
- `POST /api/v1/admin/destinations/upload` (`admin` only) — Validates and ingests a destination venue JSON/YAML dataset (checking positive price, valid dietary tag vocabulary, valid lat/lng ranges, and valid `open < close` hours).

---

## 3. Collaborative Board, Chat, Voting & Reconnection REST Endpoints

| Method & Endpoint | Required Role | Status & Error Codes | Description |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/trips/{trip_id}/ws-ticket` | Trip Member (`viewer`+) | `201 Created`, `403`, `404` | Issues a short-lived (`60s`), single-use cryptographic ticket (`wst_...`) for authenticating WebSocket handshakes without exposing JWTs in URLs/logs. |
| `GET /api/v1/trips/{trip_id}/presence` | Trip Member (`viewer`+) | `200 OK`, `403`, `404` | Returns live room presence roster (`participantCount`, `leaderOnline`, `activeParticipants`) without exposing emails or password hashes. |
| `GET /api/v1/trips/{trip_id}/sync?lastSequence={n}` | Trip Member (`viewer`+) | `200 OK`, `403`, `404` | Returns `currentSequence`, full `board` items, `recentChat`, `presence`, and `missedEvents` (`sequence > lastSequence`) for reconnection recovery. |
| `POST /api/v1/venues` | System Admin (`admin` only) | `201 Created`, `401 MISSING_TOKEN`, `403 INSUFFICIENT_PERMISSIONS`, `409 DUPLICATE_VENUE_ID`, `422` | Creates a destination venue record in `venue_metadata` (`admin` role strictly enforced server-side; `viewer`, `planner`, and `leader` are rejected with `403`). |
| `POST /api/v1/admin/destinations/upload` | System Admin (`admin` only) | `201 Created`, `401`, `403 INSUFFICIENT_PERMISSIONS`, `422 VALIDATION_ERROR` | Validates and idempotently ingests a destination venue dataset (`pricePerPerson > 0`, valid `dietaryTags` vocabulary, `lat/lng` ranges, `hours.open < hours.close`) and computes 384-dim lexical retrieval vectors. |
| `POST /api/v1/admin/destinations/seed` | System Admin (`admin` only) | `200 OK`, `401`, `403 INSUFFICIENT_PERMISSIONS` | Idempotently seeds the local `data/destinations/lisbon.json` 20-venue catalog into the database. |
| `GET /api/v1/destinations/{destination}/venues?near={lat,lng}&radiusKm={n}` | Public / Authenticated | `200 OK`, `400 INVALID_COORDINATES` | Lists destination venues with optional Haversine/PostGIS radius filtering (`PRD 7.3.2`). |
| `GET /api/v1/trips/{trip_id}/items` | Trip Member (`viewer`+) | `200 OK`, `403` | Lists all itinerary items ordered by `(dayIndex, startTime)`. |
| `POST /api/v1/trips/{trip_id}/items` | Trip `planner`, `leader`, `admin` | `201 Created`, `400 INVALID_DAY_INDEX`, `403`, `404 VENUE_NOT_FOUND` | Adds an itinerary item (`positionVersion=1`), persists to DB, and broadcasts `trip.board.item.created`. |
| `PATCH /api/v1/trips/{trip_id}/items/{item_id}` | Trip `planner`, `leader`, `admin` | `200 OK`, `403`, `404`, `409 STALE_ITEM_VERSION` / `ITEM_LOCKED` / `ITEM_IN_VOTING` | Updates an item after checking `expectedVersion == positionVersion`; increments `positionVersion` and broadcasts `trip.board.item.updated`. |
| `PATCH /api/v1/trips/{trip_id}/items/{item_id}/move` | Trip `planner`, `leader`, `admin` | `200 OK`, `403`, `404`, `409 STALE_ITEM_VERSION` / `ITEM_LOCKED` / `ITEM_IN_VOTING` | Moves an item to a new `dayIndex`/`startTime`/`endTime` with optimistic concurrency check and broadcasts `trip.board.item.moved`. |
| `DELETE /api/v1/trips/{trip_id}/items/{item_id}` | Trip `planner`, `leader`, `admin` | `200 OK`, `403`, `404`, `409 ITEM_LOCKED` / `ITEM_IN_VOTING` | Deletes an item from the DB and broadcasts `trip.board.item.deleted`. |
| `POST /api/v1/trips/{trip_id}/items/{item_id}/lock` | Trip `leader` or `admin` | `200 OK`, `403`, `404`, `409 STALE_ITEM_VERSION` | Locks (`lifecycleStage="locked"`) or unlocks (`"drafting"`) an itinerary item and broadcasts `trip.board.item.updated`. |
| `GET /api/v1/trips/{trip_id}/chat?limit=50&offset=0` | Trip Member (`viewer`+) | `200 OK`, `403` | Returns paginated persistent chat history ordered chronologically. |
| `POST /api/v1/trips/{trip_id}/chat` | Unmuted Trip Member (`viewer`+) | `201 Created`, `403 USER_MUTED`, `422` | Validates non-empty message (`1..2000` chars), deduplicates by `clientMessageId`, persists to DB, and broadcasts `trip.chat.message`. |
| `GET /api/v1/trips/{trip_id}/budget` | Trip Member (`viewer`+) | `200 OK`, `401`, `403`, `404` | Returns 100%-accurate `Decimal` budget reconciliation: `totalBudget`, `totalScheduledExpenditure`, non-negative `remainingGroupBudget`, `groupOverBudgetAmount`, `allocationMethod`, per-participant allocations & headroom, and per-item breakdowns. |
| `POST /api/v1/trips/{trip_id}/budget/records` | Trip `planner`, `leader`, `admin` | `201 Created`, `400 INVALID_SPLIT_WEIGHT` / `NEGATIVE_CUSTOM_ALLOCATION` / `CUSTOM_SPLIT_SUM_MISMATCH`, `403` | Persists an explicit `even`, `weighted`, or `custom` `BudgetRecord` + `BudgetSplit` allocation and broadcasts any resulting `trip.board.conflict` deltas. |
| `GET /api/v1/trips/{trip_id}/conflicts` | Trip Member (`viewer`+) | `200 OK`, `401`, `403`, `404` | Evaluates and returns deduplicated `activeConflicts` (`overlap` and `budgetBreach`), `resolvedConflicts` history, and measured `detectionLatencyMs`. |
| `GET /api/v1/trips/{trip_id}/items/{item_id}/vote` | Trip Member (`viewer`+) | `200 OK`, `403`, `404` | Returns current or resolved contested-slot vote tally and voters. |
| `POST /api/v1/trips/{trip_id}/items/{item_id}/vote/open` | Trip `leader` or `admin` | `200 OK`, `403`, `409 INVALID_VOTE_STATE_TRANSITION` | Transitions item `drafting -> voting`, sets candidate venues & expiration, and broadcasts `trip.vote.open`. |
| `POST /api/v1/trips/{trip_id}/items/{item_id}/vote/cast` | Trip `planner`, `leader`, `admin` | `200 OK`, `403`, `409 DUPLICATE_VOTE` / `VOTE_NOT_OPEN` / `VOTE_ALREADY_RESOLVED` | Records a single vote per participant in `item_votes` and broadcasts `trip.vote.cast` with updated tally. |
| `POST /api/v1/trips/{trip_id}/items/{item_id}/vote/resolve` | Trip `leader` or `admin` | `200 OK`, `403`, `409 VOTE_NOT_OPEN` / `VOTE_ALREADY_RESOLVED` | Resolves the vote, applies the winning venue to the item, locks the item (`voting -> locked`), and broadcasts `trip.vote.resolved`. |

---

## 4. WebSocket Event Contract (PRD Section 7.3.4 & Phase 4)

### Connection Endpoints & Authentication
- **Primary Endpoint**: `ws://<host>/api/v1/ws/trips/{trip_id}?ticket=<single_use_ticket>&lastSequence=<n>`
- **Alias Endpoint**: `ws://<host>/ws/trips/{trip_id}`
- **Supported Authentication Methods**:
  1. **Single-Use Ticket (Recommended)**: Obtain via `POST /api/v1/trips/{trip_id}/ws-ticket` and pass `?ticket=wst_...` (expires in 60s, consumed on first handshake).
  2. **Authorization Header**: `Authorization: Bearer <jwt_access_token>`
  3. **Token Query Parameter**: `?token=<jwt_access_token>`
- **Close Codes**:
  - `4001`: Unauthenticated, expired token/ticket, or reused single-use ticket.
  - `4003`: Authenticated user is not a participant of `{trip_id}`.
  - `4004`: Requested `{trip_id}` does not exist.

### Standard Event Envelope
Every outbound WebSocket event frame includes:
```json
{
  "event": "<event.name>",
  "eventId": "evt_8a91bc02f41290e1",
  "sequence": 14,
  "tripId": "tr_44210",
  "payload": {},
  "timestamp": "2026-11-17T14:30:00+00:00",
  "ts": 1763389800123
}
```

### Implemented WebSocket Events

| Event Name | Direction | Required Role | Description & Behavior |
| :--- | :--- | :--- | :--- |
| `trip.sync.state` | Server → Client | `viewer`+ | Sent immediately upon connection and in response to `trip.sync.request`; contains `currentSequence`, `board`, `recentChat`, `presence`, and `missedEvents`. |
| `trip.sync.request` | Client → Server | `viewer`+ | Requests state resynchronization and missed events since `payload.lastSequence`. |
| `trip.sync.ping` / `trip.sync.pong` | Bidirectional | `viewer`+ | Measures connection latency (`clientSentAt`, `serverReceivedAt`). |
| `trip.presence.update` | Server → Client | `viewer`+ | Broadcast when a user joins (`action="joined"`), reconnects (`"reconnected"`), sends heartbeat (`"active"`), or closes their last active session (`"disconnected"`). Multi-tab aware. |
| `trip.board.item.created` | Server → Client (`create` from Client) | `planner`+ | Emitted after DB commit when a new item is pinned (`positionVersion=1`). |
| `trip.board.item.updated` / `trip.board.update` | Bidirectional | `planner`+ (`leader` for lock) | Emitted after DB commit when an item is edited, locked, or unlocked (`positionVersion + 1`). |
| `trip.board.item.moved` | Server → Client (`move` from Client) | `planner`+ | Emitted after DB commit when an item is moved to a new day/time slot (`positionVersion + 1`). |
| `trip.board.item.deleted` | Server → Client (`delete` from Client) | `planner`+ | Emitted after DB commit when an item is removed from the board. |
| `trip.board.conflict` | Server → Client | `planner`+ | Sent directly to the losing client when a move/edit specifies a stale `expectedVersion` (`conflictType="versionConflict"`, includes `currentVersion` and authoritative `currentItem`). |
| `trip.chat.message` | Bidirectional | Unmuted `viewer`+ | Persists message in `chat_messages` and broadcasts to room (`messageId`, `userId`, `senderName`, `body`, `tsSeconds`). |
| `trip.vote.open` | Bidirectional | `leader` / `admin` | Opens a contested-slot vote (`drafting -> voting`) and broadcasts candidate venues & expiration. |
| `trip.vote.cast` | Bidirectional | `planner`+ | Persists single participant vote in `item_votes` and broadcasts live `tally` and `totalVotes`. |
| `trip.vote.resolved` | Bidirectional | `leader` / `admin` | Tallies votes, applies `winningVenueId` to the board item, transitions item to `locked`, and broadcasts resolution. |
| `trip.error` | Server → Client | Any | Returned to sender on unknown event types (`UNKNOWN_EVENT_TYPE`), validation errors (`VALIDATION_ERROR`), duplicate votes (`DUPLICATE_VOTE`), or unauthorized actions (`INSUFFICIENT_ROOM_PERMISSIONS`). |
