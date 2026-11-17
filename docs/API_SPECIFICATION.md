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

### 2.5 AI Travel Concierge (`/api/v1/trips/{id}/ai`)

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

## 3. WebSocket Event Contract (PRD Section 7.3.4)

### Connection Endpoint
`ws://<host>/ws/trips/{tripId}?token=<jwt_access_token>`

### Standard Event Envelope
Every client-to-server and server-to-client WebSocket frame adheres strictly to the PRD envelope:
```json
{
  "event": "<event.name>",
  "tripId": "tr_44210",
  "payload": {},
  "ts": 1690000000123
}
```

### Mandatory Core Events

| Event Name | Direction | Payload Schema | Description |
| :--- | :--- | :--- | :--- |
| `trip.board.update` | Bidirectional | `{ "itemId": "it_9012", "venueId": "v_3391", "dayIndex": 1, "startTime": "17:00", "endTime": "18:30", "lifecycleStage": "drafting", "positionVersion": 4 }` | Broadcasts atomic pin, move, or lock mutations across all connected planners in `< 100ms`. |
| `trip.board.conflict` | Server → Client | `{ "conflictType": "overlap" \| "budgetBreach" \| "versionConflict", "itemIds": ["it_9012", "it_9015"], "details": "..." }` | Emitted within `< 1s` when a schedule overlap or budget ceiling breach occurs, or immediately to the losing client on a stale `positionVersion` move. |
| `trip.presence.update` | Server → Client | `{ "participantId": "u_733", "action": "joined" \| "left" \| "leader_disconnected", "participantCount": 4 }` | Live room presence roster and deterministic Leader disconnect notification. |
| `trip.chat.message` | Bidirectional | `{ "messageId": "msg_101", "userId": "u_733", "body": "Let's book the 5 PM tour!", "tsSeconds": 1690000000, "reactions": {} }` | Real-time group chat message, typing status, or emoji reaction update. |
| `trip.vote.open` | Bidirectional (`leader`) | `{ "itemId": "it_9012", "candidateVenueIds": ["v_3391", "v_3395"], "closesAt": 1690000060000 }` | Transitions item to `voting` stage and opens a timed group vote. |
| `trip.vote.cast` | Client → Server (`planner`+) | `{ "itemId": "it_9012", "userId": "u_733", "choiceVenueId": "v_3391" }` | Records a single vote per participant for the contested slot. |
| `trip.vote.resolved` | Server → Client | `{ "itemId": "it_9012", "winningVenueId": "v_3391", "tally": { "v_3391": 3, "v_3395": 1 } }` | Tallied by the AI Concierge; applies winning venue to the board simultaneously for all clients. |
| `trip.ai.suggestion` | Server → Client | `{ "questionId": "q_88", "userId": "u_733", "answer": "...", "suggestedVenueId": "v_3391", "sourceEvents": ["venue_3391"] }` | Real-time broadcast of grounded AI Concierge suggestion to the room. |
| `trip.sync.ping` / `trip.sync.pong` | Bidirectional | `{ "clientSentAt": 1690000000100, "serverReceivedAt": 1690000000112 }` | Measures connection quality and verifies `< 100ms` sync drift target. |
