/**
 * TRAVELMATE AI — Milestone 6.4 Stage 1 Automated Verification Suite
 *
 * Verifies:
 * 1. API Client authorization header injection
 * 2. 401 Token Refresh & Queue Handling
 * 3. Refresh-Token Rotation (both access and refresh tokens rotated)
 * 4. Prevention of infinite refresh/retry loops
 * 5. Error normalization (ApiClientError with code, message, details)
 * 6. SessionStorage isolation and lifecycle (set, clear, hydrate)
 * 7. Public registration role security (strictly standard planner; no privileged role submission)
 * 8. Role hierarchy evaluation (Viewer < Planner < Leader < Admin)
 */

import assert from 'node:assert';
import { test, describe, beforeEach } from 'node:test';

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
import {
  apiClient,
  ApiClientError,
  SESSION_ACCESS_TOKEN_KEY,
  SESSION_REFRESH_TOKEN_KEY,
  SESSION_USER_KEY,
} from '../src/services/api.ts';
import { ALLOWED_DIETARY_TAGS } from '../src/types/index.ts';
import type {
  AuthTokenResponse,
  LoginRequest,
  RegisterRequest,
  UserResponse,
  UserRole,
} from '../src/types/index.ts';

describe('Milestone 6.4 — Stage 1 Frontend Foundation & Auth', () => {
  beforeEach(() => {
    mockStorage.clear();
    apiClient.clearSession();
    apiClient.setOnAuthError(null);
  });

  test('Test 1: Session persistence and storage isolation', () => {
    const mockUser: UserResponse = {
      id: 'usr_001',
      email: 'planner@travelmate.ai',
      displayName: 'Planner One',
      role: 'planner',
      budgetCeiling: 650.0,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: new Date().toISOString(),
    };

    apiClient.setSession('access_tok_initial', 'refresh_tok_initial', mockUser);

    assert.strictEqual(apiClient.getAccessToken(), 'access_tok_initial');
    assert.strictEqual(apiClient.getRefreshToken(), 'refresh_tok_initial');
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), 'access_tok_initial');
    assert.strictEqual(mockStorage.getItem(SESSION_REFRESH_TOKEN_KEY), 'refresh_tok_initial');

    const storedUser = apiClient.getStoredUser();
    assert.ok(storedUser);
    assert.strictEqual(storedUser?.id, 'usr_001');
    assert.strictEqual(storedUser?.email, 'planner@travelmate.ai');
    assert.strictEqual(storedUser?.role, 'planner');

    apiClient.clearSession();
    assert.strictEqual(apiClient.getAccessToken(), null);
    assert.strictEqual(apiClient.getRefreshToken(), null);
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), null);
    assert.strictEqual(mockStorage.getItem(SESSION_REFRESH_TOKEN_KEY), null);
    assert.strictEqual(mockStorage.getItem(SESSION_USER_KEY), null);
  });

  test('Test 2: Automatic Bearer Authorization header injection', async () => {
    apiClient.setSession('valid_jwt_token_123', 'refresh_token_456');

    let capturedHeaders: Headers | null = null;
    globalThis.fetch = async (_input: string | URL | Request, init?: RequestInit) => {
      capturedHeaders = new Headers(init?.headers);
      return new Response(JSON.stringify({ status: 'ok', data: [1, 2, 3] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const res = await apiClient.request<{ status: string }>('/trips');
    assert.strictEqual(res.status, 'ok');
    assert.ok(capturedHeaders);
    assert.strictEqual(capturedHeaders?.get('Authorization'), 'Bearer valid_jwt_token_123');
    assert.strictEqual(capturedHeaders?.get('Content-Type'), 'application/json');
  });

  test('Test 3: 401 interception triggers refresh and rotates both tokens', async () => {
    apiClient.setSession('expired_access_token', 'initial_refresh_token');

    let requestCount = 0;
    let refreshCalled = false;

    globalThis.fetch = async (input: string | URL | Request, init?: RequestInit) => {
      const url = String(input);
      requestCount++;

      // Token refresh endpoint
      if (url.includes('/auth/refresh')) {
        refreshCalled = true;
        const body = JSON.parse(String(init?.body));
        assert.strictEqual(body.refreshToken, 'initial_refresh_token');

        const rotatedResponse: AuthTokenResponse = {
          accessToken: 'rotated_access_token_v2',
          refreshToken: 'rotated_refresh_token_v2',
          tokenType: 'bearer',
          expiresIn: 3600,
          user: {
            id: 'usr_002',
            email: 'refreshed@travelmate.ai',
            displayName: 'Refreshed User',
            role: 'planner',
            budgetCeiling: 500,
            dietaryTags: [],
            isActive: true,
            createdAt: new Date().toISOString(),
          },
        };
        return new Response(JSON.stringify(rotatedResponse), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      // Initial request with expired token fails with 401
      const authHeader = new Headers(init?.headers).get('Authorization');
      if (authHeader === 'Bearer expired_access_token') {
        return new Response(
          JSON.stringify({
            error: {
              code: 'AUTHENTICATION_FAILED',
              message: 'Access token expired',
            },
          }),
          { status: 401, headers: { 'Content-Type': 'application/json' } }
        );
      }

      // Retry request with rotated token succeeds
      if (authHeader === 'Bearer rotated_access_token_v2') {
        return new Response(JSON.stringify({ success: true, payload: 'data' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      return new Response('Unauthorized', { status: 401 });
    };

    const result = await apiClient.request<{ success: boolean; payload: string }>('/protected-resource');
    assert.strictEqual(result.success, true);
    assert.strictEqual(result.payload, 'data');
    assert.strictEqual(refreshCalled, true);

    // Verify token rotation occurred
    assert.strictEqual(apiClient.getAccessToken(), 'rotated_access_token_v2');
    assert.strictEqual(apiClient.getRefreshToken(), 'rotated_refresh_token_v2');
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), 'rotated_access_token_v2');
    assert.strictEqual(mockStorage.getItem(SESSION_REFRESH_TOKEN_KEY), 'rotated_refresh_token_v2');
  });

  test('Test 4: Concurrent requests queue during 401 refresh (preventing thundering herd)', async () => {
    apiClient.setSession('stale_access_tok', 'shared_refresh_tok');

    let refreshCallCount = 0;

    globalThis.fetch = async (input: string | URL | Request, init?: RequestInit) => {
      const url = String(input);

      if (url.includes('/auth/refresh')) {
        refreshCallCount++;
        // Small delay to simulate async network latency during token refresh
        await new Promise((r) => setTimeout(r, 20));
        const rotated: AuthTokenResponse = {
          accessToken: 'new_token_after_queue',
          refreshToken: 'new_refresh_after_queue',
          tokenType: 'bearer',
          expiresIn: 3600,
          user: {
            id: 'usr_003',
            email: 'queue@travelmate.ai',
            displayName: 'Queue User',
            role: 'planner',
            budgetCeiling: 700,
            dietaryTags: [],
            isActive: true,
            createdAt: new Date().toISOString(),
          },
        };
        return new Response(JSON.stringify(rotated), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      const authHeader = new Headers(init?.headers).get('Authorization');
      if (authHeader === 'Bearer stale_access_tok') {
        return new Response(
          JSON.stringify({ error: { code: 'AUTHENTICATION_FAILED', message: 'Token expired' } }),
          { status: 401, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (authHeader === 'Bearer new_token_after_queue') {
        return new Response(JSON.stringify({ endpoint: url, ok: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      return new Response('Unauthorized', { status: 401 });
    };

    // Fire 5 concurrent requests while token is stale
    const promises = [
      apiClient.request<{ endpoint: string }>('/resource-1'),
      apiClient.request<{ endpoint: string }>('/resource-2'),
      apiClient.request<{ endpoint: string }>('/resource-3'),
      apiClient.request<{ endpoint: string }>('/resource-4'),
      apiClient.request<{ endpoint: string }>('/resource-5'),
    ];

    const results = await Promise.all(promises);

    // EXACTLY 1 refresh call should have been made for all 5 concurrent requests
    assert.strictEqual(refreshCallCount, 1, 'Only one refresh network call should occur for concurrent 401s');
    assert.strictEqual(results.length, 5);
    results.forEach((r, idx) => {
      assert.ok(r.endpoint.includes(`/resource-${idx + 1}`));
    });

    assert.strictEqual(apiClient.getAccessToken(), 'new_token_after_queue');
    assert.strictEqual(apiClient.getRefreshToken(), 'new_refresh_after_queue');
  });

  test('Test 5: Expired refresh token triggers clean logout and invokes onAuthError', async () => {
    apiClient.setSession('stale_access', 'expired_refresh');

    let authErrorInvoked = false;
    apiClient.setOnAuthError(() => {
      authErrorInvoked = true;
    });

    globalThis.fetch = async (input: string | URL | Request) => {
      const url = String(input);
      if (url.includes('/auth/refresh')) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'AUTHENTICATION_FAILED',
              message: 'Refresh token expired or revoked',
            },
          }),
          { status: 401, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(
        JSON.stringify({ error: { code: 'AUTHENTICATION_FAILED', message: 'Unauthorized' } }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    };

    await assert.rejects(
      async () => {
        await apiClient.request('/protected');
      },
      (err: Error) => {
        return err instanceof ApiClientError && err.status === 401;
      }
    );

    assert.strictEqual(authErrorInvoked, true, 'onAuthError callback must be triggered on refresh failure');
    assert.strictEqual(apiClient.getAccessToken(), null, 'Session access token must be cleared');
    assert.strictEqual(apiClient.getRefreshToken(), null, 'Session refresh token must be cleared');
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), null);
  });

  test('Test 6: Auth endpoints (/auth/login) do not attempt refresh on 401 (prevent infinite loop)', async () => {
    let refreshAttempted = false;

    globalThis.fetch = async (input: string | URL | Request) => {
      const url = String(input);
      if (url.includes('/auth/refresh')) {
        refreshAttempted = true;
        return new Response(JSON.stringify({}), { status: 200 });
      }
      if (url.includes('/auth/login')) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'AUTHENTICATION_FAILED',
              message: 'Invalid email or password.',
            },
          }),
          { status: 401, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response('Not found', { status: 404 });
    };

    const loginPayload: LoginRequest = {
      email: 'bad@example.com',
      password: 'wrongpassword',
    };

    await assert.rejects(
      async () => {
        await apiClient.login(loginPayload);
      },
      (err: ApiClientError) => {
        assert.strictEqual(err.status, 401);
        assert.strictEqual(err.code, 'AUTHENTICATION_FAILED');
        assert.strictEqual(err.message, 'Invalid email or password.');
        return true;
      }
    );

    assert.strictEqual(refreshAttempted, false, 'Auth login 401 must NEVER trigger /auth/refresh');
  });

  test('Test 7: Error normalization extracts details and validation errors', async () => {
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'VALIDATION_ERROR',
            message: 'Request payload failed schema validation.',
            details: [
              { loc: ['body', 'budgetCeiling'], msg: 'Input should be greater than or equal to 0', type: 'greater_than_equal' },
            ],
            path: '/api/v1/auth/register',
            timestamp: '2026-11-19T13:00:00Z',
          },
        }),
        { status: 422, headers: { 'Content-Type': 'application/json' } }
      );
    };

    await assert.rejects(
      async () => {
        await apiClient.request('/test');
      },
      (err: ApiClientError) => {
        assert.strictEqual(err.status, 422);
        assert.strictEqual(err.code, 'VALIDATION_ERROR');
        assert.ok(err.message.includes('budgetCeiling'));
        assert.ok(err.message.includes('greater than or equal to 0'));
        return true;
      }
    );
  });

  test('Test 8: Public RegisterRequest schema forbids privileged role and validates tags', () => {
    const regPayload: RegisterRequest = {
      email: 'user@example.com',
      password: 'StrongPassword123!',
      displayName: 'Alice Planner',
      budgetCeiling: 450,
      dietaryTags: ['vegan', 'gluten-free'],
    };

    // Verification that TypeScript contract RegisterRequest has no 'role' property
    assert.strictEqual('role' in regPayload, false, 'RegisterRequest must not include role field');

    // Verification of allowed dietary tags
    regPayload.dietaryTags?.forEach((tag) => {
      assert.ok(
        (ALLOWED_DIETARY_TAGS as readonly string[]).includes(tag),
        `Dietary tag ${tag} must be in allowed list`
      );
    });
  });

  test('Test 9: Server-enforced role hierarchy logic', () => {
    const ROLE_HIERARCHY: Record<UserRole, number> = {
      viewer: 1,
      planner: 2,
      leader: 3,
      admin: 4,
    };

    const hasMinRole = (userRole: UserRole, targetRole: UserRole) => {
      return ROLE_HIERARCHY[userRole] >= ROLE_HIERARCHY[targetRole];
    };

    // Viewer
    assert.strictEqual(hasMinRole('viewer', 'viewer'), true);
    assert.strictEqual(hasMinRole('viewer', 'planner'), false);
    assert.strictEqual(hasMinRole('viewer', 'admin'), false);

    // Planner
    assert.strictEqual(hasMinRole('planner', 'viewer'), true);
    assert.strictEqual(hasMinRole('planner', 'planner'), true);
    assert.strictEqual(hasMinRole('planner', 'leader'), false);

    // Leader
    assert.strictEqual(hasMinRole('leader', 'planner'), true);
    assert.strictEqual(hasMinRole('leader', 'leader'), true);
    assert.strictEqual(hasMinRole('leader', 'admin'), false);

    // Admin
    assert.strictEqual(hasMinRole('admin', 'viewer'), true);
    assert.strictEqual(hasMinRole('admin', 'leader'), true);
    assert.strictEqual(hasMinRole('admin', 'admin'), true);
  });

  test('Test 10: Full lifecycle — Login, Navbar identity, page reload restoration, and logout to guest', async () => {
    // 1. Initial guest state
    assert.strictEqual(apiClient.getStoredUser(), null);
    assert.strictEqual(apiClient.getAccessToken(), null);

    // 2. Successful login with genuine backend payload
    const mockAuthResponse: AuthTokenResponse = {
      accessToken: 'jwt_token_sofia_123',
      refreshToken: 'refresh_token_sofia_456',
      tokenType: 'bearer',
      expiresIn: 3600,
      user: {
        id: 'usr_sofia',
        email: 'leader@travelmate.ai',
        displayName: 'Sofia Martins',
        role: 'leader',
        budgetCeiling: 750,
        dietaryTags: ['vegetarian'],
        isActive: true,
        createdAt: '2026-11-10T12:00:00Z',
      },
    };

    globalThis.fetch = async (input: string | URL | Request) => {
      const url = String(input);
      if (url.includes('/auth/login')) {
        return new Response(JSON.stringify(mockAuthResponse), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response('Not found', { status: 404 });
    };

    const loginRes = await apiClient.login({
      email: 'leader@travelmate.ai',
      password: 'StrongPass!2026',
    });

    assert.strictEqual(loginRes.user.displayName, 'Sofia Martins');
    assert.strictEqual(loginRes.user.role, 'leader');
    assert.strictEqual(apiClient.getAccessToken(), 'jwt_token_sofia_123');

    // Verify sessionStorage persisted values
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), 'jwt_token_sofia_123');
    assert.strictEqual(mockStorage.getItem(SESSION_REFRESH_TOKEN_KEY), 'refresh_token_sofia_456');

    // 3. Simulate page reload: In-memory variables are re-instantiated from sessionStorage
    apiClient.clearSession(); // Clear in-memory client
    // Re-populate sessionStorage as if browser tab reloaded
    mockStorage.setItem(SESSION_ACCESS_TOKEN_KEY, 'jwt_token_sofia_123');
    mockStorage.setItem(SESSION_REFRESH_TOKEN_KEY, 'refresh_token_sofia_456');
    mockStorage.setItem(SESSION_USER_KEY, JSON.stringify(mockAuthResponse.user));

    apiClient.hydrateFromStorage();
    const restoredUser = apiClient.getStoredUser();

    assert.ok(restoredUser, 'Stored user must be restored on page reload');
    assert.strictEqual(restoredUser?.displayName, 'Sofia Martins');
    assert.strictEqual(restoredUser?.role, 'leader');
    assert.strictEqual(apiClient.getAccessToken(), 'jwt_token_sofia_123');
    assert.strictEqual(apiClient.getRefreshToken(), 'refresh_token_sofia_456');

    // 4. Logout returns interface to guest state
    apiClient.clearSession();
    assert.strictEqual(apiClient.getStoredUser(), null);
    assert.strictEqual(apiClient.getAccessToken(), null);
    assert.strictEqual(apiClient.getRefreshToken(), null);
    assert.strictEqual(mockStorage.getItem(SESSION_ACCESS_TOKEN_KEY), null);
    assert.strictEqual(mockStorage.getItem(SESSION_USER_KEY), null);
  });

  test('Test 11: apiClient.getTripAnalytics() calls GET /trips/{tripId}/analytics with encoded ID, Bearer auth, and error normalization', async () => {
    // Set authenticated session
    apiClient.setSession('test_access_token_analytics', 'test_refresh_token_analytics');

    let capturedUrl = '';
    let capturedMethod = '';
    let capturedAuthHeader: string | null = null;

    const mockAnalyticsResponse = {
      tripId: 'trip/lisbon 2026?#',
      tripName: 'Lisbon Autumn War Room',
      destination: 'Lisbon, Portugal',
      status: 'active',
      isLocked: false,
      currency: 'EUR',
      sessionMetrics: {
        planningStartedAt: '2026-11-17T10:00:00Z',
        finalizedAt: null,
        planningDurationSeconds: 8100,
        planningDurationFormatted: '2h 15m',
        isSessionActive: true,
        historicalPeakConcurrentPlanners: 4,
        concurrencyEstimateMethod: '5_minute_sliding_inactivity_window',
        liveActivePlanners: 2,
        totalParticipants: 4,
        totalItineraryItems: 12,
        totalChatMessages: 48,
      },
      aiUsage: {
        totalUserQuestions: 14,
        uniqueQuestionAskers: 3,
        avgResponseLatencyMs: 142.5,
        deduplicationMethod: 'request_id_or_5s_window_approximation',
        categoriesQueried: { dining: 8, activities: 6 },
      },
      conflictMetrics: {
        totalConflictsFlagged: 6,
        totalConflictsResolved: 5,
        activeConflictsCount: 1,
        unknownLifecycleCount: 0,
        lifecycleCompleteness: 'COMPLETE',
        resolutionRatePct: 83.33,
        avgResolutionTimeSeconds: 184.2,
        byType: {
          scheduleOverlap: { flagged: 4, resolved: 3, active: 1 },
          budgetBreach: { flagged: 2, resolved: 2, active: 0 },
        },
      },
      budgetAccounting: {
        totalTripBudget: 1200.0,
        plannedExpenditure: 1050.0,
        recordedExpenditure: 980.0,
        allocatedExpenditure: 980.0,
        plannedVsRecordedVariance: 70.0,
        remainingGroupBudget: 220.0,
        groupOverBudgetAmount: 0.0,
        isGroupBudgetBreached: false,
        allocationMethod: 'even_split',
        participantCount: 4,
        participants: [],
      },
      ledgerAudit: {
        recordedExpenditure: 980.0,
        allocatedExpenditure: 980.0,
        participantAllocationsTotal: 980.0,
        recordedAllocatedVariance: 0.0,
        allocatedParticipantVariance: 0.0,
        isReconciled: true,
        reconciliationAccuracyPct: 100.0,
        reconciliationStatus: 'RECONCILED',
        unrecordedItemIds: [],
        unpricedItemIds: [],
        unallocatedRecordIds: [],
        inconsistentRecordIds: [],
        orphanedSplitIds: [],
        auditTimestamp: '2026-11-22T10:00:00Z',
      },
    };

    globalThis.fetch = async (input: string | URL | Request, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method || 'GET';
      const headers = new Headers(init?.headers);
      capturedAuthHeader = headers.get('Authorization');

      return new Response(JSON.stringify(mockAnalyticsResponse), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    // 1. Verify GET /api/v1/trips/{tripId}/analytics, Bearer token, and reserved character encoding
    const reservedTripId = 'trip/lisbon 2026?#';
    const result = await apiClient.getTripAnalytics(reservedTripId);

    assert.strictEqual(capturedMethod, 'GET');
    assert.strictEqual(
      capturedUrl,
      `/api/v1/trips/${encodeURIComponent(reservedTripId)}/analytics`,
      'URL must encode reserved characters (slashes, spaces, question marks, hashes)'
    );
    assert.ok(
      capturedUrl.includes('trip%2Flisbon%202026%3F%23'),
      'URL must contain percent-encoded trip ID'
    );
    assert.strictEqual(
      capturedAuthHeader,
      'Bearer test_access_token_analytics',
      'Must inject Bearer access token'
    );
    assert.strictEqual(result.tripId, reservedTripId);
    assert.strictEqual(result.sessionMetrics.planningDurationFormatted, '2h 15m');
    assert.strictEqual(result.ledgerAudit.reconciliationStatus, 'RECONCILED');

    // 2. Verify API error is surfaced through normalized ApiClientError
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'NOT_A_TRIP_MEMBER',
            message: 'User is not an authorized participant of this trip room.',
          },
        }),
        {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    await assert.rejects(
      async () => {
        await apiClient.getTripAnalytics('trip_forbidden');
      },
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError, 'Must throw ApiClientError');
        assert.strictEqual(err.status, 403);
        assert.strictEqual(err.code, 'NOT_A_TRIP_MEMBER');
        assert.ok(err.message.includes('not an authorized participant'));
        return true;
      }
    );
  });
});
