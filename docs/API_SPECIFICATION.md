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

#### `POST /api/v1/trips/{trip_id}/ai/ask` (Mandatory PRD Endpoint — Section 7.3.3)
Submits a traveler's natural-language, constraint-bound question to the shared Grounded AI Concierge service (`ask_trip_concierge()`). Enforces deterministic hard constraints across all active trip members, ranks surviving candidates via the 40/30/30 PRD formula, synthesizes a grounded EUR answer (deterministic by default or optional hosted OpenAI-compatible LLM with strict structured-ID grounding validation), persists `ChatMessage(msg_type="ai_answer")`, and broadcasts `trip.ai.suggestion` to connected Trip Room WebSocket participants **after** commit.

- **Authentication**: Required (`Authorization: Bearer <access_token>`).
- **Authorization**: Trip Room member (`viewer`, `planner`, `leader`, or `admin`). Non-members receive `403 NOT_A_TRIP_MEMBER`.
- **Identity Anti-Spoofing & Cross-Trip Isolation**:
  - Authenticated identity comes exclusively from the verified JWT and `{trip_id}` path parameter.
  - Optional `userId` / `tripId` payload fields are rejected with `403 USER_IDENTITY_MISMATCH` / `403 TRIP_IDENTITY_MISMATCH` if they do not match the authenticated user or `{trip_id}`.
  - `anchorItemId` is queried strictly within `{trip_id}`; referencing an item from another trip returns `404 ANCHOR_ITEM_NOT_FOUND` with zero data leakage.
- **Currency Safety**: Venue catalog prices are stored and compared in `EUR` using exact `Decimal`. Explicit non-EUR `currency` values (`USD`, `INR`, `GBP`, `JPY`, etc.) are rejected with `422`. Non-EUR amounts written in natural language (e.g., `"under $25/person"`, `"under ₹1500"`) are **never** silently converted to `EUR`; the endpoint returns `200 OK` with `needsClarification: true` explaining the EUR-only limitation.

**Request (`application/json`):**
```json
{
  "question": "Suggest a vegetarian dinner spot with petiscos near our 5 PM tour under €25/person",
  "anchorItemId": "9f84b2c1-3d1e-4a7b-9c2a-8b1f2e3a4c5d",
  "budgetCeilingOverride": "25.00",
  "currency": "EUR",
  "radiusKm": 2.0,
  "category": "dinner",
  "dietaryTags": ["vegetarian"],
  "maxRecommendations": 5
}
```
*(All fields except `question` are optional.)*

**Response `200 OK` (Grounded Eligible Recommendations):**
```json
{
  "answer": "Top grounded recommendation in Lisbon, Portugal: Jardim Vegetariano do Chiado (v_3392) | €19.00/person | rating 4.80/5 | 0.83 km from anchor | open 12:00–23:00 | dietary: vegetarian, vegan, halal, gluten-free, dairy-free, nut-free. Other verified options: Taberna da Rua (v_3391, €22.00/person, rating 4.70/5, 0.52 km away); Mouraria Halal Grill & Mezze (v_3393, €16.00/person, rating 4.60/5, 0.31 km away). All listed venues passed deterministic hard constraints: budget <= €25.00/person (EUR); group dietary requirements (vegetarian); within 2.00 km of Castelo de Sao Jorge Guided Sunset Tour; operating hours (after 18:00 (+30 min transit buffer)).",
  "suggestedVenueId": "v_3392",
  "recommendedVenueIds": ["v_3392", "v_3391", "v_3393", "v_3404", "v_3399"],
  "sourceEvents": ["venue_3392", "venue_3391", "venue_3393", "venue_3404", "venue_3399"],
  "recommendations": [
    {
      "venueId": "v_3392",
      "internalVenueId": "4c2d1e0a-1111-4222-8333-555566667777",
      "venueName": "Jardim Vegetariano do Chiado",
      "category": "dinner",
      "pricePerPerson": "19.00",
      "currency": "EUR",
      "rating": 4.8,
      "dietaryTags": ["vegetarian", "vegan", "halal", "gluten-free", "dairy-free", "nut-free"],
      "openTime": "12:00",
      "closeTime": "23:00",
      "distanceKm": 0.8293,
      "scores": {
        "proximity": 0.585361,
        "rating": 0.96,
        "budgetHeadroom": 0.24,
        "final": 0.594144,
        "lexicalRelevance": 0.142857
      }
    }
  ],
  "sources": [
    {
      "sourceId": "venue_3392",
      "venueId": "v_3392",
      "venueName": "Jardim Vegetariano do Chiado",
      "destination": "Lisbon, Portugal",
      "category": "dinner",
      "pricePerPerson": "19.00",
      "currency": "EUR",
      "rating": 4.8,
      "dietaryTags": ["vegetarian", "vegan", "halal", "gluten-free", "dairy-free", "nut-free"],
      "openTime": "12:00",
      "closeTime": "23:00"
    }
  ],
  "constraintsApplied": {
    "effectiveBudgetCeiling": "25.00",
    "currency": "EUR",
    "requiredDietaryTags": ["vegetarian"],
    "category": "dinner",
    "requestedStartTime": "18:00",
    "requestedEndTime": null,
    "anchorItemId": "9f84b2c1-3d1e-4a7b-9c2a-8b1f2e3a4c5d",
    "anchorTitle": "Castelo de Sao Jorge Guided Sunset Tour",
    "radiusKm": 2.0,
    "proximityApplied": true,
    "transitBufferMinutes": 30,
    "transitBufferApplied": true
  },
  "parsedPreferences": {
    "explicitFields": ["anchor_keyword", "anchor_time", "budget_ceiling", "category", "currency", "dietary_tags"],
    "extractedCategory": "dinner",
    "extractedBudgetCeiling": "25.00",
    "extractedCurrency": "EUR",
    "currencyExplicitlySpecified": true,
    "unsupportedCurrencyDetected": null,
    "unsupportedCurrencyAmount": null,
    "extractedDietaryTags": ["vegetarian"],
    "extractedStartTime": null,
    "extractedEndTime": null,
    "timeOfDayHint": null,
    "extractedRadiusKm": null,
    "anchorTimeHint": "17:00",
    "anchorKeywordHint": "tour",
    "needsClarification": false,
    "clarificationReason": null
  },
  "rejectedCount": 15,
  "rejectionHighlights": [
    {
      "venueId": "v_3396",
      "venueName": "Belcanto Michelin Tasting Room",
      "reasonCodes": ["BUDGET_CEILING_EXCEEDED"],
      "messages": ["Venue price (165.00) exceeds effective budget ceiling (25.00)."]
    }
  ],
  "needsClarification": false,
  "clarificationReason": null,
  "providerUsed": "deterministic",
  "fallbackUsed": false,
  "fallbackReason": null,
  "messageId": "1a2b3c4d-5e6f-4789-abcd-0123456789ef",
  "generatedAt": "2026-11-18T17:22:10Z",
  "latencyMs": 3.412
}
```

**Validation & Error Responses (`POST /api/v1/trips/{trip_id}/ai/ask`):**

| HTTP Status | Error Code | Trigger Condition |
| :--- | :--- | :--- |
| `401 Unauthorized` | `MISSING_TOKEN` / `INVALID_TOKEN` | Missing, malformed, or expired Bearer JWT. |
| `403 Forbidden` | `NOT_A_TRIP_MEMBER` | Authenticated user does not belong to `{trip_id}`. |
| `403 Forbidden` | `USER_IDENTITY_MISMATCH` / `TRIP_IDENTITY_MISMATCH` | Payload `userId` or `tripId` conflicts with authenticated user or target `{trip_id}`. |
| `404 Not Found` | `TRIP_NOT_FOUND` | `{trip_id}` does not exist. |
| `404 Not Found` | `ANCHOR_ITEM_NOT_FOUND` | `anchorItemId` does not exist within `{trip_id}` (including items belonging to another trip). |
| `422 Unprocessable Entity` | Pydantic Validation Error | Blank `question`, non-positive `budgetCeilingOverride`, unsupported explicit `currency` (non-`EUR`), unsupported `category`/`dietaryTags`, `radiusKm <= 0` or `> 50`, or `requestedEndTime <= requestedStartTime`. |
| `200 OK` (`needsClarification: true`) | N/A | Unsupported foreign currency detected in natural-language text (e.g., USD `$`, INR `₹`, GBP `£`, JPY `¥`), non-positive NL budget, reversed NL time window, or ambiguous/under-specified question (`"help"`, `"any ideas?"`). Returns `suggestedVenueId: null`, `recommendations: []`. |
| `200 OK` (Zero Eligible Venues) | N/A | Hard constraints eliminate all venues in the destination. Returns `suggestedVenueId: null`, `recommendations: []`, `sourceEvents: []`, `rejectedCount > 0`, and deterministic constraint exclusion summary without invoking an LLM. |

---

### 2.6 User Dashboard, Recommendations & Analytics (Epic 3)

#### `GET /api/v1/recommendations` (PRD Section 6.3 & FR-3.2)
Returns the ranked *"Recommended for Your Group"* rail for an active Trip Room, evaluated via the hybrid content-based + collaborative filtering model. Hard constraints strictly filter candidates before scoring.

**Query Parameters:**
- `tripId` (string, required): UUID of the Trip Room.
- `limit` (integer, optional, default: `5`, max: `20`): Maximum recommendations to return in the rail.
- `category` (string, optional): Filter candidates to a specific category (e.g. `dinner`, `tour`, `lunch`).
- `alpha` (float, optional, default: `0.60`, range: `[0.0, 1.0]`): Content-to-collaborative interpolation weight.

**Headers:**
- `Authorization: Bearer <access_token>`

**RBAC Authorization:**
- Trip Participant (`viewer`, `planner`, `leader`, `admin`). Non-members are rejected with `403 NOT_TRIP_PARTICIPANT`.

**Response `200 OK` Example:**
```json
{
  "tripId": "tr_44210",
  "destination": "Lisbon, Portugal",
  "totalEligibleCount": 18,
  "rejectedCount": 2,
  "alpha": 0.60,
  "userHasInteractions": true,
  "items": [
    {
      "venueId": "v_3391",
      "name": "Taberna da Rua",
      "category": "dinner",
      "pricePerPerson": 22.00,
      "rating": 4.70,
      "dietaryTags": ["vegetarian", "gluten-free"],
      "contentScore": 0.8625,
      "collaborativeScore": 0.7311,
      "hybridScore": 0.8099,
      "recommendationReason": "You previously liked this venue; endorsed by your Lisbon travel group and peers.",
      "hours": {
        "open": "18:00",
        "close": "23:30"
      },
      "coordinates": {
        "lat": 38.7115,
        "lng": -9.1412
      }
    }
  ],
  "recommendations": [ /* same array as items for client convenience */ ],
  "rejectionHighlights": [
    {
      "venueId": "v_3396",
      "venueName": "Belcanto Michelin Tasting Room",
      "reasonCodes": ["BUDGET_CEILING_EXCEEDED"]
    }
  ]
}
```

**Cold-Start Behavior:**
- When the requesting user has logged 0 interactions, `userHasInteractions` is `false`, `collaborativeScore` is neutral (`0.50`), and `contentScore` falls back to the deterministic profile formula (`0.40 * rating + 0.35 * headroom + 0.25 * dietary`).
- `recommendationReason` transparently reports: `"Highly rated {category} fitting your profile; fits your group's constraints; no collaborative feedback is available yet."`
- Never outputs `"Popular option"` without collaborative feedback evidence.

**Validation & Error Responses:**
| HTTP Status | Error Code | Trigger Condition |
| :--- | :--- | :--- |
| `401 Unauthorized` | `MISSING_TOKEN` / `INVALID_TOKEN` | Missing or invalid Bearer JWT. |
| `403 Forbidden` | `NOT_TRIP_PARTICIPANT` | Authenticated user is not an active participant of `{tripId}`. |
| `404 Not Found` | `TRIP_NOT_FOUND` | `{tripId}` does not exist. |
| `200 OK` (Zero Eligible) | N/A | Hard constraints eliminate all candidates. Returns `items: []`, `totalEligibleCount: 0`, and `rejectionHighlights`. |

---

### 2.7 User Dashboard, Preferences & Interaction Logging (PRD Section 6.3 & FR-3.1)

#### 2.7.1 `GET /api/v1/users/me/dashboard`
Retrieves the authenticated user's personal travel dashboard, providing categorized trips (`activeTrips`, `pastTrips`, `finalizedTrips`, and `quickRejoinTrips`), trip-level summary statistics, and aggregated travel preference profile.

**Headers:**
- `Authorization: Bearer <access_token>`

**RBAC Authorization:**
- Any authenticated user (`viewer`, `planner`, `leader`, `admin`).

**Response `200 OK` (`UserDashboardResponse`):**
```json
{
  "user": {
    "userId": "u_501",
    "displayName": "Sofia Leader",
    "email": "sofia@example.com",
    "role": "leader",
    "budgetCeiling": 35.00,
    "currency": "EUR",
    "dietaryTags": ["vegetarian", "gluten-free"],
    "favoredCategories": ["dinner", "tour"],
    "dislikedCategories": ["lodging"],
    "categoryAffinities": [
      {
        "category": "dinner",
        "positiveCount": 6,
        "negativeCount": 1,
        "netScore": 5
      },
      {
        "category": "tour",
        "positiveCount": 3,
        "negativeCount": 0,
        "netScore": 3
      }
    ],
    "totalInteractions": 10,
    "positiveInteractions": 9,
    "negativeInteractions": 1
  },
  "activeTrips": [
    {
      "tripId": "tr_44210",
      "name": "Lisbon Autumn War Room",
      "destination": "Lisbon, Portugal",
      "startDate": "2026-11-10",
      "endDate": "2026-11-14",
      "status": "live",
      "myRoomRole": "leader",
      "isLeader": true,
      "participantCount": 4,
      "totalBudget": 1200.00,
      "currency": "EUR",
      "canRejoin": true,
      "rejoinWsUrl": null,
      "inviteCode": "AB-7Q2K",
      "createdAt": "2026-09-18T10:15:00Z"
    }
  ],
  "pastTrips": [],
  "finalizedTrips": [],
  "quickRejoinTrips": [
    {
      "tripId": "tr_44210",
      "name": "Lisbon Autumn War Room",
      "destination": "Lisbon, Portugal",
      "startDate": "2026-11-10",
      "endDate": "2026-11-14",
      "status": "live",
      "myRoomRole": "leader",
      "isLeader": true,
      "participantCount": 4,
      "totalBudget": 1200.00,
      "currency": "EUR",
      "canRejoin": true,
      "rejoinWsUrl": null,
      "inviteCode": "AB-7Q2K",
      "createdAt": "2026-09-18T10:15:00Z"
    }
  ],
  "summary": {
    "totalTrips": 1,
    "activeTripCount": 1,
    "pastTripCount": 0,
    "finalizedTripCount": 0
  }
}
```

**Trip Categorization Invariants:**
- `activeTrips`: Trip status is `drafting`, `live`, or `leader_disconnected`, and `endDate >= today`.
- `pastTrips`: Trip `endDate < today` and status is not `finalized`.
- `finalizedTrips`: Trip status is `finalized` or `finalizedAt` timestamp is set.
- `quickRejoinTrips`: Active trips where the authenticated user is an active participant (`canRejoin == true`).

**Error Responses:**
- `401 Unauthorized`: Missing, expired, or invalid JWT access token.

---

#### 2.7.2 `GET /api/v1/users/me/preferences`
Retrieves the user's personal travel preferences aggregated deterministically from their user profile settings and recorded venue/category interaction history.

**Headers:**
- `Authorization: Bearer <access_token>`

**RBAC Authorization:**
- Any authenticated user (`viewer`, `planner`, `leader`, `admin`).

**Response `200 OK` (`TravelPreferenceProfileSchema`):**
```json
{
  "userId": "u_501",
  "displayName": "Sofia Leader",
  "email": "sofia@example.com",
  "role": "leader",
  "budgetCeiling": 35.00,
  "currency": "EUR",
  "dietaryTags": ["vegetarian", "gluten-free"],
  "favoredCategories": ["dinner", "tour"],
  "dislikedCategories": ["lodging"],
  "categoryAffinities": [
    {
      "category": "dinner",
      "positiveCount": 6,
      "negativeCount": 1,
      "netScore": 5
    }
  ],
  "totalInteractions": 7,
  "positiveInteractions": 6,
  "negativeInteractions": 1
}
```

**Affinity Computation Rules:**
- `netScore` = `positiveCount - negativeCount`.
- `favoredCategories`: Categories with `netScore > 0`, ordered descending by `netScore`.
- `dislikedCategories`: Categories with `netScore < 0`, ordered ascending by `netScore`.

---

#### 2.7.3 `POST /api/v1/interactions`
Records a user-venue affinity interaction (`liked: true` or `liked: false`) for an explicit venue or destination category. Updates recommendation scoring dynamically without requiring offline batch retraining.

**Headers:**
- `Authorization: Bearer <access_token>`
- `Content-Type: application/json`

**RBAC Authorization:**
- Any authenticated user.

**Request Body (`InteractionCreateRequest`):**
```json
{
  "venueId": "v_3391",
  "destination": "Lisbon, Portugal",
  "category": "dinner",
  "liked": true,
  "tripId": "tr_44210",
  "coTraveledWith": ["u_502", "u_503"]
}
```

**Anti-Spoofing & Security Validation:**
- User identity is derived strictly from the verified JWT `sub` claim. If client provides `userId` in the payload, it must match `current_user.id`; mismatch returns `403 USER_IDENTITY_MISMATCH`.
- Either `venueId` or both `destination` and `category` must be provided; otherwise returns `422 Unprocessable Entity`.
- When `venueId` is supplied, `destination` and `category` are populated automatically from the authoritative venue catalog if omitted.
- `coTraveledWith` participant IDs are sanitized, trimmed, and deduplicated.

**Response `201 Created` (`InteractionResponse`):**
```json
{
  "id": "ix_8901ab23",
  "userId": "u_501",
  "tripId": "tr_44210",
  "venueId": "v_3391",
  "destination": "Lisbon, Portugal",
  "category": "dinner",
  "liked": true,
  "coTraveledWith": ["u_502", "u_503"],
  "createdAt": "2026-09-18T14:20:00Z"
}
```

**Error Responses:**
- `401 Unauthorized`: Missing or invalid Bearer token.
- `403 Forbidden`: `USER_IDENTITY_MISMATCH` if payload `userId` conflicts with token identity.
- `422 Unprocessable Entity`: Neither `venueId` nor (`destination` + `category`) provided.

---

### 2.8 Trip Session Analytics & Ledger Reconciliation (PRD Section 6.3, FR-3.3 & KPI-06)

#### 2.8.1 `GET /api/v1/trips/{trip_id}/analytics`
Returns complete planning session metrics, AI Concierge usage volume, conflict lifecycle completeness, comprehensive budget accounting, and a verifiable 100% exact `Decimal` ledger reconciliation audit receipt.

**Headers:**
- `Authorization: Bearer <access_token>`

**RBAC Authorization:**
- Trip Participant (`viewer`, `planner`, `leader`, `admin`). Non-members are rejected with `403 FORBIDDEN` / `NOT_TRIP_PARTICIPANT`.

**Response `200 OK` (`TripAnalyticsResponse`):**
```json
{
  "tripId": "tr_44210",
  "tripName": "Lisbon Autumn War Room",
  "destination": "Lisbon, Portugal",
  "status": "live",
  "isLocked": false,
  "currency": "EUR",
  "sessionMetrics": {
    "planningStartedAt": "2026-09-18T10:15:00Z",
    "finalizedAt": null,
    "planningDurationSeconds": 14400,
    "planningDurationFormatted": "4h 0m",
    "isSessionActive": true,
    "historicalPeakConcurrentPlanners": 4,
    "concurrencyEstimateMethod": "5_minute_sliding_inactivity_window",
    "liveActivePlanners": 2,
    "totalParticipants": 4,
    "totalItineraryItems": 6,
    "totalChatMessages": 24
  },
  "aiUsage": {
    "totalUserQuestions": 8,
    "uniqueQuestionAskers": 3,
    "avgResponseLatencyMs": 31.85,
    "deduplicationMethod": "request_id_or_5s_window_approximation",
    "categoriesQueried": {
      "dinner": 5,
      "tour": 3
    }
  },
  "conflictMetrics": {
    "totalConflictsFlagged": 3,
    "totalConflictsResolved": 2,
    "activeConflictsCount": 1,
    "unknownLifecycleCount": 0,
    "lifecycleCompleteness": "COMPLETE",
    "resolutionRatePct": 66.67,
    "avgResolutionTimeSeconds": 45.2,
    "byType": {
      "scheduleOverlap": {
        "flagged": 2,
        "resolved": 2,
        "active": 0
      },
      "budgetBreach": {
        "flagged": 1,
        "resolved": 0,
        "active": 1
      }
    }
  },
  "budgetAccounting": {
    "totalTripBudget": 1200.00,
    "plannedExpenditure": 340.00,
    "recordedExpenditure": 280.00,
    "allocatedExpenditure": 280.00,
    "plannedVsRecordedVariance": 60.00,
    "remainingGroupBudget": 920.00,
    "groupOverBudgetAmount": 0.00,
    "isGroupBudgetBreached": false,
    "allocationMethod": "even_with_remainder_allocated",
    "participantCount": 4,
    "participants": [
      {
        "userId": "u_501",
        "displayName": "Sofia Leader",
        "roomRole": "leader",
        "weightShare": 1.0,
        "allocatedAmount": 70.00,
        "personalBudgetCeiling": 300.00,
        "remainingPersonalHeadroom": 230.00,
        "overBudgetAmount": 0.00,
        "isPersonalBudgetBreached": false
      }
    ]
  },
  "ledgerAudit": {
    "recordedExpenditure": 280.00,
    "allocatedExpenditure": 280.00,
    "participantAllocationsTotal": 280.00,
    "recordedAllocatedVariance": 0.00,
    "allocatedParticipantVariance": 0.00,
    "isReconciled": true,
    "reconciliationAccuracyPct": 100.0,
    "reconciliationStatus": "RECONCILED",
    "unrecordedItemIds": [],
    "unpricedItemIds": [],
    "unallocatedRecordIds": [],
    "inconsistentRecordIds": [],
    "orphanedSplitIds": [],
    "auditTimestamp": "2026-09-18T14:30:00Z"
  }
}
```

**Reconciliation & Accounting Guarantees:**
- **Tri-Partite Accounting**: Strictly separates Planned Expenditure (pinned itinerary items), Recorded Expenditure (`BudgetRecord` entries), and Allocated Expenditure (`BudgetSplit` shares).
- **Exact Decimal Splits**: Budget math uses Python `Decimal` with cent-remainder allocation (`allocation_method: even_with_remainder_allocated`). Sum of participant splits matches recorded cost to `0.00` variance.
- **Audit Receipt Integrity**: `reconciliationStatus` evaluates to:
  - `RECONCILED`: Recorded == Allocated == Participant totals ($0.00$ variance, 100.0% accuracy).
  - `VARIANCE_DETECTED`: Discrepancy detected between recorded records and split shares.
  - `INCOMPLETE_RECORDS`: Pinned items lack budget ledger records (`unrecordedItemIds`).

**Error Responses:**
- `401 Unauthorized`: Missing or invalid Bearer token.
- `403 Forbidden`: `NOT_TRIP_PARTICIPANT` if user is not a participant of `{trip_id}`.
- `404 Not Found`: `TRIP_NOT_FOUND` if `{trip_id}` does not exist.

---

### 2.9 Single-Use WebSocket Authentication Tickets (PRD Section 10.1 & Quick Rejoin)

#### 2.9.1 `POST /api/v1/trips/{trip_id}/ws-ticket`
Issues a cryptographically secure, short-lived (`60s`), single-use ticket (`wst_...`) for authenticating real-time WebSocket connections.

**Headers:**
- `Authorization: Bearer <access_token>`

**RBAC Authorization:**
- Trip Participant (`viewer`, `planner`, `leader`, `admin`). Non-members are rejected with `403 FORBIDDEN` / `NOT_TRIP_PARTICIPANT`.

**Request Parameters:**
- `trip_id` (string, path parameter, required): UUID of the target Trip Room.

**Response `201 Created` (`WsTicketResponse`):**
```json
{
  "ticket": "wst_8a91bc02f41290e1b9c3d4e5f6a7b8c9",
  "tripId": "tr_44210",
  "expiresIn": 60,
  "wsUrl": "/api/v1/ws/trips/tr_44210?ticket=wst_8a91bc02f41290e1b9c3d4e5f6a7b8c9"
}
```

**Security & Lifecycle Architecture:**
1. **Ticket Consumption**: The ticket is stored in memory/cache with a 60-second TTL. On WebSocket handshake (`/api/v1/ws/trips/{trip_id}?ticket=wst_...`), the server validates and immediately deletes the ticket. Reused tickets are rejected with WebSocket close code `4001`.
2. **Credential Sanitization**: The frontend extracts `ticket` for the handshake and immediately scrubs it from the browser URL, preventing credential leakage in browser history, bookmarks, or referrer headers.
3. **Invitation Code Isolation**: Trip room invitation codes (`AB-XXXX`) are strictly used for joining a room via REST (`POST /api/v1/invitations/join`) and are **never** valid as WebSocket connection credentials.

**Error Responses:**
- `401 Unauthorized`: Missing or invalid Bearer JWT.
- `403 Forbidden`: `NOT_TRIP_PARTICIPANT` if requester is not a member of `{trip_id}`.
- `404 Not Found`: `TRIP_NOT_FOUND` if `{trip_id}` does not exist.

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
| `GET /api/v1/trips/{trip_id}/analytics` | Trip Member (`viewer`+) | `200 OK`, `401`, `403`, `404` | Returns complete planning session analytics (`sessionMetrics`, `aiUsage`, `conflictMetrics`, `budgetAccounting`) and verifiable 100% exact `Decimal` ledger reconciliation audit receipt (`ledgerAudit`). |
| `POST /api/v1/trips/{trip_id}/ai/ask` | Trip Member (`viewer`+) | `200 OK`, `401`, `403`, `404`, `422` | Runs the deterministic RAG + hard-constraint + 40/30/30 ranking + grounded synthesis pipeline, persists `ChatMessage(msg_type="ai_answer")`, and broadcasts `trip.ai.suggestion` to connected Trip Room clients after commit. |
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
| `trip.ai.ask` | Client → Server | `viewer`+ | Validates `payload` against `AIConciergeAskRequest`, derives `(user, tripId)` exclusively from the authenticated socket (rejecting spoofed `userId`/`tripId`), deduplicates by `eventId`/`clientRequestId`, and executes `ask_trip_concierge()` in a tracked non-blocking `asyncio.Task`. |
| `trip.ai.suggestion` | Server → Client | `viewer`+ | Broadcast to all authorized members of `{trip_id}` strictly **after** `ChatMessage(msg_type="ai_answer")` is committed. Carries `askedByUserId`, `askedByDisplayName`, `question`, `answer`, `suggestedVenueId`, `recommendedVenueIds`, `recommendations`, `sourceEvents`, `sources`, `constraintsApplied`, `parsedPreferences`, `rejectedCount`, `rejectionHighlights`, `needsClarification`, `providerUsed`, `fallbackUsed`, `fallbackReason`, `messageId`, `generatedAt`, and `latencyMs`. |
| `trip.error` | Server → Client | Any | Sent directly to the requesting socket without disconnecting it on invalid JSON (`INVALID_JSON`), unknown events (`UNKNOWN_EVENT_TYPE`), payload validation errors (`VALIDATION_ERROR`), identity spoofing (`USER_IDENTITY_MISMATCH`, `TRIP_IDENTITY_MISMATCH`), cross-trip/missing anchor (`ANCHOR_ITEM_NOT_FOUND`), duplicate votes (`DUPLICATE_VOTE`), unauthorized actions (`INSUFFICIENT_ROOM_PERMISSIONS`), or internal errors (`AI_CONCIERGE_ERROR`, `INTERNAL_SERVER_ERROR` — sanitized with zero stack traces or secrets). |

### AI Concierge WebSocket Semantics (`trip.ai.ask` → `trip.ai.suggestion`)

1. **Shared Service & Consistency**: Both `POST /api/v1/trips/{trip_id}/ai/ask` and WebSocket `trip.ai.ask` invoke the exact same `ask_trip_concierge()` service and emit the exact same `trip.ai.suggestion` broadcast payload (`build_ai_suggestion_ws_payload()`).
2. **Persistence-Before-Broadcast**: `ask_trip_concierge()` commits the `ChatMessage(msg_type="ai_answer")` row to the database and populates `messageId` **before** `ws_manager.broadcast_to_room()` is called. If persistence or validation fails, no `trip.ai.suggestion` event is broadcast; only a personal `trip.error` frame is sent to the requester.
3. **Deduplication & Non-Blocking Processing**: Duplicate `trip.ai.ask` frames carrying the same `eventId` (or `payload.clientRequestId`) for the same `(trip_id, user_id)` are suppressed via `ws_manager.check_and_record_request()` so only one DB row and one broadcast are emitted. If processing fails before commit, `ws_manager.unrecord_request()` releases the key for safe retries. Execution runs inside a tracked per-connection `asyncio.Task` so unrelated room events (`trip.sync.ping`, chat, board updates, voting) are never blocked during external LLM synthesis; pending tasks are cleanly cancelled on socket disconnect.

**Incoming `trip.ai.ask` Example:**
```json
{
  "event": "trip.ai.ask",
  "eventId": "evt_ai_req_001",
  "payload": {
    "question": "Suggest a dinner spot near our 5 PM tour under €25/person",
    "anchorItemId": "9f84b2c1-3d1e-4a7b-9c2a-8b1f2e3a4c5d"
  }
}
```

**Outgoing `trip.ai.suggestion` Envelope Example:**
```json
{
  "event": "trip.ai.suggestion",
  "eventId": "evt_7f4c9a12b3d84e51",
  "sequence": 15,
  "tripId": "tr_44210",
  "timestamp": "2026-11-18T17:22:10.123456+00:00",
  "ts": 1795022530123,
  "payload": {
    "askedByUserId": "u_501",
    "askedByDisplayName": "Sofia Leader",
    "question": "Suggest a dinner spot near our 5 PM tour under €25/person",
    "answer": "Top grounded recommendation in Lisbon, Portugal: ...",
    "suggestedVenueId": "v_3392",
    "recommendedVenueIds": ["v_3392", "v_3391"],
    "sourceEvents": ["venue_3392", "venue_3391"],
    "recommendations": [ /* AIConciergeRecommendationSchema[] */ ],
    "sources": [ /* AIConciergeSourceSchema[] */ ],
    "constraintsApplied": { /* AIConciergeConstraintSummarySchema */ },
    "providerUsed": "deterministic",
    "fallbackUsed": false,
    "messageId": "1a2b3c4d-5e6f-4789-abcd-0123456789ef",
    "generatedAt": "2026-11-18T17:22:10Z",
    "latencyMs": 3.241
  }
}
```
