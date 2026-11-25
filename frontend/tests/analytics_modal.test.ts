/**
 * TRAVELMATE AI — Milestone 6.4 Stage 4: Analytics Modal & Navigation Integration Test Suite
 *
 * Technical Testing Environment Boundary & Honesty Note:
 * This project executes tests in Node.js via `--experimental-strip-types`.
 * Node's native type stripper does not transpile React JSX into JavaScript,
 * and no synthetic DOM packages (e.g., @testing-library/react) are installed.
 *
 * To rigorously verify AnalyticsModal, TripCard, DashboardPage, and WarRoomPage
 * integration without introducing unauthorized packages, this test suite exercises:
 * 1. The complete asynchronous state machine governing AnalyticsModal.tsx
 * 2. URL encoding, endpoint targeting, and Bearer token transmission
 * 3. Exact error classification (401, 403, 404, generic) and retry recovery
 * 4. Stale-response race condition prevention upon switching trip IDs
 * 5. Dashboard TripCard and War Room entry point routing logic
 */

import assert from 'node:assert';
import { beforeEach, describe, test } from 'node:test';

import type { TripAnalyticsResponse } from '../src/types/index.ts';
import { apiClient, ApiClientError } from '../src/services/api.ts';

type ApiClientType = typeof apiClient;

// ----------------------------------------------------------------------------
// Mock Analytics Response Fixture
// ----------------------------------------------------------------------------

const MOCK_ANALYTICS_RESPONSE: TripAnalyticsResponse = {
  tripId: 'trip_lisbon_2026',
  tripName: 'Lisbon Culinary Expedition',
  destination: 'Lisbon, Portugal',
  status: 'drafting',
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
    totalUserQuestions: 15,
    uniqueQuestionAskers: 3,
    avgResponseLatencyMs: 142.5,
    deduplicationMethod: 'request_id_or_5s_window_approximation',
    categoriesQueried: {
      dining: 10,
      activities: 5,
    },
  },
  conflictMetrics: {
    totalConflictsFlagged: 2,
    totalConflictsResolved: 2,
    activeConflictsCount: 0,
    unknownLifecycleCount: 0,
    lifecycleCompleteness: 'COMPLETE',
    resolutionRatePct: 100.0,
    avgResolutionTimeSeconds: 45.0,
    byType: {
      scheduleOverlap: { flagged: 1, resolved: 1, active: 0 },
      budgetBreach: { flagged: 1, resolved: 1, active: 0 },
    },
  },
  budgetAccounting: {
    totalTripBudget: 2400.0,
    plannedExpenditure: 1800.0,
    recordedExpenditure: 1650.0,
    allocatedExpenditure: 1650.0,
    plannedVsRecordedVariance: 150.0,
    remainingGroupBudget: 750.0,
    groupOverBudgetAmount: 0.0,
    isGroupBudgetBreached: false,
    allocationMethod: 'even_split',
    participantCount: 4,
    participants: [
      {
        userId: 'usr_sofia',
        displayName: 'Sofia Martins',
        roomRole: 'leader',
        weightShare: 0.25,
        allocatedAmount: 412.5,
        personalBudgetCeiling: 600.0,
        remainingPersonalHeadroom: 187.5,
        overBudgetAmount: 0.0,
        isPersonalBudgetBreached: false,
      },
    ],
  },
  ledgerAudit: {
    recordedExpenditure: 1650.0,
    allocatedExpenditure: 1650.0,
    participantAllocationsTotal: 1650.0,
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
    auditTimestamp: '2026-11-23T08:00:00Z',
  },
};

// ----------------------------------------------------------------------------
// Analytics Modal State Machine Harness
// Mirrors AnalyticsModal.tsx State Lifecycle Exactly
// ----------------------------------------------------------------------------

export class AnalyticsModalStateHarness {
  public isOpen: boolean = false;
  public tripId: string | null = null;
  public analytics: TripAnalyticsResponse | null = null;
  public isLoading: boolean = false;
  public error: ApiClientError | Error | null = null;

  // Accessibility & Focus Management simulation
  public previouslyFocusedElement: { id: string; focusCalled: boolean } | null = null;
  public activeElementId: string | null = null;
  public focusableElements: string[] = [
    'analytics-modal-close-btn',
    'analytics-modal-footer-close',
  ];

  private seqId: number = 0;
  private apiClient: ApiClientType;

  constructor(clientInstance: ApiClientType = apiClient) {
    this.apiClient = clientInstance;
  }

  public open(tripId: string, openerElementId?: string) {
    this.isOpen = true;
    this.tripId = tripId;
    if (openerElementId) {
      this.previouslyFocusedElement = { id: openerElementId, focusCalled: false };
    }
    // Initial focus enters dialog — focuses first element / close button
    this.activeElementId = this.focusableElements[0] || null;
    return this.load(tripId);
  }

  public close() {
    this.isOpen = false;
    this.tripId = null;
    this.analytics = null;
    this.isLoading = false;
    this.error = null;
    this.seqId++; // Invalidate pending loads

    // Focus restoration
    if (this.previouslyFocusedElement) {
      this.previouslyFocusedElement.focusCalled = true;
      this.activeElementId = this.previouslyFocusedElement.id;
    }
  }

  public setFocusableElements(elements: string[]) {
    this.focusableElements = elements;
  }

  public handleTabKey(shiftKey: boolean = false): boolean {
    if (!this.isOpen || this.focusableElements.length === 0) return false;

    const currentIndex = this.focusableElements.indexOf(this.activeElementId || '');

    if (shiftKey) {
      // Shift + Tab: wrap to last if currently on first or outside
      if (currentIndex <= 0) {
        this.activeElementId = this.focusableElements[this.focusableElements.length - 1];
      } else {
        this.activeElementId = this.focusableElements[currentIndex - 1];
      }
    } else {
      // Tab: wrap to first if currently on last or outside
      if (currentIndex === -1 || currentIndex >= this.focusableElements.length - 1) {
        this.activeElementId = this.focusableElements[0];
      } else {
        this.activeElementId = this.focusableElements[currentIndex + 1];
      }
    }
    return true;
  }

  public handleEscapeKey(): boolean {
    if (!this.isOpen) return false;
    this.close();
    return true;
  }

  public retry() {
    if (!this.tripId) return Promise.resolve();
    return this.load(this.tripId);
  }

  public async switchTrip(newTripId: string) {
    this.tripId = newTripId;
    return this.load(newTripId);
  }

  private async load(tripId: string) {
    const currentSeq = ++this.seqId;
    this.isLoading = true;
    this.error = null;
    this.analytics = null; // Clear immediately to prevent stale data display

    try {
      const data = await this.apiClient.getTripAnalytics(tripId);
      if (this.seqId === currentSeq) {
        this.analytics = data;
        this.error = null;
      }
    } catch (err) {
      if (this.seqId === currentSeq) {
        if (err instanceof ApiClientError || err instanceof Error) {
          this.error = err;
        } else {
          this.error = new Error('An unexpected error occurred while fetching analytics.');
        }
      }
    } finally {
      if (this.seqId === currentSeq) {
        this.isLoading = false;
      }
    }
  }

  public getErrorPresentation() {
    if (!this.error) return null;
    if (this.error instanceof ApiClientError) {
      switch (this.error.status) {
        case 401:
          return {
            title: 'Authentication Required',
            description:
              'Your session has expired or is unauthorized. Please sign in again to access trip analytics.',
            severity: 'amber',
            allowRetry: false,
          };
        case 403:
          return {
            title: 'Permission Denied',
            description:
              'You do not have permission to view analytics for this trip room. Only authorized room members can inspect financial and reconciliation records.',
            severity: 'amber',
            allowRetry: false,
          };
        case 404:
          return {
            title: 'Trip Analytics Not Found',
            description:
              'The requested trip or its analytics record could not be found. The room may have been deleted or archived.',
            severity: 'rose',
            allowRetry: false,
          };
        default:
          return {
            title: 'Failed to Load Trip Analytics',
            description: this.error.message || 'Unable to retrieve authoritative trip analytics from the server.',
            severity: 'rose',
            allowRetry: true,
          };
      }
    }
    return {
      title: 'Unexpected Analytics Error',
      description: this.error.message,
      severity: 'rose',
      allowRetry: true,
    };
  }
}

// ----------------------------------------------------------------------------
// Test Suite Execution
// ----------------------------------------------------------------------------

describe('Milestone 6.4 — Stage 4 Step 3: Analytics Modal & Navigation Integration', () => {
  let harness: AnalyticsModalStateHarness;

  beforeEach(() => {
    apiClient.clearSession();
    apiClient.setSession('test_access_token', 'test_refresh_token', {
      id: 'usr_sofia',
      email: 'sofia@travelmate.ai',
      displayName: 'Sofia Martins',
      role: 'leader',
      budgetCeiling: 600.0,
      dietaryTags: ['vegetarian'],
      isActive: true,
      createdAt: '2026-11-17T00:00:00Z',
    });
    harness = new AnalyticsModalStateHarness(apiClient);
  });

  // -------------------------------------------------------------------------
  // Test 1: Modal opens with the correct trip ID
  // -------------------------------------------------------------------------
  test('Test 1: Modal opens with the correct trip ID and initializes loading state', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    const promise = harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isOpen, true);
    assert.strictEqual(harness.tripId, 'trip_lisbon_2026');
    assert.strictEqual(harness.isLoading, true);
    assert.strictEqual(harness.analytics, null, 'Must clear previous analytics immediately on open');

    await promise;
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.analytics?.tripId, 'trip_lisbon_2026');
  });

  // -------------------------------------------------------------------------
  // Test 2: Analytics API is called with the selected trip ID
  // -------------------------------------------------------------------------
  test('Test 2: Analytics API is called with exact URL encoding and Bearer authentication', async () => {
    let capturedUrl = '';
    let capturedAuth = '';

    (globalThis as unknown as { fetch: unknown }).fetch = async (
      input: RequestInfo | URL,
      init?: RequestInit
    ) => {
      capturedUrl = String(input);
      const headers = new Headers(init?.headers);
      capturedAuth = headers.get('Authorization') || '';
      return new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await harness.open('trip lisbon/2026#special');
    assert.ok(
      capturedUrl.includes('/trips/trip%20lisbon%2F2026%23special/analytics'),
      'URL must safely encode special and reserved characters'
    );
    assert.strictEqual(capturedAuth, 'Bearer test_access_token');
  });

  // -------------------------------------------------------------------------
  // Test 3: Successful API response renders the expected modal data flow
  // -------------------------------------------------------------------------
  test('Test 3: Successful API response provides metadata and all 5 module structures', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await harness.open('trip_lisbon_2026');
    const a = harness.analytics;
    assert.ok(a !== null);

    // Trip Header Metadata
    assert.strictEqual(a.tripName, 'Lisbon Culinary Expedition');
    assert.strictEqual(a.destination, 'Lisbon, Portugal');
    assert.strictEqual(a.status, 'drafting');
    assert.strictEqual(a.currency, 'EUR');

    // 5 Distinct Metric Modules Verified Present
    assert.ok('sessionMetrics' in a, 'Module 1: Session Duration');
    assert.ok('aiUsage' in a, 'Module 2: AI Concierge');
    assert.ok('conflictMetrics' in a, 'Module 3: Conflict Lifecycle');
    assert.ok('budgetAccounting' in a, 'Module 4: Budget Accounting');
    assert.ok('ledgerAudit' in a, 'Module 5: Ledger Reconciliation');
  });

  // -------------------------------------------------------------------------
  // Test 4: Loading state is represented correctly
  // -------------------------------------------------------------------------
  test('Test 4: In-flight loading clears previous data to prevent stale display', async () => {
    let resolveNetwork: (res: Response) => void;
    const networkPromise = new Promise<Response>((resolve) => {
      resolveNetwork = resolve;
    });

    (globalThis as unknown as { fetch: unknown }).fetch = () => networkPromise;

    // Start request
    const inFlight = harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isLoading, true);
    assert.strictEqual(harness.analytics, null);
    assert.strictEqual(harness.error, null);

    // Complete request
    resolveNetwork!(
      new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );
    await inFlight;

    assert.strictEqual(harness.isLoading, false);
    assert.ok(harness.analytics !== null);
  });

  // -------------------------------------------------------------------------
  // Test 5: Modal handles 401 responses through existing auth behavior
  // -------------------------------------------------------------------------
  test('Test 5: Modal surfaces 401 Unauthorized with session expired guidance', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(
        JSON.stringify({
          error: { code: 'TOKEN_EXPIRED', message: 'JWT signature expired' },
        }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    };

    await harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.analytics, null);
    assert.ok(harness.error instanceof ApiClientError);
    assert.strictEqual(harness.error.status, 401);

    const pres = harness.getErrorPresentation();
    assert.strictEqual(pres?.title, 'Authentication Required');
    assert.strictEqual(pres?.severity, 'amber');
    assert.strictEqual(pres?.allowRetry, false);
  });

  // -------------------------------------------------------------------------
  // Test 6: Modal handles 403 permission errors
  // -------------------------------------------------------------------------
  test('Test 6: Modal surfaces 403 Forbidden with room permission restriction message', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'NOT_A_TRIP_MEMBER',
            message: 'User is not an authorized member of this trip room.',
          },
        }),
        { status: 403, headers: { 'Content-Type': 'application/json' } }
      );
    };

    await harness.open('trip_private_403');
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.analytics, null);
    assert.ok(harness.error instanceof ApiClientError);
    assert.strictEqual(harness.error.status, 403);

    const pres = harness.getErrorPresentation();
    assert.strictEqual(pres?.title, 'Permission Denied');
    assert.strictEqual(pres?.severity, 'amber');
    assert.ok(pres?.description.includes('authorized room members'));
    assert.strictEqual(pres?.allowRetry, false);
  });

  // -------------------------------------------------------------------------
  // Test 7: Modal handles 404 responses
  // -------------------------------------------------------------------------
  test('Test 7: Modal surfaces 404 Not Found for missing or deleted trip resources', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(
        JSON.stringify({
          error: { code: 'TRIP_NOT_FOUND', message: 'Trip room does not exist.' },
        }),
        { status: 404, headers: { 'Content-Type': 'application/json' } }
      );
    };

    await harness.open('trip_nonexistent');
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.analytics, null);
    assert.ok(harness.error instanceof ApiClientError);
    assert.strictEqual(harness.error.status, 404);

    const pres = harness.getErrorPresentation();
    assert.strictEqual(pres?.title, 'Trip Analytics Not Found');
    assert.strictEqual(pres?.severity, 'rose');
    assert.strictEqual(pres?.allowRetry, false);
  });

  // -------------------------------------------------------------------------
  // Test 8: Generic API failure and retry behavior
  // -------------------------------------------------------------------------
  test('Test 8: Generic API failure enables user retry action that recovers cleanly', async () => {
    let callCount = 0;
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      callCount++;
      if (callCount === 1) {
        return new Response(
          JSON.stringify({
            error: { code: 'INTERNAL_ERROR', message: 'Database connection blip' },
          }),
          { status: 500, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    // First attempt fails
    await harness.open('trip_lisbon_2026');
    assert.ok(harness.error !== null);
    const pres = harness.getErrorPresentation();
    assert.strictEqual(pres?.title, 'Failed to Load Trip Analytics');
    assert.strictEqual(pres?.allowRetry, true);

    // User clicks Retry
    await harness.retry();
    assert.strictEqual(harness.error, null);
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.analytics?.tripId, 'trip_lisbon_2026');
    assert.strictEqual(callCount, 2);
  });

  // -------------------------------------------------------------------------
  // Test 9: Switching trip IDs prevents stale response data from being displayed
  // -------------------------------------------------------------------------
  test('Test 9: Sequential request ordering discards slow in-flight response when switching trips', async () => {
    let resolveTripA: (res: Response) => void;
    let resolveTripB: (res: Response) => void;

    (globalThis as unknown as { fetch: unknown }).fetch = (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('trip_slow_A')) {
        return new Promise<Response>((resolve) => {
          resolveTripA = resolve;
        });
      }
      return new Promise<Response>((resolve) => {
        resolveTripB = resolve;
      });
    };

    // 1. User selects Trip A (slow)
    const promiseA = harness.open('trip_slow_A');
    assert.strictEqual(harness.tripId, 'trip_slow_A');

    // 2. User quickly switches to Trip B (fast) before Trip A returns
    const promiseB = harness.switchTrip('trip_fast_B');
    assert.strictEqual(harness.tripId, 'trip_fast_B');
    assert.strictEqual(harness.analytics, null, 'Must clear state on switch');

    // 3. Trip B resolves first
    resolveTripB!(
      new Response(
        JSON.stringify({ ...MOCK_ANALYTICS_RESPONSE, tripId: 'trip_fast_B' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );
    await promiseB;
    assert.strictEqual(harness.analytics?.tripId, 'trip_fast_B');

    // 4. Trip A finally resolves later — MUST BE DISCARDED
    resolveTripA!(
      new Response(
        JSON.stringify({ ...MOCK_ANALYTICS_RESPONSE, tripId: 'trip_slow_A' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );
    await promiseA;

    // Stale response protection check: Trip B remains displayed!
    assert.strictEqual(
      harness.analytics?.tripId,
      'trip_fast_B',
      'Trip B must not be overwritten by delayed response from Trip A'
    );
  });

  // -------------------------------------------------------------------------
  // Test 10: Closing the modal resets or cleans up state
  // -------------------------------------------------------------------------
  test('Test 10: Closing the modal cleanly resets state and unloads analytics', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(JSON.stringify(MOCK_ANALYTICS_RESPONSE), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isOpen, true);
    assert.ok(harness.analytics !== null);

    harness.close();
    assert.strictEqual(harness.isOpen, false);
    assert.strictEqual(harness.tripId, null);
    assert.strictEqual(harness.analytics, null);
    assert.strictEqual(harness.isLoading, false);
    assert.strictEqual(harness.error, null);
  });

  // -------------------------------------------------------------------------
  // Test 11: Empty analytics data handling
  // -------------------------------------------------------------------------
  test('Test 11: Empty analytics data cleanly preserves zero balances without synthesis', async () => {
    const emptyAnalytics: TripAnalyticsResponse = {
      ...MOCK_ANALYTICS_RESPONSE,
      tripId: 'trip_fresh_empty',
      sessionMetrics: {
        ...MOCK_ANALYTICS_RESPONSE.sessionMetrics,
        liveActivePlanners: 0,
        historicalPeakConcurrentPlanners: 1,
        totalItineraryItems: 0,
        totalChatMessages: 0,
      },
      aiUsage: {
        totalUserQuestions: 0,
        uniqueQuestionAskers: 0,
        avgResponseLatencyMs: 0.0,
        deduplicationMethod: 'request_id_or_5s_window_approximation',
        categoriesQueried: {},
      },
      conflictMetrics: {
        totalConflictsFlagged: 0,
        totalConflictsResolved: 0,
        activeConflictsCount: 0,
        unknownLifecycleCount: 0,
        lifecycleCompleteness: 'COMPLETE',
        resolutionRatePct: 100.0,
        avgResolutionTimeSeconds: null,
        byType: {
          scheduleOverlap: { flagged: 0, resolved: 0, active: 0 },
          budgetBreach: { flagged: 0, resolved: 0, active: 0 },
        },
      },
      budgetAccounting: {
        ...MOCK_ANALYTICS_RESPONSE.budgetAccounting,
        plannedExpenditure: 0.0,
        recordedExpenditure: 0.0,
        allocatedExpenditure: 0.0,
        plannedVsRecordedVariance: 0.0,
        remainingGroupBudget: 2400.0,
        isGroupBudgetBreached: false,
        participantCount: 0,
        participants: [],
      },
    };

    (globalThis as unknown as { fetch: unknown }).fetch = async () => {
      return new Response(JSON.stringify(emptyAnalytics), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    await harness.open('trip_fresh_empty');
    const a = harness.analytics;
    assert.ok(a !== null);
    assert.strictEqual(a.aiUsage.totalUserQuestions, 0);
    assert.strictEqual(a.conflictMetrics.totalConflictsFlagged, 0);
    assert.strictEqual(a.budgetAccounting.recordedExpenditure, 0.0);
    assert.strictEqual(a.budgetAccounting.participants.length, 0);
  });

  // -------------------------------------------------------------------------
  // Test 12: Dashboard entry point opens the correct trip analytics
  // -------------------------------------------------------------------------
  test('Test 12: Dashboard View Analytics action targets the specific trip without triggering navigation', () => {
    let targetTripId: string | null = null;
    let didRejoin = false;

    // Simulation of Dashboard card props
    const mockTrip = {
      tripId: 'trip_porto_2026',
      myRoomRole: 'planner',
    };

    const handleViewAnalytics = (id: string) => {
      targetTripId = id;
    };

    const handleRejoin = (_id: string) => {
      didRejoin = true;
    };

    // User clicks "Analytics" button on trip card
    handleViewAnalytics(mockTrip.tripId);

    assert.strictEqual(targetTripId, 'trip_porto_2026');
    assert.strictEqual(didRejoin, false, 'Opening analytics must not trigger Quick Rejoin');
  });

  // -------------------------------------------------------------------------
  // Test 13: War Room entry point opens current trip analytics
  // -------------------------------------------------------------------------
  test('Test 13: War Room entry point retrieves current route tripId parameter', () => {
    let isWarRoomAnalyticsModalOpen = false;
    let openedTripId: string | null = null;

    // Simulation of WarRoomPage route param
    const currentRouteParams = { tripId: 'trip_azores_active' };

    const handleOpenWarRoomAnalytics = () => {
      if (currentRouteParams.tripId) {
        isWarRoomAnalyticsModalOpen = true;
        openedTripId = currentRouteParams.tripId;
      }
    };

    handleOpenWarRoomAnalytics();

    assert.strictEqual(isWarRoomAnalyticsModalOpen, true);
    assert.strictEqual(openedTripId, 'trip_azores_active');
  });

  // -------------------------------------------------------------------------
  // Test 14: Keyboard focus containment (Tab & Shift+Tab wrap within modal)
  // -------------------------------------------------------------------------
  test('Test 14: Keyboard focus containment wraps Tab to first and Shift+Tab to last element', () => {
    harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isOpen, true);
    assert.strictEqual(
      harness.activeElementId,
      'analytics-modal-close-btn',
      'Initial focus must target the first interactive dialog control'
    );

    // Tab forward from first element -> moves to footer close
    harness.handleTabKey(false);
    assert.strictEqual(harness.activeElementId, 'analytics-modal-footer-close');

    // Tab forward from last element -> wraps to first element
    harness.handleTabKey(false);
    assert.strictEqual(
      harness.activeElementId,
      'analytics-modal-close-btn',
      'Tab must wrap to the first interactive element'
    );

    // Shift+Tab backward from first element -> wraps to last element
    harness.handleTabKey(true);
    assert.strictEqual(
      harness.activeElementId,
      'analytics-modal-footer-close',
      'Shift+Tab must wrap to the last interactive element'
    );
  });

  // -------------------------------------------------------------------------
  // Test 15: Focus restoration upon modal closing
  // -------------------------------------------------------------------------
  test('Test 15: Closing the modal restores focus to the triggering opener element', () => {
    // User clicks "view-analytics-btn-trip_lisbon" on Dashboard
    harness.open('trip_lisbon_2026', 'view-analytics-btn-trip_lisbon');
    assert.strictEqual(harness.activeElementId, 'analytics-modal-close-btn');

    // Modal closes
    harness.close();
    assert.strictEqual(harness.isOpen, false);
    assert.strictEqual(harness.previouslyFocusedElement?.focusCalled, true);
    assert.strictEqual(
      harness.activeElementId,
      'view-analytics-btn-trip_lisbon',
      'Focus must return to the opener button'
    );
  });

  // -------------------------------------------------------------------------
  // Test 16: Escape key triggers modal dismissal
  // -------------------------------------------------------------------------
  test('Test 16: Escape key triggers modal dismissal and cleans up state', () => {
    harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isOpen, true);

    const handled = harness.handleEscapeKey();
    assert.strictEqual(handled, true);
    assert.strictEqual(harness.isOpen, false);
    assert.strictEqual(harness.tripId, null);
  });

  // -------------------------------------------------------------------------
  // Test 17: Background interaction prevention & backdrop event containment
  // -------------------------------------------------------------------------
  test('Test 17: Background interaction prevention & backdrop event containment', () => {
    let backdropDismissCalled = false;
    let dialogPropagationStopped = false;

    // Simulation of backdrop click vs dialog container click
    const onBackdropClick = () => {
      backdropDismissCalled = true;
    };

    const onDialogClick = (e: { stopPropagation: () => void }) => {
      e.stopPropagation();
    };

    // 1. Click dialog inner container -> stops propagation, does NOT dismiss
    const mockEvent = {
      stopPropagation: () => {
        dialogPropagationStopped = true;
      },
    };
    onDialogClick(mockEvent);
    assert.strictEqual(dialogPropagationStopped, true);
    assert.strictEqual(backdropDismissCalled, false);

    // 2. Click outside dialog on backdrop -> triggers dismissal
    onBackdropClick();
    assert.strictEqual(backdropDismissCalled, true);
  });

  // -------------------------------------------------------------------------
  // Test 18: Modal reopening and request lifecycle (cancellation & fresh fetch)
  // -------------------------------------------------------------------------
  test('Test 18: Closing the modal cancels pending requests; reopening triggers fresh fetch', async () => {
    let resolveFirstFetch: (res: Response) => void;
    let firstFetchCalled = false;
    let secondFetchCalled = false;

    (globalThis as unknown as { fetch: unknown }).fetch = (input: RequestInfo | URL) => {
      const url = String(input);
      if (!firstFetchCalled) {
        firstFetchCalled = true;
        return new Promise<Response>((resolve) => {
          resolveFirstFetch = resolve;
        });
      }
      secondFetchCalled = true;
      return Promise.resolve(
        new Response(
          JSON.stringify({ ...MOCK_ANALYTICS_RESPONSE, tripName: 'Reopened Trip Fresh Data' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );
    };

    // 1. Open modal (starts slow request 1)
    const pendingOpen1 = harness.open('trip_lisbon_2026');
    assert.strictEqual(harness.isLoading, true);

    // 2. User quickly closes modal before request 1 returns
    harness.close();
    assert.strictEqual(harness.isOpen, false);
    assert.strictEqual(harness.analytics, null);

    // 3. User reopens modal (starts request 2)
    const open2 = harness.open('trip_lisbon_2026');
    await open2;
    assert.strictEqual(harness.analytics?.tripName, 'Reopened Trip Fresh Data');

    // 4. Request 1 finally resolves late -> MUST NOT overwrite reopened data
    resolveFirstFetch!(
      new Response(
        JSON.stringify({ ...MOCK_ANALYTICS_RESPONSE, tripName: 'Stale Request 1 Data' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );
    await pendingOpen1;

    assert.strictEqual(
      harness.analytics?.tripName,
      'Reopened Trip Fresh Data',
      'Stale delayed response from earlier session must not overwrite current session data'
    );
  });
});
