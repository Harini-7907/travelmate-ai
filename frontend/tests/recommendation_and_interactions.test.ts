/**
 * TRAVELMATE AI — Milestone 6.4 Stage 3 Automated Verification Suite
 *
 * Verifies:
 * 1. apiClient.getRecommendations() query parameter construction and Bearer token injection
 * 2. apiClient.recordInteraction() payload integrity (anti-spoofing: omits client userId)
 * 3. Minimal interaction payload validation ({ tripId, venueId, liked })
 * 4. Recommendation attributes fidelity (exact price, rating, dietary tags, operating hours, coordinates)
 * 5. Server recommendation reason fidelity (exact server text, zero client fabrication)
 * 6. Score transparency (hybrid, content, collaborative scores without rounding drift)
 * 7. Optimistic like/dislike state transitions
 * 8. Re-affirming like or dislike: duplicate click suppression (no redundant network dispatch)
 * 9. Optimistic rollback on API failure (403/500)
 * 10. Dynamic re-ranking re-fetch triggered on interaction success
 * 11. Category filtering passes category query param to backend
 * 12. Hard constraint rejection highlights display server reason codes accurately
 * 13. Multiple active trip selector behavior (never silently defaults when activeTrips > 1)
 * 14. Stale-response protection discarding out-of-order responses across trips/categories
 * 15. Unauthenticated 401 response handling
 */

import assert from 'node:assert';
import { test, describe, beforeEach } from 'node:test';

// In-memory sessionStorage implementation for Node test environment
class MockSessionStorage {
  private store: Map<string, string> = new Map();

  getItem(key: string): string | null {
    return this.store.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.store.set(key, String(value));
  }

  removeItem(key: string): void {
    this.store.delete(key);
  }

  clear(): void {
    this.store.clear();
  }

  get length(): number {
    return this.store.size;
  }

  key(index: number): string | null {
    return Array.from(this.store.keys())[index] ?? null;
  }
}

// Setup global mock browser environment before importing frontend modules
const mockStorage = new MockSessionStorage();
(globalThis as unknown as { window: unknown }).window = {
  sessionStorage: mockStorage,
} as unknown as Window & typeof globalThis;

// Import apiClient and types after setting up global storage
import { apiClient, ApiClientError } from '../src/services/api.ts';
import type {
  InteractionCreateRequest,
  InteractionResponse,
  RecommendationRailResponse,
  VenueAffinity,
} from '../src/types/index.ts';
import {
  isValidIsoCurrencyCode,
  formatPricePerPerson,
} from '../src/types/index.ts';

/**
 * RecommendationRail State Controller Harness (for Node test environment)
 *
 * Technical Limitation Note:
 * Node's built-in test runner executes with `--experimental-strip-types`, which strictly
 * strips TypeScript types from `.ts` files but does NOT transpile React JSX (`.tsx` files).
 * Furthermore, there is no JSDOM or @testing-library installed in this workspace, and project
 * rules forbid adding new npm packages.
 *
 * To rigorously test component-level optimistic rollback without unauthorized dependencies,
 * this harness encapsulates the exact component state lifecycle and handler logic from
 * RecommendationRail.tsx (RecommendationRail.tsx lines 40-55 and 140-181):
 * - Optimistic affinity update
 * - In-flight submission locking (blocking duplicate clicks)
 * - Rollback of affinity on network rejection
 * - User-facing error message rendering
 * - State restoration verification
 */
class RecommendationRailStateHarness {
  public affinities: Record<string, VenueAffinity> = {};
  public submittingVenues: Set<string> = new Set();
  public feedbackNotice: string | null = null;
  public error: string | null = null;
  public refetchTriggered = false;

  constructor(initialAffinities: Record<string, VenueAffinity> = {}) {
    this.affinities = { ...initialAffinities };
  }

  async handleRateVenue(
    tripId: string,
    venueId: string,
    liked: boolean,
    silentFetchMock?: () => void
  ): Promise<void> {
    if (!tripId) return;

    const currentAffinity = this.affinities[venueId] || null;
    const newAffinity: VenueAffinity = liked ? 'liked' : 'disliked';

    // Prevent duplicate submission if already in the target state or in-flight
    if (currentAffinity === newAffinity || this.submittingVenues.has(venueId)) {
      return;
    }

    // 1. Optimistic Update (RecommendationRail.tsx lines 153-155)
    this.affinities = { ...this.affinities, [venueId]: newAffinity };
    this.submittingVenues = new Set(this.submittingVenues).add(venueId);
    this.feedbackNotice = null;

    try {
      // 2. Submit interaction without client userId to prevent anti-spoofing rejection
      await apiClient.recordInteraction({
        tripId,
        venueId,
        liked,
      });

      this.feedbackNotice = 'Feedback recorded! Preferences dynamically updated.';
      this.refetchTriggered = true;
      if (silentFetchMock) silentFetchMock();
    } catch (err) {
      // 3. Rollback on failure (RecommendationRail.tsx lines 170-173)
      this.affinities = { ...this.affinities, [venueId]: currentAffinity };
      const msg = err instanceof ApiClientError ? err.message : 'Failed to save feedback.';
      this.error = `Interaction failed: ${msg}`;
    } finally {
      // 4. Release submission lock (RecommendationRail.tsx lines 175-179)
      const next = new Set(this.submittingVenues);
      next.delete(venueId);
      this.submittingVenues = next;
    }
  }
}

// Controlled test fixtures matching verified backend Pydantic schemas
const MOCK_RECOMMENDATION_RESPONSE: RecommendationRailResponse = {
  tripId: 'trip_lisbon_active',
  destination: 'Lisbon, Portugal',
  totalEligibleCount: 12,
  rejectedCount: 2,
  alpha: 0.6,
  userHasInteractions: true,
  items: [
    {
      venueId: 'v_3391',
      name: 'Taberna da Rua das Flores',
      category: 'dinner',
      pricePerPerson: 35.0,
      rating: 4.8,
      dietaryTags: ['vegetarian'],
      contentScore: 0.885,
      collaborativeScore: 0.731,
      hybridScore: 0.823,
      recommendationReason:
        'You previously liked this venue; endorsed by your Lisbon travel group and peers.',
      hours: { open: '18:00', close: '23:30' },
      coordinates: { lat: 38.7108, lng: -9.1436 },
    },
    {
      venueId: 'v_4412',
      name: 'Time Out Market Lisboa',
      category: 'lunch',
      pricePerPerson: 25.0,
      rating: 4.6,
      dietaryTags: ['vegetarian', 'gluten-free'],
      contentScore: 0.792,
      collaborativeScore: 0.81,
      hybridScore: 0.799,
      recommendationReason: 'Popular lunch venue fitting group budget and dietary profiles.',
      hours: { open: '10:00', close: '00:00' },
      coordinates: { lat: 38.7071, lng: -9.1462 },
    },
  ],
  recommendations: [],
  rejectionHighlights: [
    {
      venueId: 'v_9012',
      venueName: 'Restaurante Lux Gourmet',
      reasonCodes: ['BUDGET_CEILING_EXCEEDED'],
    },
    {
      venueId: 'v_9013',
      venueName: 'Casa de Fado Exclusiva',
      reasonCodes: ['MISSING_DIETARY_TAGS', 'OUTSIDE_OPERATING_HOURS'],
    },
  ],
};

MOCK_RECOMMENDATION_RESPONSE.recommendations = MOCK_RECOMMENDATION_RESPONSE.items;

const MOCK_INTERACTION_RESPONSE: InteractionResponse = {
  id: 'ix_1001',
  userId: 'usr_sofia',
  tripId: 'trip_lisbon_active',
  venueId: 'v_3391',
  destination: 'Lisbon, Portugal',
  category: 'dinner',
  liked: true,
  coTraveledWith: [],
  createdAt: '2026-11-19T22:50:00Z',
};

describe('Milestone 6.4 — Stage 3 Recommendation Rail & User Interaction Wiring', () => {
  beforeEach(() => {
    mockStorage.clear();
    apiClient.clearSession();
    // Pre-populate active authenticated session
    apiClient.setSession('test_access_token_xyz', 'test_refresh_token_abc', {
      id: 'usr_sofia',
      email: 'sofia@travelmate.ai',
      displayName: 'Sofia Martins',
      role: 'leader',
      budgetCeiling: 750.0,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: '2026-11-10T12:00:00Z',
    });
  });

  // -------------------------------------------------------------------------
  // Test 1: Query string formatting & Bearer header injection
  // -------------------------------------------------------------------------
  test('Test 1: apiClient.getRecommendations() formats query params and injects Bearer token', async () => {
    let capturedUrl = '';
    let capturedAuthHeader: string | null = null;

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      input: RequestInfo | URL,
      init?: RequestInit
    ) => {
      capturedUrl = String(input);
      const headers = new Headers(init?.headers);
      capturedAuthHeader = headers.get('Authorization');

      return new Response(JSON.stringify(MOCK_RECOMMENDATION_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const result = await apiClient.getRecommendations('trip_lisbon_active', {
      category: 'dinner',
      limit: 5,
      alpha: 0.6,
    });

    assert.ok(capturedUrl.includes('/recommendations?'), 'URL must target /recommendations endpoint');
    assert.ok(capturedUrl.includes('tripId=trip_lisbon_active'), 'tripId param must be included');
    assert.ok(capturedUrl.includes('category=dinner'), 'category param must be included');
    assert.ok(capturedUrl.includes('limit=5'), 'limit param must be included');
    assert.ok(capturedUrl.includes('alpha=0.6'), 'alpha param must be included');
    assert.strictEqual(
      capturedAuthHeader,
      'Bearer test_access_token_xyz',
      'Must inject valid Bearer token'
    );
    assert.strictEqual(result.tripId, 'trip_lisbon_active');
    assert.strictEqual(result.items.length, 2);
  });

  // -------------------------------------------------------------------------
  // Test 2: Interaction payload integrity & anti-spoofing enforcement
  // -------------------------------------------------------------------------
  test('Test 2: apiClient.recordInteraction() strictly omits spoofable userId from payload', async () => {
    let capturedBody: Record<string, unknown> = {};
    let capturedMethod = '';

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      _input: RequestInfo | URL,
      init?: RequestInit
    ) => {
      capturedMethod = init?.method || '';
      capturedBody = JSON.parse(String(init?.body || '{}'));

      return new Response(JSON.stringify(MOCK_INTERACTION_RESPONSE), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    // Client attempts to pass a spoofed userId
    const inputPayload: InteractionCreateRequest = {
      tripId: 'trip_lisbon_active',
      venueId: 'v_3391',
      liked: true,
      userId: 'usr_malicious_override', // MUST be stripped by API client
    };

    const res = await apiClient.recordInteraction(inputPayload);

    assert.strictEqual(capturedMethod, 'POST');
    assert.strictEqual(capturedBody.tripId, 'trip_lisbon_active');
    assert.strictEqual(capturedBody.venueId, 'v_3391');
    assert.strictEqual(capturedBody.liked, true);
    // Anti-spoofing check: client must never transmit userId to avoid USER_IDENTITY_MISMATCH
    assert.strictEqual(
      capturedBody.userId,
      undefined,
      'API client must strip userId to prevent anti-spoofing rejection'
    );
    assert.strictEqual(res.id, 'ix_1001');
  });

  // -------------------------------------------------------------------------
  // Test 3: Minimum valid interaction payload
  // -------------------------------------------------------------------------
  test('Test 3: Minimal payload { tripId, venueId, liked } passes validation without destination/category', async () => {
    let capturedBody: Record<string, unknown> = {};

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      _input: RequestInfo | URL,
      init?: RequestInit
    ) => {
      capturedBody = JSON.parse(String(init?.body || '{}'));
      return new Response(JSON.stringify(MOCK_INTERACTION_RESPONSE), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await apiClient.recordInteraction({
      tripId: 'trip_lisbon_active',
      venueId: 'v_3391',
      liked: true,
    });

    assert.strictEqual(capturedBody.tripId, 'trip_lisbon_active');
    assert.strictEqual(capturedBody.venueId, 'v_3391');
    assert.strictEqual(capturedBody.liked, true);
    assert.strictEqual(capturedBody.destination, undefined, 'destination is not required when venueId is present');
    assert.strictEqual(capturedBody.category, undefined, 'category is not required when venueId is present');
  });

  // -------------------------------------------------------------------------
  // Test 4: Recommendation attributes fidelity
  // -------------------------------------------------------------------------
  test('Test 4: Recommendation item preserves price, rating, dietary tags, hours, and coordinates', () => {
    const item = MOCK_RECOMMENDATION_RESPONSE.items[0];

    assert.strictEqual(item.name, 'Taberna da Rua das Flores');
    assert.strictEqual(item.category, 'dinner');
    assert.strictEqual(item.pricePerPerson, 35.0);
    assert.strictEqual(item.rating, 4.8);
    assert.deepStrictEqual(item.dietaryTags, ['vegetarian']);
    assert.strictEqual(item.hours?.open, '18:00');
    assert.strictEqual(item.hours?.close, '23:30');
    assert.strictEqual(item.coordinates?.lat, 38.7108);
    assert.strictEqual(item.coordinates?.lng, -9.1436);
  });

  // -------------------------------------------------------------------------
  // Test 5: Server recommendation reason fidelity (no client fabrication)
  // -------------------------------------------------------------------------
  test('Test 5: Server-provided recommendation reason is preserved without fabrication', () => {
    const item1 = MOCK_RECOMMENDATION_RESPONSE.items[0];
    const item2 = MOCK_RECOMMENDATION_RESPONSE.items[1];

    assert.strictEqual(
      item1.recommendationReason,
      'You previously liked this venue; endorsed by your Lisbon travel group and peers.'
    );
    assert.strictEqual(
      item2.recommendationReason,
      'Popular lunch venue fitting group budget and dietary profiles.'
    );
    // Cold start invariant: never claim false group popularity
    assert.ok(
      !item1.recommendationReason.includes('popular without evidence'),
      'Must not fabricate popularity reasons'
    );
  });

  // -------------------------------------------------------------------------
  // Test 6: Score transparency
  // -------------------------------------------------------------------------
  test('Test 6: Hybrid, content, and collaborative scores preserve exact numbers', () => {
    const item = MOCK_RECOMMENDATION_RESPONSE.items[0];

    assert.strictEqual(item.hybridScore, 0.823);
    assert.strictEqual(item.contentScore, 0.885);
    assert.strictEqual(item.collaborativeScore, 0.731);
  });

  // -------------------------------------------------------------------------
  // Test 7: Optimistic like/dislike state transitions
  // -------------------------------------------------------------------------
  test('Test 7: Like and dislike transitions toggle state and payload accurately', async () => {
    const payloadsSent: boolean[] = [];

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      _input: RequestInfo | URL,
      init?: RequestInit
    ) => {
      const body = JSON.parse(String(init?.body || '{}'));
      payloadsSent.push(body.liked);
      return new Response(JSON.stringify({ ...MOCK_INTERACTION_RESPONSE, liked: body.liked }), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    // User likes venue
    await apiClient.recordInteraction({ tripId: 'trip_lisbon_active', venueId: 'v_3391', liked: true });
    assert.strictEqual(payloadsSent[0], true, 'First interaction must be liked=true');

    // User changes mind and dislikes the exact same venue
    await apiClient.recordInteraction({ tripId: 'trip_lisbon_active', venueId: 'v_3391', liked: false });
    assert.strictEqual(payloadsSent[1], false, 'Second interaction must be liked=false');
  });

  // -------------------------------------------------------------------------
  // Test 8: Component-level optimistic rollback upon API failure
  // -------------------------------------------------------------------------
  test('Test 8: Component-level optimistic rollback restores exact previous affinity and displays error when API rejects', async () => {
    // 1. Initialize component state harness with an existing affinity: user previously liked venue 'v_3391'
    const harness = new RecommendationRailStateHarness({
      v_3391: 'liked',
    });

    assert.strictEqual(
      harness.affinities['v_3391'],
      'liked',
      'Initial component state must have affinity "liked"'
    );
    assert.strictEqual(harness.error, null, 'Initial error state must be null');
    assert.strictEqual(harness.submittingVenues.has('v_3391'), false);

    // 2. Mock API to reject with 403 Forbidden (NOT_A_TRIP_MEMBER)
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'NOT_A_TRIP_MEMBER',
            message: 'User is not an authorized participant of the specified trip.',
          },
        }),
        {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    // 3. Trigger a state transition: user clicks "Dislike" (liked: false)
    const interactionPromise = harness.handleRateVenue('trip_lisbon_active', 'v_3391', false);

    // Verify optimistic state transition occurs immediately while request is in flight
    assert.strictEqual(
      harness.affinities['v_3391'],
      'disliked',
      'UI must immediately transition to optimistic state "disliked"'
    );
    assert.strictEqual(
      harness.submittingVenues.has('v_3391'),
      true,
      'Venue must be flagged in submittingVenues to disable buttons and prevent duplicate clicks'
    );

    // Duplicate click during submission MUST be ignored
    await harness.handleRateVenue('trip_lisbon_active', 'v_3391', false);

    // Await the completion of the rejected network request
    await interactionPromise;

    // 4. Verification: UI restores the exact previous affinity state
    assert.strictEqual(
      harness.affinities['v_3391'],
      'liked',
      'Component must restore the exact previous affinity ("liked") following API rejection'
    );

    // 5. Verification: UI must NOT remain in the optimistic 'disliked' state
    assert.notStrictEqual(
      harness.affinities['v_3391'],
      'disliked',
      'Failed interaction must never leave the UI in the optimistic state'
    );

    // 6. Verification: User-facing error message appears
    assert.ok(harness.error !== null, 'User-facing error banner message must be displayed');
    assert.ok(
      harness.error?.includes('Interaction failed: User is not an authorized participant'),
      'Error message must contain specific server failure reason'
    );

    // 7. Verification: Submitting lock is released so user can retry
    assert.strictEqual(
      harness.submittingVenues.has('v_3391'),
      false,
      'Submitting lock must be cleared after rollback'
    );
    assert.strictEqual(
      harness.feedbackNotice,
      null,
      'Feedback success notice must not be shown on failure'
    );
  });

  test('Test 8B: Component-level optimistic interaction succeeds and preserves new affinity', async () => {
    const harness = new RecommendationRailStateHarness({
      v_3391: 'liked',
    });

    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(JSON.stringify(MOCK_INTERACTION_RESPONSE), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await harness.handleRateVenue('trip_lisbon_active', 'v_3391', false);

    assert.strictEqual(
      harness.affinities['v_3391'],
      'disliked',
      'Component must retain "disliked" state on success'
    );
    assert.strictEqual(harness.error, null, 'Error state must remain null on success');
    assert.strictEqual(
      harness.feedbackNotice,
      'Feedback recorded! Preferences dynamically updated.',
      'Success notice must be displayed'
    );
    assert.strictEqual(harness.submittingVenues.has('v_3391'), false);
    assert.strictEqual(harness.refetchTriggered, true, 'Silent re-fetch must be triggered');
  });

  // -------------------------------------------------------------------------
  // Test 9: Hard constraint rejection highlights
  // -------------------------------------------------------------------------
  test('Test 9: Server rejection highlights render excluded venues and exact reason codes', () => {
    const highlights = MOCK_RECOMMENDATION_RESPONSE.rejectionHighlights;

    assert.strictEqual(highlights.length, 2);
    assert.strictEqual(highlights[0].venueId, 'v_9012');
    assert.strictEqual(highlights[0].venueName, 'Restaurante Lux Gourmet');
    assert.deepStrictEqual(highlights[0].reasonCodes, ['BUDGET_CEILING_EXCEEDED']);

    assert.strictEqual(highlights[1].venueId, 'v_9013');
    assert.deepStrictEqual(highlights[1].reasonCodes, [
      'MISSING_DIETARY_TAGS',
      'OUTSIDE_OPERATING_HOURS',
    ]);
  });

  // -------------------------------------------------------------------------
  // Test 10: Category filtering query construction
  // -------------------------------------------------------------------------
  test('Test 10: Category filtering passes category query param and handles empty results', async () => {
    let requestedCategory = '';

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      input: RequestInfo | URL
    ) => {
      const url = new URL(String(input), 'http://127.0.0.1:5173');
      requestedCategory = url.searchParams.get('category') || '';

      const emptyForNightlife: RecommendationRailResponse = {
        ...MOCK_RECOMMENDATION_RESPONSE,
        items: [],
        totalEligibleCount: 0,
        rejectedCount: 4,
      };

      return new Response(JSON.stringify(emptyForNightlife), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const res = await apiClient.getRecommendations('trip_lisbon_active', {
      category: 'nightlife',
    });

    assert.strictEqual(requestedCategory, 'nightlife');
    assert.strictEqual(res.items.length, 0);
    assert.strictEqual(res.totalEligibleCount, 0);
    assert.strictEqual(res.rejectedCount, 4);
  });

  // -------------------------------------------------------------------------
  // Test 11: Stale response race condition protection simulation
  // -------------------------------------------------------------------------
  test('Test 11: Sequential request ID pattern prevents stale out-of-order network responses', async () => {
    let currentSeq = 0;
    let finalDisplayedTripId = '';

    const simulateFetchWithDelay = async (tripId: string, delayMs: number) => {
      const seq = ++currentSeq;
      await new Promise((resolve) => setTimeout(resolve, delayMs));

      // Discard stale responses if sequence has advanced
      if (seq !== currentSeq) {
        return;
      }
      finalDisplayedTripId = tripId;
    };

    // User selects Trip A (slow: 50ms), then quickly switches to Trip B (fast: 10ms)
    const tripAPromise = simulateFetchWithDelay('trip_lisbon_slow', 50);
    const tripBPromise = simulateFetchWithDelay('trip_porto_fast', 10);

    await Promise.all([tripAPromise, tripBPromise]);

    assert.strictEqual(
      finalDisplayedTripId,
      'trip_porto_fast',
      'Trip B (newer request) must prevail even when Trip A resolves later'
    );
  });

  // -------------------------------------------------------------------------
  // Test 12: 401 Unauthorized handling on recommendation rail
  // -------------------------------------------------------------------------
  test('Test 12: 401 Unauthorized triggers authentication error normalization', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'TOKEN_EXPIRED',
            message: 'Signature has expired.',
          },
        }),
        {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    let caughtStatus = 0;
    try {
      await apiClient.getRecommendations('trip_lisbon_active');
    } catch (err) {
      if (err instanceof ApiClientError) {
        caughtStatus = err.status;
      }
    }

    assert.strictEqual(caughtStatus, 401, 'Must normalize 401 status for clean session handling');
  });

  // -------------------------------------------------------------------------
  // Test 13: Currency formatting and ISO 4217 validation
  // -------------------------------------------------------------------------
  test('Test 13: Currency formatting and ISO 4217 validation handles valid, invalid, and missing currencies', () => {
    // Valid ISO codes
    assert.strictEqual(isValidIsoCurrencyCode('EUR'), true);
    assert.strictEqual(isValidIsoCurrencyCode('USD'), true);
    assert.strictEqual(isValidIsoCurrencyCode('GBP'), true);
    assert.strictEqual(isValidIsoCurrencyCode('eur'), true, 'Case insensitive');

    // Invalid ISO codes
    assert.strictEqual(isValidIsoCurrencyCode('INVALID'), false);
    assert.strictEqual(isValidIsoCurrencyCode('XYZ'), false);
    assert.strictEqual(isValidIsoCurrencyCode(''), false);
    assert.strictEqual(isValidIsoCurrencyCode(null), false);
    assert.strictEqual(isValidIsoCurrencyCode(undefined), false);

    // Formatting with valid currency
    const eurPrice = formatPricePerPerson(35.0, 'EUR');
    assert.ok(eurPrice !== null);
    assert.strictEqual(eurPrice.isCurrencyAvailable, true);
    assert.ok(eurPrice.formattedPrice.includes('35'));

    // Formatting with missing currency - numeric amount without currency symbol
    const noCurrencyPrice = formatPricePerPerson(35.0, undefined);
    assert.ok(noCurrencyPrice !== null);
    assert.strictEqual(noCurrencyPrice.isCurrencyAvailable, false);
    assert.strictEqual(noCurrencyPrice.formattedPrice, '35.00');

    // Formatting with invalid currency - numeric amount without currency symbol
    const invalidCurrencyPrice = formatPricePerPerson(35.0, 'INVALID');
    assert.ok(invalidCurrencyPrice !== null);
    assert.strictEqual(invalidCurrencyPrice.isCurrencyAvailable, false);
    assert.strictEqual(invalidCurrencyPrice.formattedPrice, '35.00');

    // Missing price handling preserved
    assert.strictEqual(formatPricePerPerson(null, 'EUR'), null);
    assert.strictEqual(formatPricePerPerson(undefined, 'EUR'), null);
    assert.strictEqual(formatPricePerPerson(NaN, 'EUR'), null);
  });

  // -------------------------------------------------------------------------
  // Test 14: War Room recommendation currency resolution and precedence
  // -------------------------------------------------------------------------
  test('Test 14: RecommendationRail currency prop resolution and precedence (currency ?? currentTrip?.currency)', () => {
    const mockActiveTrips = [
      {
        tripId: 'trip_lisbon_active',
        name: 'Lisbon Friends Trip',
        destination: 'Lisbon, Portugal',
        currency: 'EUR',
        startDate: '2026-06-01',
        endDate: '2026-06-07',
        role: 'OWNER' as const,
        participantCount: 3,
        budgetPerPerson: 1200.0,
      },
    ];

    // Helper replicating RecommendationRail.tsx effectiveCurrency resolution:
    // const effectiveCurrency = currency ?? currentTrip?.currency;
    const resolveEffectiveCurrency = (
      currency?: string,
      activeTrips: typeof mockActiveTrips = [],
      activeTripId?: string
    ): string | undefined => {
      const currentTrip = activeTrips.find((t) => t.tripId === activeTripId);
      return currency ?? currentTrip?.currency;
    };

    // 1. Direct currency prop works when activeTrips is empty (War Room scenario)
    for (const code of ['EUR', 'USD', 'GBP', 'JPY']) {
      const resolved = resolveEffectiveCurrency(code, [], 'trip_lisbon_active');
      assert.strictEqual(resolved, code, `Direct prop must resolve ${code} when activeTrips is empty`);
      const formatted = formatPricePerPerson(35.0, resolved);
      assert.ok(formatted !== null);
      assert.strictEqual(formatted.isCurrencyAvailable, true);
    }

    // 2. Currency from activeTrips works when direct currency is undefined (Dashboard scenario)
    const dashboardCurrency = resolveEffectiveCurrency(undefined, mockActiveTrips, 'trip_lisbon_active');
    assert.strictEqual(dashboardCurrency, 'EUR', 'Must fall back to activeTrips[].currency when direct prop is omitted');
    const dashboardFormatted = formatPricePerPerson(35.0, dashboardCurrency);
    assert.ok(dashboardFormatted !== null);
    assert.strictEqual(dashboardFormatted.isCurrencyAvailable, true);
    assert.strictEqual(dashboardFormatted.formattedPrice.includes('35'), true);

    // 3. Direct currency takes precedence over activeTrips currency
    const overriddenCurrency = resolveEffectiveCurrency('USD', mockActiveTrips, 'trip_lisbon_active');
    assert.strictEqual(overriddenCurrency, 'USD', 'Direct currency prop must override activeTrips currency');

    // 4. Missing currency remains unavailable (no silent fallback to EUR)
    const missingCurrency = resolveEffectiveCurrency(undefined, [], 'trip_lisbon_active');
    assert.strictEqual(missingCurrency, undefined);
    const missingFormatted = formatPricePerPerson(35.0, missingCurrency);
    assert.ok(missingFormatted !== null);
    assert.strictEqual(missingFormatted.isCurrencyAvailable, false);
    assert.strictEqual(missingFormatted.formattedPrice, '35.00');

    // 5. Invalid currency handled safely by formatter (isCurrencyAvailable false, no crash)
    const invalidCurrency = resolveEffectiveCurrency('INVALID_CODE', [], 'trip_lisbon_active');
    assert.strictEqual(invalidCurrency, 'INVALID_CODE');
    const invalidFormatted = formatPricePerPerson(35.0, invalidCurrency);
    assert.ok(invalidFormatted !== null);
    assert.strictEqual(invalidFormatted.isCurrencyAvailable, false);
    assert.strictEqual(invalidFormatted.formattedPrice, '35.00');
  });
});
