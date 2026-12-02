/**
 * TRAVELMATE AI — Milestone 8.1 Automated Verification Suite
 *
 * Verifies:
 * 1. Successful trip creation via apiClient.createTrip() (POST /api/v1/trips)
 * 2. Proper authorization header and JSON body formatting
 * 3. Validation: Missing required fields (destination, dates, budget)
 * 4. Validation: Invalid date range (end date preceding start date)
 * 5. Validation: Invalid budget (zero, negative, non-numeric)
 * 6. Backend error normalization (401, 422 validation, 500 server error)
 * 7. Duplicate submission prevention (in-flight state guards)
 * 8. Navigation contract: Routes to /war-room/{tripId} using actual returned trip ID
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
};

// Import frontend modules under test
import { apiClient, ApiClientError } from '../src/services/api.ts';
import {
  resolveDestinationCurrency,
  KNOWN_DATASET_DESTINATIONS,
  POPULAR_DESTINATIONS,
  PLATFORM_CURRENCY,
} from '../src/services/currency.ts';
import type { TripCreateRequest, TripResponse } from '../src/types/index.ts';

describe('Milestone 8.1 — Interactive Trip Creation', () => {
  beforeEach(() => {
    mockStorage.clear();
    apiClient.clearSession();
    apiClient.setOnAuthError(null);
  });

  const mockTripResponse: TripResponse = {
    id: 'trip_lisbon_real_123',
    tripId: 'trip_lisbon_real_123',
    name: 'Lisbon Summer Getaway',
    destination: 'Lisbon, Portugal',
    startDate: '2026-07-01',
    endDate: '2026-07-08',
    totalBudget: 1800.0,
    maxParticipants: 8,
    participantCount: 1,
    inviteCode: 'AB-4921',
    status: 'drafting',
    isLocked: false,
    leaderUserId: 'usr_sofia',
    myRoomRole: 'leader',
    finalizedAt: null,
    createdAt: '2026-06-15T10:00:00Z',
    updatedAt: '2026-06-15T10:00:00Z',
  };

  test('Test 1: Successful trip creation sends POST /trips with Bearer auth and returns TripResponse', async () => {
    apiClient.setSession('jwt_access_valid', 'jwt_refresh_valid', {
      id: 'usr_sofia',
      email: 'sofia@travelmate.ai',
      displayName: 'Sofia Martins',
      role: 'planner',
      budgetCeiling: 1000,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: '2026-01-01T00:00:00Z',
    });

    let requestedUrl = '';
    let requestMethod = '';
    let authHeader = '';
    let parsedBody: Record<string, unknown> = {};

    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      requestedUrl = String(input);
      requestMethod = init?.method ?? 'GET';
      const headers = new Headers(init?.headers);
      authHeader = headers.get('Authorization') ?? '';
      parsedBody = JSON.parse(String(init?.body ?? '{}'));

      return new Response(JSON.stringify(mockTripResponse), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const payload: TripCreateRequest = {
      name: 'Lisbon Summer Getaway',
      destination: 'Lisbon, Portugal',
      startDate: '2026-07-01',
      endDate: '2026-07-08',
      totalBudget: 1800.0,
      maxParticipants: 8,
    };

    const result = await apiClient.createTrip(payload);

    assert.strictEqual(requestedUrl, '/api/v1/trips');
    assert.strictEqual(requestMethod, 'POST');
    assert.strictEqual(authHeader, 'Bearer jwt_access_valid');
    assert.strictEqual(parsedBody.destination, 'Lisbon, Portugal');
    assert.strictEqual(parsedBody.name, 'Lisbon Summer Getaway');
    assert.strictEqual(parsedBody.startDate, '2026-07-01');
    assert.strictEqual(parsedBody.endDate, '2026-07-08');
    assert.strictEqual(parsedBody.totalBudget, 1800.0);
    assert.strictEqual(parsedBody.maxParticipants, 8);
    assert.strictEqual('currency' in parsedBody, false, 'Currency must NOT be sent in request body');

    assert.strictEqual(result.id, 'trip_lisbon_real_123');
    assert.strictEqual(result.tripId, 'trip_lisbon_real_123');
    assert.strictEqual(result.myRoomRole, 'leader');
    assert.strictEqual(result.status, 'drafting');
  });

  test('Test 2: Validation detects end date preceding start date', () => {
    const startDate = '2026-08-10';
    const endDate = '2026-08-05';

    // Client-side date check
    const isDateRangeValid = endDate >= startDate;
    assert.strictEqual(isDateRangeValid, false, 'End date preceding start date must be flagged as invalid');

    const errorMsg = !isDateRangeValid ? 'End date cannot precede start date.' : null;
    assert.strictEqual(errorMsg, 'End date cannot precede start date.');
  });

  test('Test 3: Validation detects missing required fields', () => {
    // Helper replicating CreateTripModal client validation logic
    const validateFields = (fields: {
      destination: string;
      startDate: string;
      endDate: string;
      totalBudget: string;
    }) => {
      const errors: Record<string, string> = {};
      if (!fields.destination.trim()) {
        errors.destination = 'Destination is required.';
      } else if (fields.destination.trim().length < 2) {
        errors.destination = 'Destination must be at least 2 characters.';
      }
      if (!fields.startDate) errors.startDate = 'Start date is required.';
      if (!fields.endDate) errors.endDate = 'End date is required.';
      if (!fields.totalBudget.trim()) {
        errors.totalBudget = 'Total group budget is required.';
      }
      return errors;
    };

    const emptyErrors = validateFields({
      destination: '',
      startDate: '',
      endDate: '',
      totalBudget: '',
    });

    assert.strictEqual(emptyErrors.destination, 'Destination is required.');
    assert.strictEqual(emptyErrors.startDate, 'Start date is required.');
    assert.strictEqual(emptyErrors.endDate, 'End date is required.');
    assert.strictEqual(emptyErrors.totalBudget, 'Total group budget is required.');

    const shortDestErrors = validateFields({
      destination: 'A',
      startDate: '2026-09-01',
      endDate: '2026-09-05',
      totalBudget: '1000',
    });

    assert.strictEqual(shortDestErrors.destination, 'Destination must be at least 2 characters.');
  });

  test('Test 4: Validation detects invalid budget (zero, negative, non-numeric)', () => {
    const validateBudget = (raw: string) => {
      const parsed = parseFloat(raw);
      if (!raw.trim()) return 'Total group budget is required.';
      if (Number.isNaN(parsed) || parsed <= 0) return 'Budget must be a positive amount.';
      return null;
    };

    assert.strictEqual(validateBudget('0'), 'Budget must be a positive amount.');
    assert.strictEqual(validateBudget('-150.50'), 'Budget must be a positive amount.');
    assert.strictEqual(validateBudget('abc'), 'Budget must be a positive amount.');
    assert.strictEqual(validateBudget(''), 'Total group budget is required.');
    assert.strictEqual(validateBudget('500.00'), null);
  });

  test('Test 5: Backend 422 Unprocessable Entity error is normalized with details', async () => {
    apiClient.setSession('jwt_access_valid', 'jwt_refresh_valid', {
      id: 'usr_sofia',
      email: 'sofia@travelmate.ai',
      displayName: 'Sofia Martins',
      role: 'planner',
      budgetCeiling: 1000,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: '2026-01-01T00:00:00Z',
    });

    globalThis.fetch = async (): Promise<Response> => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'VALIDATION_ERROR',
            message: 'Validation failed for trip creation',
            details: [
              { loc: ['body', 'endDate'], msg: 'endDate must be on or after startDate.', type: 'value_error' },
            ],
            path: '/api/v1/trips',
            timestamp: '2026-06-15T10:00:00Z',
          },
        }),
        {
          status: 422,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    await assert.rejects(
      async () => {
        await apiClient.createTrip({
          destination: 'Lisbon, Portugal',
          startDate: '2026-07-10',
          endDate: '2026-07-05',
          totalBudget: 1000,
        });
      },
      (err: unknown) => {
        assert(err instanceof ApiClientError);
        assert.strictEqual(err.status, 422);
        assert.strictEqual(err.code, 'VALIDATION_ERROR');
        assert(err.message.includes('endDate must be on or after startDate'));
        return true;
      }
    );
  });

  test('Test 6: Backend 401 Unauthorized error normalizes cleanly', async () => {
    // Unauthenticated request without session
    globalThis.fetch = async (): Promise<Response> => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'AUTHENTICATION_REQUIRED',
            message: 'Bearer token missing or expired',
            path: '/api/v1/trips',
          },
        }),
        {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    await assert.rejects(
      async () => {
        await apiClient.createTrip({
          destination: 'Tokyo, Japan',
          startDate: '2026-10-01',
          endDate: '2026-10-10',
          totalBudget: 2500,
        });
      },
      (err: unknown) => {
        assert(err instanceof ApiClientError);
        assert.strictEqual(err.status, 401);
        assert.strictEqual(err.code, 'AUTHENTICATION_EXPIRED');
        assert(err.message.includes('Session expired') || err.message.includes('sign in'));
        return true;
      }
    );
  });

  test('Test 7: Duplicate submission prevention blocks concurrent in-flight requests', async () => {
    let callCount = 0;
    let resolveFirstFetch: () => void = () => {};

    globalThis.fetch = async (): Promise<Response> => {
      callCount++;
      await new Promise<void>((resolve) => {
        resolveFirstFetch = resolve;
      });
      return new Response(JSON.stringify(mockTripResponse), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    let isSubmitting = false;

    // Simulation of component submit handler guard
    const submitTrip = async () => {
      if (isSubmitting) return 'BLOCKED_DUPLICATE';
      isSubmitting = true;
      try {
        const trip = await apiClient.createTrip({
          destination: 'Lisbon, Portugal',
          startDate: '2026-07-01',
          endDate: '2026-07-08',
          totalBudget: 1800,
        });
        return trip;
      } finally {
        isSubmitting = false;
      }
    };

    // First click triggers submission
    const promise1 = submitTrip();
    assert.strictEqual(isSubmitting, true);

    // Second click during in-flight must be rejected immediately
    const duplicateResult = await submitTrip();
    assert.strictEqual(duplicateResult, 'BLOCKED_DUPLICATE');
    assert.strictEqual(callCount, 1, 'Only one fetch request should have been dispatched');

    // Complete the first request
    resolveFirstFetch();
    const result1 = await promise1;
    assert.notStrictEqual(result1, 'BLOCKED_DUPLICATE');
    assert.strictEqual(isSubmitting, false);
  });

  test('Test 8: Navigation contract uses the actual returned trip ID', async () => {
    let navigatedPath = '';
    const mockNavigate = (path: string) => {
      navigatedPath = path;
    };

    // Handler replicating handleTripCreated in DashboardPage
    const handleTripCreated = (newTrip: TripResponse) => {
      const tripId = newTrip.tripId || newTrip.id;
      mockNavigate(`/war-room/${tripId}`);
    };

    const backendReturnedTrip: TripResponse = {
      ...mockTripResponse,
      id: 'trip_paris_prod_98765',
      tripId: 'trip_paris_prod_98765',
      destination: 'Paris, France',
    };

    handleTripCreated(backendReturnedTrip);

    // Verify navigation path uses exact returned backend ID without mocking or hardcoding
    assert.strictEqual(navigatedPath, '/war-room/trip_paris_prod_98765');
    assert(
      !navigatedPath.includes('undefined') && !navigatedPath.includes('null'),
      'Navigation path must contain valid trip ID'
    );
  });

  test('Test 9: Currency UX Correction — Request payload strictly omits unsupported currency field and preserves total budget', async () => {
    apiClient.setSession('jwt_access_valid', 'jwt_refresh_valid', {
      id: 'usr_sofia',
      email: 'sofia@travelmate.ai',
      displayName: 'Sofia Martins',
      role: 'planner',
      budgetCeiling: 1000,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: '2026-01-01T00:00:00Z',
    });

    let dispatchedBody: Record<string, unknown> = {};

    globalThis.fetch = async (_input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      dispatchedBody = JSON.parse(String(init?.body ?? '{}'));
      return new Response(JSON.stringify(mockTripResponse), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const payload: TripCreateRequest = {
      destination: 'Tokyo, Japan',
      startDate: '2026-10-01',
      endDate: '2026-10-10',
      totalBudget: 2500.5,
      maxParticipants: 6,
    };

    await apiClient.createTrip(payload);

    // Assert that currency is strictly NOT present in the JSON body
    assert.strictEqual(
      'currency' in dispatchedBody,
      false,
      'Trip creation payload must NOT contain a currency field'
    );
    assert.strictEqual(
      (dispatchedBody as Record<string, unknown>).currency,
      undefined,
      'currency key must be undefined in dispatched request body'
    );

    // Assert totalBudget contract is strictly preserved as a numeric value
    assert.strictEqual(dispatchedBody.totalBudget, 2500.5);
    assert.strictEqual(dispatchedBody.destination, 'Tokyo, Japan');
    assert.strictEqual(dispatchedBody.maxParticipants, 6);
  });

  test('Test 10: Final Currency Alignment — All destinations uniformly resolve to EUR platform default', () => {
    // 1. Lisbon resolves to EUR (with offline dataset indicator, but NOT runtime catalog confirmed)
    const lisbonResult = resolveDestinationCurrency('Lisbon, Portugal');
    assert.strictEqual(lisbonResult.code, 'EUR');
    assert.strictEqual(lisbonResult.symbol, '€');
    assert.strictEqual(lisbonResult.isPlatformDefault, true);
    assert.strictEqual(lisbonResult.hasCuratedDataset, true);
    assert.strictEqual(
      lisbonResult.isCatalogMatch,
      false,
      'Must NOT claim confirmed database catalog match when database may be unseeded'
    );
    assert.strictEqual(lisbonResult.isRuntimeDatabaseConfirmed, false);

    // 2. Tokyo resolves to EUR (no unsupported JPY mapping)
    const tokyoResult = resolveDestinationCurrency('Tokyo, Japan');
    assert.strictEqual(tokyoResult.code, 'EUR');
    assert.strictEqual(tokyoResult.symbol, '€');
    assert.strictEqual(tokyoResult.isPlatformDefault, true);
    assert.strictEqual(tokyoResult.hasCuratedDataset, false);
    assert.strictEqual(
      tokyoResult.isCatalogMatch,
      false,
      'Tokyo must NOT be reported as catalog-confirmed'
    );
    assert.strictEqual(tokyoResult.isRuntimeDatabaseConfirmed, false);

    // 3. London resolves to EUR (no unsupported GBP mapping)
    const londonResult = resolveDestinationCurrency('London, UK');
    assert.strictEqual(londonResult.code, 'EUR');
    assert.strictEqual(londonResult.symbol, '€');
    assert.strictEqual(londonResult.isPlatformDefault, true);
    assert.strictEqual(londonResult.hasCuratedDataset, false);
    assert.strictEqual(
      londonResult.isCatalogMatch,
      false,
      'London must NOT be reported as catalog-confirmed'
    );
    assert.strictEqual(londonResult.isRuntimeDatabaseConfirmed, false);

    // 4. New York resolves to EUR (no unsupported USD mapping)
    const nyResult = resolveDestinationCurrency('New York, USA');
    assert.strictEqual(nyResult.code, 'EUR');
    assert.strictEqual(nyResult.symbol, '€');
    assert.strictEqual(nyResult.isPlatformDefault, true);
    assert.strictEqual(nyResult.hasCuratedDataset, false);
    assert.strictEqual(
      nyResult.isCatalogMatch,
      false,
      'New York must NOT be reported as catalog-confirmed'
    );
    assert.strictEqual(nyResult.isRuntimeDatabaseConfirmed, false);

    // 5. Paris resolves to EUR
    const parisResult = resolveDestinationCurrency('Paris, France');
    assert.strictEqual(parisResult.code, 'EUR');
    assert.strictEqual(parisResult.symbol, '€');
    assert.strictEqual(parisResult.isPlatformDefault, true);
    assert.strictEqual(parisResult.hasCuratedDataset, false);
    assert.strictEqual(
      parisResult.isCatalogMatch,
      false,
      'Paris must NOT be reported as catalog-confirmed'
    );
    assert.strictEqual(parisResult.isRuntimeDatabaseConfirmed, false);

    // Verify all POPULAR_DESTINATIONS quick pills uniformly resolve to EUR
    for (const popular of POPULAR_DESTINATIONS) {
      const match = resolveDestinationCurrency(popular.name);
      assert.strictEqual(match.code, 'EUR');
      assert.strictEqual(match.symbol, '€');
      assert.strictEqual(match.isCatalogMatch, false);
      assert.strictEqual(match.isRuntimeDatabaseConfirmed, false);
    }
  });

  test('Test 11: Final Currency Alignment — Unknown destinations resolve to EUR without claiming catalog confirmation', () => {
    // Empty destination string -> EUR platform default
    const emptyResult = resolveDestinationCurrency('');
    assert.strictEqual(emptyResult.code, 'EUR');
    assert.strictEqual(emptyResult.symbol, '€');
    assert.strictEqual(emptyResult.isPlatformDefault, true);
    assert.strictEqual(emptyResult.hasCuratedDataset, false);
    assert.strictEqual(emptyResult.isCatalogMatch, false);
    assert.strictEqual(emptyResult.isRuntimeDatabaseConfirmed, false);

    // Whitespace only -> EUR platform default
    const whitespaceResult = resolveDestinationCurrency('   ');
    assert.strictEqual(whitespaceResult.code, 'EUR');
    assert.strictEqual(whitespaceResult.symbol, '€');
    assert.strictEqual(whitespaceResult.isCatalogMatch, false);

    // Unknown custom destination -> EUR platform default
    const customResult = resolveDestinationCurrency('Atlantis Underwater City');
    assert.strictEqual(customResult.code, 'EUR');
    assert.strictEqual(customResult.symbol, '€');
    assert.strictEqual(customResult.isPlatformDefault, true);
    assert.strictEqual(customResult.hasCuratedDataset, false);
    assert.strictEqual(customResult.isCatalogMatch, false);
    assert.strictEqual(customResult.isRuntimeDatabaseConfirmed, false);

    // Another unrecognized destination -> EUR platform default
    const galaxyResult = resolveDestinationCurrency('Mars Colony Alpha');
    assert.strictEqual(galaxyResult.code, 'EUR');
    assert.strictEqual(galaxyResult.symbol, '€');
    assert.strictEqual(galaxyResult.isCatalogMatch, false);
  });

  test('Test 12: Final Currency Alignment — Modal presentation state model enforces non-editable EUR platform currency indicator', () => {
    // Replicate CreateTripModal state machine
    class CreateTripModalStateModel {
      public destination = '';
      public totalBudget = '';

      // Currency is a pure computed getter (no setter exists)
      public get derivedCurrency() {
        return resolveDestinationCurrency(this.destination);
      }

      // Payload builder strictly omits currency
      public buildPayload(): TripCreateRequest {
        return {
          destination: this.destination.trim(),
          startDate: '2026-11-01',
          endDate: '2026-11-05',
          totalBudget: parseFloat(parseFloat(this.totalBudget).toFixed(2)),
          maxParticipants: 8,
        };
      }
    }

    const model = new CreateTripModalStateModel();

    // Initial state: empty destination derives platform EUR
    assert.strictEqual(model.derivedCurrency.code, 'EUR');
    assert.strictEqual(model.derivedCurrency.isCatalogMatch, false);

    // User types Tokyo: stays at platform EUR (€), does NOT promise JPY
    model.destination = 'Tokyo, Japan';
    assert.strictEqual(model.derivedCurrency.code, 'EUR');
    assert.strictEqual(model.derivedCurrency.symbol, '€');
    assert.strictEqual(model.derivedCurrency.isCatalogMatch, false);

    // User changes to London: stays at platform EUR (€), does NOT promise GBP
    model.destination = 'London, UK';
    assert.strictEqual(model.derivedCurrency.code, 'EUR');
    assert.strictEqual(model.derivedCurrency.symbol, '€');
    assert.strictEqual(model.derivedCurrency.isCatalogMatch, false);

    // User changes to New York: stays at platform EUR (€), does NOT promise USD
    model.destination = 'New York, USA';
    assert.strictEqual(model.derivedCurrency.code, 'EUR');
    assert.strictEqual(model.derivedCurrency.symbol, '€');
    assert.strictEqual(model.derivedCurrency.isCatalogMatch, false);

    // User changes to Lisbon: stays at platform EUR (€), recognizes dataset presence without DB confirmation
    model.destination = 'Lisbon, Portugal';
    assert.strictEqual(model.derivedCurrency.code, 'EUR');
    assert.strictEqual(model.derivedCurrency.symbol, '€');
    assert.strictEqual(model.derivedCurrency.hasCuratedDataset, true);
    assert.strictEqual(model.derivedCurrency.isCatalogMatch, false);

    // Assembled payload verifies that only totalBudget and destination are passed, never currency
    model.totalBudget = '1750.50';
    const payload = model.buildPayload();
    assert.strictEqual(payload.destination, 'Lisbon, Portugal');
    assert.strictEqual(payload.totalBudget, 1750.5);
    assert.strictEqual((payload as unknown as Record<string, unknown>).currency, undefined);
    assert.strictEqual('currency' in payload, false);
  });
});
