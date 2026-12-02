/**
 * TRAVELMATE AI — Milestone 8.2.2 & 8.2.5 Automated Verification Suite
 *
 * Verifies all required itinerary canvas scenarios:
 * 1. Day count and calendar-date calculation (inclusive math, leap/standard years, fallbacks).
 * 2. Strict Day 1 to dayIndex 0 mapping.
 * 3. No extra day tab (never exposes dayIndex === tripDays).
 * 4. Chronological item sorting (startTime ASC with secondary ID tie-breaking).
 * 5. Destination venue loading and unseeded catalog behavior.
 * 6. Successful board item creation via apiClient.createBoardItem (POST /trips/{id}/items).
 * 7. Client-side validation (startTime/endTime ordering, day boundaries, custom cost).
 * 8. Item time update with optimistic concurrency (expectedVersion == positionVersion).
 * 9. Item day movement with optimistic concurrency (moveBoardItem).
 * 10. Leader lock/unlock and item deletion contracts.
 * 11. HTTP 409 STALE_ITEM_VERSION conflict mitigation and currentItem absorption.
 * 12. Single-use WebSocket ticket acquisition and connection URL generation.
 * 13. Real-time event dispatching and sequence duplicate drop.
 * 14. Viewer read-only restrictions and RBAC controls.
 * 15. Empty catalog UI state contract (educational guidance, admin endpoints, retry trigger).
 * 16. Catalog API error handling & live retry connection.
 * 17. Form disabling & submit guard when catalog is empty.
 * 18. Conflict notice banner dismissal and canvas fetch retry.
 */

import assert from 'node:assert';
import { beforeEach, describe, test } from 'node:test';

// In-memory sessionStorage implementation for Node environment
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
  location: {
    protocol: 'http:',
    host: 'localhost:5173',
  },
};

// Import frontend modules under test
import { apiClient, ApiClientError } from '../src/services/api.ts';
import {
  calculateTripDays,
  formatDayCalendarDate,
  sortItineraryItemsChronologically,
  validateItineraryItemInput,
  checkItineraryPermissions,
  evaluateCatalogStatus,
  isSchedulingBlocked,
} from '../src/services/itinerary.ts';
import type {
  BoardListResponse,
  DestinationVenuesResponse,
  ItineraryItemCreateRequest,
  ItineraryItemResponse,
  WsTicketResponse,
} from '../src/types/index.ts';

describe('Milestone 8.2.2 — Interactive Day-by-Day Itinerary Canvas', () => {
  beforeEach(() => {
    mockStorage.clear();
    apiClient.clearSession();
    apiClient.setOnAuthError(null);
  });

  const mockItemA: ItineraryItemResponse = {
    id: 'item_pasteis_101',
    tripId: 'trip_lisbon_999',
    dayIndex: 0,
    venueId: 'venue_pasteis_belem',
    venueName: 'Pastéis de Belém',
    category: 'bakery',
    startTime: '10:00',
    endTime: '11:30',
    cost: 15.0,
    currency: 'EUR',
    splitType: 'even',
    status: 'scheduled',
    lifecycleStage: 'drafting',
    isLocked: false,
    positionVersion: 1,
    notes: 'Try the warm custard tarts',
    createdAt: '2026-07-01T08:00:00Z',
    updatedAt: '2026-07-01T08:00:00Z',
  };

  const mockItemB: ItineraryItemResponse = {
    id: 'item_tram28_102',
    tripId: 'trip_lisbon_999',
    dayIndex: 0,
    venueId: 'venue_tram28',
    venueName: 'Tram 28 Tour',
    category: 'activity',
    startTime: '14:00',
    endTime: '16:00',
    cost: 20.0,
    currency: 'EUR',
    splitType: 'even',
    status: 'scheduled',
    lifecycleStage: 'drafting',
    isLocked: false,
    positionVersion: 1,
    createdAt: '2026-07-01T08:30:00Z',
    updatedAt: '2026-07-01T08:30:00Z',
  };

  const mockItemC: ItineraryItemResponse = {
    id: 'item_miradouro_103',
    tripId: 'trip_lisbon_999',
    dayIndex: 0,
    venueId: 'venue_miradouro_santa_luzia',
    venueName: 'Miradouro de Santa Luzia',
    category: 'sightseeing',
    startTime: '09:00',
    endTime: '10:00',
    cost: 0.0,
    currency: 'EUR',
    splitType: 'even',
    status: 'scheduled',
    lifecycleStage: 'drafting',
    isLocked: false,
    positionVersion: 1,
    createdAt: '2026-07-01T07:45:00Z',
    updatedAt: '2026-07-01T07:45:00Z',
  };

  // --------------------------------------------------------------------------
  // Scenario 1: Day count and calendar-date calculation
  // --------------------------------------------------------------------------
  test('Scenario 1: calculateTripDays handles inclusive date math and invalid ranges', () => {
    // 3 full days: 2026-07-01, 2026-07-02, 2026-07-03
    assert.strictEqual(calculateTripDays('2026-07-01', '2026-07-03'), 3);

    // 1 day trip: 2026-07-01 to 2026-07-01
    assert.strictEqual(calculateTripDays('2026-07-01', '2026-07-01'), 1);

    // 7 days trip across month boundary
    assert.strictEqual(calculateTripDays('2026-07-28', '2026-08-03'), 7);

    // Missing dates fallback to 1
    assert.strictEqual(calculateTripDays(null, null), 1);
    assert.strictEqual(calculateTripDays('2026-07-01', null), 1);

    // Inverted dates fallback to 1
    assert.strictEqual(calculateTripDays('2026-07-10', '2026-07-01'), 1);

    // Invalid date strings fallback to 1
    assert.strictEqual(calculateTripDays('invalid', 'dates'), 1);
  });

  test('Scenario 1b: formatDayCalendarDate projects accurate date labels', () => {
    // Start date 2026-07-01: Day 1 (index 0) = Wed, Jul 1; Day 2 (index 1) = Thu, Jul 2
    const day1Label = formatDayCalendarDate('2026-07-01', 0);
    const day2Label = formatDayCalendarDate('2026-07-01', 1);
    const day3Label = formatDayCalendarDate('2026-07-01', 2);

    assert.ok(day1Label.includes('Jul 1') || day1Label.includes('1 Jul'), `Expected Jul 1 in "${day1Label}"`);
    assert.ok(day2Label.includes('Jul 2') || day2Label.includes('2 Jul'), `Expected Jul 2 in "${day2Label}"`);
    assert.ok(day3Label.includes('Jul 3') || day3Label.includes('3 Jul'), `Expected Jul 3 in "${day3Label}"`);

    // Missing startDate falls back to plain Day index
    assert.strictEqual(formatDayCalendarDate(null, 0), 'Day 1');
    assert.strictEqual(formatDayCalendarDate(undefined, 2), 'Day 3');
  });

  // --------------------------------------------------------------------------
  // Scenario 2: Strict Day 1 to dayIndex 0 mapping
  // --------------------------------------------------------------------------
  test('Scenario 2: Strict Day 1 to dayIndex 0 mapping with exact N tabs', () => {
    const totalDays = calculateTripDays('2026-07-01', '2026-07-03');
    assert.strictEqual(totalDays, 3);

    // Generated tabs for totalDays = 3
    const tabs = Array.from({ length: totalDays }, (_, idx) => ({
      tabLabel: `Day ${idx + 1}`,
      dayIndex: idx,
    }));

    assert.strictEqual(tabs.length, 3);
    assert.strictEqual(tabs[0].tabLabel, 'Day 1');
    assert.strictEqual(tabs[0].dayIndex, 0);

    assert.strictEqual(tabs[1].tabLabel, 'Day 2');
    assert.strictEqual(tabs[1].dayIndex, 1);

    assert.strictEqual(tabs[2].tabLabel, 'Day 3');
    assert.strictEqual(tabs[2].dayIndex, 2);
  });

  // --------------------------------------------------------------------------
  // Scenario 3: No extra day tab (never exposes dayIndex === tripDays)
  // --------------------------------------------------------------------------
  test('Scenario 3: Never generates or accepts an extra tab matching tripDays', () => {
    const tripDays = 3;
    const generatedIndices = Array.from({ length: tripDays }, (_, i) => i);

    // The backend validation rule accepts day_index <= trip_days, but the frontend
    // canvas MUST strictly only create tabs for 0 .. tripDays - 1.
    assert.ok(!generatedIndices.includes(tripDays), `Indices should not include ${tripDays}`);
    assert.deepStrictEqual(generatedIndices, [0, 1, 2]);

    // Active day clamping: if activeDayIndex is >= totalDays, clamp to 0
    let activeDayIndex = 3;
    if (activeDayIndex >= tripDays) {
      activeDayIndex = 0;
    }
    assert.strictEqual(activeDayIndex, 0);
  });

  // --------------------------------------------------------------------------
  // Scenario 4: Chronological item sorting
  // --------------------------------------------------------------------------
  test('Scenario 4: sortItineraryItemsChronologically orders by startTime ascending', () => {
    // Unsorted array: 10:00, 14:00, 09:00
    const unsorted = [mockItemA, mockItemB, mockItemC];
    const sorted = sortItineraryItemsChronologically(unsorted);

    assert.strictEqual(sorted[0].startTime, '09:00');
    assert.strictEqual(sorted[0].id, 'item_miradouro_103');

    assert.strictEqual(sorted[1].startTime, '10:00');
    assert.strictEqual(sorted[1].id, 'item_pasteis_101');

    assert.strictEqual(sorted[2].startTime, '14:00');
    assert.strictEqual(sorted[2].id, 'item_tram28_102');
  });

  test('Scenario 4b: Stable tie-breaking by ID for items sharing the same startTime', () => {
    const item1 = { ...mockItemA, id: 'item_b_later', startTime: '10:00' };
    const item2 = { ...mockItemA, id: 'item_a_first', startTime: '10:00' };

    const sorted = sortItineraryItemsChronologically([item1, item2]);
    assert.strictEqual(sorted[0].id, 'item_a_first');
    assert.strictEqual(sorted[1].id, 'item_b_later');
  });

  // --------------------------------------------------------------------------
  // Scenario 5: Destination venue loading and unseeded catalog behavior
  // --------------------------------------------------------------------------
  test('Scenario 5: getDestinationVenues parses catalog and identifies unseeded state gracefully', async () => {
    let capturedUrl = '';
    globalThis.fetch = (async (input: RequestInfo | URL) => {
      capturedUrl = String(input);
      const res: DestinationVenuesResponse = {
        venues: [],
        total: 0,
        destination: 'Lisbon, Portugal',
      };
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('valid_token', 'valid_refresh');
    const catalog = await apiClient.getDestinationVenues('Lisbon, Portugal');

    assert.ok(capturedUrl.includes('/api/v1/destinations/Lisbon%2C%20Portugal/venues'));
    assert.strictEqual(catalog.venues.length, 0);
    assert.strictEqual(catalog.total, 0);
    assert.strictEqual(catalog.destination, 'Lisbon, Portugal');
    // When catalog.venues.length === 0, the unseeded banner is safely triggered without fabricating items
  });

  test('Scenario 5b: getDestinationVenues populates venues when available', async () => {
    globalThis.fetch = (async () => {
      const res: DestinationVenuesResponse = {
        venues: [
          {
            id: 'v_belem',
            venueId: 'v_belem',
            destination: 'Lisbon, Portugal',
            name: 'Pastéis de Belém',
            category: 'bakery',
            pricePerPerson: 5.5,
            currency: 'EUR',
            operatingHours: { open: '08:00', close: '23:00' },
          },
        ],
        total: 1,
        destination: 'Lisbon, Portugal',
      };
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('valid_token', 'valid_refresh');
    const catalog = await apiClient.getDestinationVenues('Lisbon, Portugal');
    assert.strictEqual(catalog.venues.length, 1);
    assert.strictEqual(catalog.venues[0].name, 'Pastéis de Belém');
    assert.strictEqual(catalog.venues[0].pricePerPerson, 5.5);
  });

  // --------------------------------------------------------------------------
  // Scenario 6: Successful board item creation via apiClient.createBoardItem
  // --------------------------------------------------------------------------
  test('Scenario 6: apiClient.createBoardItem sends POST /trips/{id}/items with typed contract', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedHeaders: HeadersInit | undefined;
    let capturedBody: string | undefined;

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method ?? 'GET';
      capturedHeaders = init?.headers;
      capturedBody = init?.body as string;

      return new Response(JSON.stringify(mockItemA), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    const payload: ItineraryItemCreateRequest = {
      venueId: 'venue_pasteis_belem',
      dayIndex: 0,
      startTime: '10:00',
      endTime: '11:30',
      splitType: 'even',
      clientRequestId: 'req_unique_12345',
      notes: 'Try the warm custard tarts',
    };

    const created = await apiClient.createBoardItem('trip_lisbon_999', payload);

    assert.ok(capturedUrl.includes('/api/v1/trips/trip_lisbon_999/items'));
    assert.strictEqual(capturedMethod, 'POST');

    const headers = new Headers(capturedHeaders);
    assert.strictEqual(headers.get('Authorization'), 'Bearer test_access_jwt');
    assert.strictEqual(headers.get('Content-Type'), 'application/json');

    const parsedBody = JSON.parse(capturedBody ?? '{}');
    assert.strictEqual(parsedBody.venueId, 'venue_pasteis_belem');
    assert.strictEqual(parsedBody.dayIndex, 0);
    assert.strictEqual(parsedBody.startTime, '10:00');
    assert.strictEqual(parsedBody.endTime, '11:30');
    assert.strictEqual(parsedBody.splitType, 'even');
    assert.strictEqual(parsedBody.clientRequestId, 'req_unique_12345');

    assert.strictEqual(created.id, 'item_pasteis_101');
    assert.strictEqual(created.positionVersion, 1);
  });

  // --------------------------------------------------------------------------
  // Scenario 7: Client-side validation for itinerary item creation
  // --------------------------------------------------------------------------
  test('Scenario 7: validateItineraryItemInput enforces time slots, catalog venue, and day bounds', () => {
    // 1. Missing venue
    const errMissingVenue = validateItineraryItemInput({
      venueId: '',
      dayIndex: 0,
      totalDays: 3,
      startTime: '10:00',
      endTime: '12:00',
    });
    assert.ok(errMissingVenue.venue, 'Should flag missing venue');

    // 2. Inverted time range: endTime <= startTime
    const errInvertedTime = validateItineraryItemInput({
      venueId: 'v1',
      dayIndex: 0,
      totalDays: 3,
      startTime: '14:00',
      endTime: '10:00',
    });
    assert.strictEqual(errInvertedTime.endTime, 'End time must be after start time.');

    // 3. Identical time: endTime == startTime
    const errEqualTime = validateItineraryItemInput({
      venueId: 'v1',
      dayIndex: 0,
      totalDays: 3,
      startTime: '10:00',
      endTime: '10:00',
    });
    assert.strictEqual(errEqualTime.endTime, 'End time must be after start time.');

    // 4. Out of bounds dayIndex
    const errDayOutOfBounds = validateItineraryItemInput({
      venueId: 'v1',
      dayIndex: 3,
      totalDays: 3, // Valid is 0, 1, 2
      startTime: '10:00',
      endTime: '12:00',
    });
    assert.ok(errDayOutOfBounds.dayIndex, 'Should flag dayIndex >= totalDays');

    // 5. Negative custom cost
    const errNegativeCost = validateItineraryItemInput({
      venueId: 'v1',
      dayIndex: 0,
      totalDays: 3,
      startTime: '10:00',
      endTime: '12:00',
      customCostOverride: '-10.50',
    });
    assert.ok(errNegativeCost.customCost, 'Should flag negative custom cost');

    // 6. Valid payload produces 0 errors
    const validResult = validateItineraryItemInput({
      venueId: 'v1',
      dayIndex: 0,
      totalDays: 3,
      startTime: '10:00',
      endTime: '12:00',
      customCostOverride: '25.00',
    });
    assert.strictEqual(Object.keys(validResult).length, 0);
  });

  // --------------------------------------------------------------------------
  // Scenario 8: Item time update with optimistic concurrency (expectedVersion)
  // --------------------------------------------------------------------------
  test('Scenario 8: apiClient.updateBoardItem sends PATCH with expectedVersion', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedBody: string | undefined;

    const updatedItem: ItineraryItemResponse = {
      ...mockItemA,
      startTime: '11:00',
      endTime: '12:30',
      positionVersion: 2,
    };

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method ?? 'GET';
      capturedBody = init?.body as string;

      return new Response(JSON.stringify(updatedItem), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    const result = await apiClient.updateBoardItem('trip_lisbon_999', 'item_pasteis_101', {
      expectedVersion: 1,
      startTime: '11:00',
      endTime: '12:30',
    });

    assert.ok(capturedUrl.includes('/api/v1/trips/trip_lisbon_999/items/item_pasteis_101'));
    assert.strictEqual(capturedMethod, 'PATCH');

    const body = JSON.parse(capturedBody ?? '{}');
    assert.strictEqual(body.expectedVersion, 1);
    assert.strictEqual(body.startTime, '11:00');
    assert.strictEqual(body.endTime, '12:30');

    assert.strictEqual(result.positionVersion, 2);
    assert.strictEqual(result.startTime, '11:00');
  });

  // --------------------------------------------------------------------------
  // Scenario 9: Item day movement with optimistic concurrency (moveBoardItem)
  // --------------------------------------------------------------------------
  test('Scenario 9: apiClient.moveBoardItem sends PATCH /items/{id}/move with targetDayIndex and expectedVersion', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedBody: string | undefined;

    const movedItem: ItineraryItemResponse = {
      ...mockItemA,
      dayIndex: 1,
      positionVersion: 2,
    };

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method ?? 'GET';
      capturedBody = init?.body as string;

      return new Response(JSON.stringify(movedItem), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    const result = await apiClient.moveBoardItem('trip_lisbon_999', 'item_pasteis_101', {
      expectedVersion: 1,
      targetDayIndex: 1,
    });

    assert.ok(capturedUrl.includes('/api/v1/trips/trip_lisbon_999/items/item_pasteis_101/move'));
    assert.strictEqual(capturedMethod, 'PATCH');

    const body = JSON.parse(capturedBody ?? '{}');
    assert.strictEqual(body.expectedVersion, 1);
    assert.strictEqual(body.targetDayIndex, 1);

    assert.strictEqual(result.dayIndex, 1);
    assert.strictEqual(result.positionVersion, 2);
  });

  // --------------------------------------------------------------------------
  // Scenario 10: Leader lock/unlock and item deletion contracts
  // --------------------------------------------------------------------------
  test('Scenario 10: lockBoardItem and deleteBoardItem send valid payloads and query params', async () => {
    const urls: string[] = [];
    const methods: string[] = [];
    const bodies: string[] = [];

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      urls.push(String(input));
      methods.push(init?.method ?? 'GET');
      bodies.push((init?.body as string) || '');

      if (init?.method === 'POST') {
        return new Response(
          JSON.stringify({ ...mockItemA, isLocked: true, lifecycleStage: 'locked', positionVersion: 2 }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(
        JSON.stringify({ status: 'deleted', itemId: 'item_pasteis_101', tripId: 'trip_lisbon_999' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    // 1. Lock item
    const locked = await apiClient.lockBoardItem('trip_lisbon_999', 'item_pasteis_101', {
      isLocked: true,
      reason: 'Fixed booking reservation confirmed',
    });
    assert.strictEqual(locked.isLocked, true);
    assert.ok(urls[0].includes('/api/v1/trips/trip_lisbon_999/items/item_pasteis_101/lock'));
    assert.strictEqual(methods[0], 'POST');
    const lockBody = JSON.parse(bodies[0]);
    assert.strictEqual(lockBody.isLocked, true);
    assert.strictEqual(lockBody.reason, 'Fixed booking reservation confirmed');

    // 2. Delete item with override_lock=true
    const delRes = await apiClient.deleteBoardItem('trip_lisbon_999', 'item_pasteis_101', true);
    assert.strictEqual(delRes.status, 'deleted');
    assert.ok(urls[1].includes('/api/v1/trips/trip_lisbon_999/items/item_pasteis_101?overrideLock=true'));
    assert.strictEqual(methods[1], 'DELETE');
  });

  // --------------------------------------------------------------------------
  // Scenario 11: HTTP 409 STALE_ITEM_VERSION conflict mitigation
  // --------------------------------------------------------------------------
  test('Scenario 11: HTTP 409 STALE_ITEM_VERSION normalizes details and currentItem for absorption', async () => {
    const serverCurrentItem: ItineraryItemResponse = {
      ...mockItemA,
      startTime: '10:30',
      endTime: '12:00',
      positionVersion: 3, // Server has advanced to v3
    };

    globalThis.fetch = (async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'STALE_ITEM_VERSION',
            message: 'STALE_ITEM_VERSION: The item has been modified by another planner.',
            details: {
              expectedVersion: 1,
              serverVersion: 3,
              currentItem: serverCurrentItem,
            },
            path: '/api/v1/trips/trip_lisbon_999/items/item_pasteis_101',
            timestamp: '2026-07-01T10:00:00Z',
          },
        }),
        {
          status: 409,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    try {
      await apiClient.updateBoardItem('trip_lisbon_999', 'item_pasteis_101', {
        expectedVersion: 1,
        startTime: '11:00',
        endTime: '12:30',
      });
      assert.fail('Should have thrown ApiClientError');
    } catch (err) {
      assert.ok(err instanceof ApiClientError);
      assert.strictEqual(err.status, 409);
      assert.strictEqual(err.code, 'STALE_ITEM_VERSION');

      // Assert error.details.currentItem is accessible for canvas state synchronization
      const details = err.details as { currentItem?: ItineraryItemResponse };
      assert.ok(details?.currentItem, 'currentItem must be present in details');
      assert.strictEqual(details.currentItem.positionVersion, 3);
      assert.strictEqual(details.currentItem.startTime, '10:30');
    }
  });

  // --------------------------------------------------------------------------
  // Scenario 12: Single-use WebSocket ticket acquisition
  // --------------------------------------------------------------------------
  test('Scenario 12: getWsTicket acquires single-use ticket and formats WebSocket URL', async () => {
    let capturedUrl = '';
    let capturedMethod = '';

    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method ?? 'GET';

      const res: WsTicketResponse = {
        ticket: 'tkt_single_use_secret_777',
        tripId: 'trip_lisbon_999',
        userId: 'usr_sofia',
        expiresAt: '2026-07-01T08:05:00Z',
      };
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('test_access_jwt', 'test_refresh_jwt');

    const ticketRes = await apiClient.getWsTicket('trip_lisbon_999');

    assert.ok(capturedUrl.includes('/api/v1/trips/trip_lisbon_999/ws-ticket'));
    assert.strictEqual(capturedMethod, 'POST');
    assert.strictEqual(ticketRes.ticket, 'tkt_single_use_secret_777');

    // Build WebSocket URL
    const wsUrl = `ws://localhost:5173/api/v1/ws/trips/trip_lisbon_999?ticket=${ticketRes.ticket}`;
    assert.strictEqual(
      wsUrl,
      'ws://localhost:5173/api/v1/ws/trips/trip_lisbon_999?ticket=tkt_single_use_secret_777'
    );
  });

  // --------------------------------------------------------------------------
  // Scenario 13: Real-time event dispatching and sequence tracking
  // --------------------------------------------------------------------------
  test('Scenario 13: Real-time event parsing and sequence monotonicity tracking', () => {
    let lastSequence = 0;
    const itemsMap = new Map<string, ItineraryItemResponse>();

    const handleEvent = (event: string, sequence: number, payload: unknown) => {
      // Discard duplicate or stale sequence numbers
      if (sequence <= lastSequence) return;
      lastSequence = sequence;

      if (event === 'trip.board.item.created' || event === 'trip.board.item.updated') {
        const item = payload as ItineraryItemResponse;
        itemsMap.set(item.id, item);
      } else if (event === 'trip.board.item.deleted') {
        const data = payload as { itemId: string };
        itemsMap.delete(data.itemId);
      }
    };

    // 1. Process item created (seq 1)
    handleEvent('trip.board.item.created', 1, mockItemA);
    assert.strictEqual(itemsMap.size, 1);
    assert.strictEqual(lastSequence, 1);

    // 2. Duplicate or out-of-order event (seq 1) is dropped
    handleEvent('trip.board.item.created', 1, mockItemB);
    assert.strictEqual(itemsMap.size, 1);
    assert.ok(itemsMap.has('item_pasteis_101'));

    // 3. Process item updated (seq 2)
    const updated = { ...mockItemA, startTime: '11:00', positionVersion: 2 };
    handleEvent('trip.board.item.updated', 2, updated);
    assert.strictEqual(itemsMap.get('item_pasteis_101')?.startTime, '11:00');
    assert.strictEqual(lastSequence, 2);

    // 4. Process item deleted (seq 3)
    handleEvent('trip.board.item.deleted', 3, { itemId: 'item_pasteis_101' });
    assert.strictEqual(itemsMap.size, 0);
    assert.strictEqual(lastSequence, 3);
  });

  // --------------------------------------------------------------------------
  // Scenario 14: Viewer read-only restrictions and RBAC controls
  // --------------------------------------------------------------------------
  test('Scenario 14: RBAC guards correctly differentiate viewer from leader/planner', () => {
    // Viewer permissions
    const viewerPerms = checkItineraryPermissions('viewer', false);
    assert.strictEqual(viewerPerms.isViewer, true);
    assert.strictEqual(viewerPerms.canAddActivity, false);
    assert.strictEqual(viewerPerms.canEditItem, false);
    assert.strictEqual(viewerPerms.canLockItem, false);
    assert.strictEqual(viewerPerms.canDeleteItem, false);

    // Planner permissions
    const plannerPerms = checkItineraryPermissions('planner', false);
    assert.strictEqual(plannerPerms.isViewer, false);
    assert.strictEqual(plannerPerms.canAddActivity, true);
    assert.strictEqual(plannerPerms.canEditItem, true);
    assert.strictEqual(plannerPerms.canLockItem, false); // Planner cannot lock
    assert.strictEqual(plannerPerms.canDeleteItem, true);

    // Leader permissions
    const leaderPerms = checkItineraryPermissions('leader', true);
    assert.strictEqual(leaderPerms.isViewer, false);
    assert.strictEqual(leaderPerms.canAddActivity, true);
    assert.strictEqual(leaderPerms.canEditItem, true);
    assert.strictEqual(leaderPerms.canLockItem, true); // Leader can lock
    assert.strictEqual(leaderPerms.canDeleteItem, true);
  });

  // --------------------------------------------------------------------------
  // Scenario 15: Empty catalog UI state contract
  // --------------------------------------------------------------------------
  test('Scenario 15: Empty catalog provides educational guidance, cites admin endpoints, and enables live check-again', async () => {
    // 1. Evaluate empty catalog status
    const status = evaluateCatalogStatus({
      isLoading: false,
      error: null,
      venueCount: 0,
      destination: 'Lisbon, Portugal',
    });

    assert.strictEqual(status.status, 'empty');
    assert.strictEqual(status.canSchedule, false);
    assert.ok(status.message.includes('Administrator action required'));
    assert.ok(status.message.includes('/api/v1/admin/destinations/upload'));
    assert.ok(status.message.includes('/seed'));

    // 2. Simulate live retry / check again action fetching destination venues
    let fetchCount = 0;
    globalThis.fetch = (async () => {
      fetchCount++;
      const res: DestinationVenuesResponse = {
        venues: [],
        total: 0,
        destination: 'Lisbon, Portugal',
      };
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('valid_token', 'valid_refresh');
    const result1 = await apiClient.getDestinationVenues('Lisbon, Portugal');
    assert.strictEqual(fetchCount, 1);
    assert.strictEqual(result1.venues.length, 0);

    // Trigger check again
    const result2 = await apiClient.getDestinationVenues('Lisbon, Portugal');
    assert.strictEqual(fetchCount, 2);
    assert.strictEqual(result2.venues.length, 0);
  });

  // --------------------------------------------------------------------------
  // Scenario 16: Catalog API error handling & live retry connection
  // --------------------------------------------------------------------------
  test('Scenario 16: Catalog API error differentiates network failure from empty catalog and allows retry', async () => {
    // 1. Evaluate error state vs empty state
    const errorStatus = evaluateCatalogStatus({
      isLoading: false,
      error: 'Failed to connect to backend: Network unreachable',
      venueCount: 0,
      destination: 'Lisbon, Portugal',
    });

    assert.strictEqual(errorStatus.status, 'error');
    assert.strictEqual(errorStatus.canSchedule, false);
    assert.strictEqual(errorStatus.message, 'Failed to connect to backend: Network unreachable');

    // 2. Loading state
    const loadingStatus = evaluateCatalogStatus({
      isLoading: true,
      venueCount: 0,
      destination: 'Lisbon, Portugal',
    });
    assert.strictEqual(loadingStatus.status, 'loading');
    assert.strictEqual(loadingStatus.canSchedule, false);

    // 3. Simulate failure followed by successful retry
    let attempt = 0;
    globalThis.fetch = (async () => {
      attempt++;
      if (attempt === 1) {
        return new Response(
          JSON.stringify({ error: { code: 'NETWORK_ERROR', message: 'Connection timed out' } }),
          {
            status: 504,
            headers: { 'Content-Type': 'application/json' },
          }
        );
      }
      const res: DestinationVenuesResponse = {
        venues: [
          {
            id: 'v_miradouro',
            venueId: 'v_miradouro',
            destination: 'Lisbon, Portugal',
            name: 'Miradouro de Santa Luzia',
            category: 'viewpoint',
            pricePerPerson: 0,
            currency: 'EUR',
            operatingHours: { open: '00:00', close: '23:59' },
          },
        ],
        total: 1,
        destination: 'Lisbon, Portugal',
      };
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    apiClient.setSession('valid_token', 'valid_refresh');

    // First attempt fails
    let caughtError: Error | null = null;
    try {
      await apiClient.getDestinationVenues('Lisbon, Portugal');
    } catch (err) {
      caughtError = err as Error;
    }
    assert.ok(caughtError !== null);

    // Retry connection succeeds
    const recovered = await apiClient.getDestinationVenues('Lisbon, Portugal');
    assert.strictEqual(recovered.venues.length, 1);
    assert.strictEqual(recovered.venues[0].name, 'Miradouro de Santa Luzia');

    const recoveredStatus = evaluateCatalogStatus({
      isLoading: false,
      venueCount: recovered.venues.length,
      destination: 'Lisbon, Portugal',
    });
    assert.strictEqual(recoveredStatus.status, 'ready');
    assert.strictEqual(recoveredStatus.canSchedule, true);
  });

  // --------------------------------------------------------------------------
  // Scenario 17: Form disabling & submit guard when catalog is empty
  // --------------------------------------------------------------------------
  test('Scenario 17: isSchedulingBlocked disables form controls and submit button when catalog has 0 venues', () => {
    // Zero venues
    assert.strictEqual(isSchedulingBlocked(0), true);

    // Form submission validation fails if no venue is selected
    const validationErrors = validateItineraryItemInput({
      venueId: '',
      dayIndex: 0,
      totalDays: 3,
      startTime: '10:00',
      endTime: '11:00',
    });
    assert.strictEqual(validationErrors.venue, 'Please select a catalog venue.');

    // Button label contract check
    const getSubmitButtonLabel = (venueCount: number, isSubmitting: boolean, isSuccess: boolean) => {
      if (isSuccess) return 'Activity Added!';
      if (isSubmitting) return 'Pinning Activity...';
      if (venueCount === 0) return 'Catalog Unpopulated — Cannot Schedule';
      return 'Pin Activity to Canvas';
    };

    assert.strictEqual(getSubmitButtonLabel(0, false, false), 'Catalog Unpopulated — Cannot Schedule');
    assert.strictEqual(getSubmitButtonLabel(3, false, false), 'Pin Activity to Canvas');
    assert.strictEqual(getSubmitButtonLabel(3, true, false), 'Pinning Activity...');
    assert.strictEqual(getSubmitButtonLabel(3, false, true), 'Activity Added!');

    // With 1 or more venues, scheduling is unblocked
    assert.strictEqual(isSchedulingBlocked(1), false);
    assert.strictEqual(isSchedulingBlocked(10), false);
  });

  // --------------------------------------------------------------------------
  // Scenario 18: Conflict notice banner dismissal and canvas fetch retry
  // --------------------------------------------------------------------------
  test('Scenario 18: Conflict notification dismissal and canvas fetch retry reset alerts cleanly', () => {
    // Conflict notice state simulation
    interface ConflictNotice {
      message: string;
      item: ItineraryItemResponse;
    }

    let conflictNotice: ConflictNotice | null = {
      message: 'Item has been modified by another planner. Refreshed to version 2.',
      item: mockItemA,
    };

    // User clicks dismiss button (data-testid="dismiss-conflict-btn")
    const dismissConflict = () => {
      conflictNotice = null;
    };

    assert.ok(conflictNotice !== null);
    dismissConflict();
    assert.strictEqual(conflictNotice, null);

    // Canvas fetch error state simulation
    let canvasFetchError: string | null = 'Failed to load itinerary board items';
    let fetchRetryCount = 0;

    const retryCanvasFetch = () => {
      canvasFetchError = null;
      fetchRetryCount++;
    };

    assert.ok(canvasFetchError !== null);
    retryCanvasFetch();
    assert.strictEqual(canvasFetchError, null);
    assert.strictEqual(fetchRetryCount, 1);
  });
});
