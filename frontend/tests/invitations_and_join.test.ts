/**
 * TRAVELMATE AI — Submission Readiness P0 Item 2 Automated Verification Suite
 *
 * Verifies Invite Code Display & Join-by-Code UI Integration:
 * 1. Invitation code retrieval (GET /api/v1/trips/{tripId}/invitations) for Leader (unmasked) vs non-Leader (masked).
 * 2. Primary invitation resolution & expiry countdown formatting (active, hours, days, expired, no expiry).
 * 3. Copy-code interaction via copyTextToClipboard (success, rejection fallback, empty input).
 * 4. Join form input normalization & validation (empty, whitespace, <3 chars, >64 chars, invalid charset, valid normalization).
 * 5. Successful invitation acceptance via apiClient.joinTripByCode (POST /api/v1/invitations/join).
 * 6. Invalid, expired, revoked, and inactive invitation error handling & user-friendly error mapping.
 * 7. Duplicate membership, capacity limit, locked trip, and email mismatch error handling.
 * 8. Role-based visibility (canManageInvitations strictly allows leader/admin and blocks planner/viewer/guest).
 * 9. Leader invitation management contracts (POST /trips/{tripId}/invitations regenerate & DELETE revoke + 403 non-leader guard).
 */

import assert from 'node:assert';
import { beforeEach, describe, test } from 'node:test';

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

const mockStorage = new MockSessionStorage();
(globalThis as unknown as { window: unknown }).window = {
  sessionStorage: mockStorage,
  location: { protocol: 'http:', host: 'localhost:5173' },
};
(globalThis as unknown as { sessionStorage: unknown }).sessionStorage = mockStorage;

import { apiClient, ApiClientError } from '../src/services/api.ts';
import {
  canManageInvitations,
  copyTextToClipboard,
  formatInvitationExpiry,
  getPrimaryInvitation,
  mapJoinErrorMessage,
  normalizeInviteCode,
  validateInviteCodeInput,
} from '../src/services/invitations.ts';
import type {
  InvitationListResponse,
  InvitationResponse,
  JoinTripResponse,
} from '../src/types/index.ts';

function makeInvitation(overrides: Partial<InvitationResponse> = {}): InvitationResponse {
  return {
    id: 'inv_001',
    tripId: 'trip_lisbon_01',
    code: 'AB-7Q2K',
    assignedRole: 'planner',
    status: 'pending',
    inviteeEmail: null,
    invitedByUserId: 'usr_leader',
    expiresAt: '2027-06-10T12:00:00Z',
    createdAt: '2027-06-03T12:00:00Z',
    ...overrides,
  };
}

describe('P0 Item 2 — Invite Code Display & Join-by-Code UI', () => {
  beforeEach(() => {
    mockStorage.clear();
    mockStorage.setItem('tm_access_token', 'test-access-token');
    apiClient.hydrateFromStorage();
  });

  // --------------------------------------------------------------------------
  // Test 1: Invitation code retrieval (Leader unmasked vs non-Leader masked)
  // --------------------------------------------------------------------------
  test('Test 1: apiClient.getTripInvitations encodes tripId and preserves leader unmasked & viewer masked responses', async () => {
    let capturedUrl = '';
    let capturedAuth = '';

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedAuth = new Headers(init?.headers).get('Authorization') || '';
      const payload: InvitationListResponse = {
        tripId: 'trip/lisbon 01',
        activeInviteCode: 'AB-7Q2K',
        invitations: [makeInvitation({ tripId: 'trip/lisbon 01' })],
      };
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    try {
      const leaderList = await apiClient.getTripInvitations('trip/lisbon 01');
      assert.strictEqual(
        capturedUrl,
        '/api/v1/trips/trip%2Flisbon%2001/invitations'
      );
      assert.strictEqual(capturedAuth, 'Bearer test-access-token');
      assert.strictEqual(leaderList.activeInviteCode, 'AB-7Q2K');
      assert.strictEqual(leaderList.invitations[0].code, 'AB-7Q2K');

      // Non-leader masked response
      const maskedList: InvitationListResponse = {
        tripId: 'trip_lisbon_01',
        activeInviteCode: null,
        invitations: [makeInvitation({ code: 'AB-****' })],
      };
      const primary = getPrimaryInvitation(maskedList);
      assert.strictEqual(maskedList.activeInviteCode, null);
      assert.strictEqual(primary?.code, 'AB-****');
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 2: Primary invitation resolution & expiry formatting
  // --------------------------------------------------------------------------
  test('Test 2: getPrimaryInvitation and formatInvitationExpiry accurately surface status and remaining time', () => {
    const invList: InvitationListResponse = {
      tripId: 'trip_lisbon_01',
      activeInviteCode: 'AB-NEW1',
      invitations: [
        makeInvitation({ id: 'inv_old', code: 'AB-OLD1', status: 'revoked' }),
        makeInvitation({
          id: 'inv_active',
          code: 'AB-NEW1',
          status: 'pending',
          expiresAt: '2027-06-10T12:00:00Z',
        }),
      ],
    };

    const primary = getPrimaryInvitation(invList);
    assert.strictEqual(primary?.id, 'inv_active');
    assert.strictEqual(primary?.status, 'pending');

    const nowMs = Date.parse('2027-06-08T06:00:00Z');
    const twoDaysSixHours = formatInvitationExpiry('2027-06-10T12:00:00Z', nowMs);
    assert.strictEqual(twoDaysSixHours.isExpired, false);
    assert.strictEqual(twoDaysSixHours.label, 'Expires in 2d 6h');

    const expired = formatInvitationExpiry('2027-06-07T00:00:00Z', nowMs);
    assert.strictEqual(expired.isExpired, true);
    assert.strictEqual(expired.label, 'Expired');

    const noExpiry = formatInvitationExpiry(null, nowMs);
    assert.strictEqual(noExpiry.isExpired, false);
    assert.strictEqual(noExpiry.label, 'No expiry set');
  });

  // --------------------------------------------------------------------------
  // Test 3: Copy-code interaction
  // --------------------------------------------------------------------------
  test('Test 3: copyTextToClipboard writes code to clipboard and degrades safely when unavailable', async () => {
    let copiedValue = '';
    const mockClipboard = {
      writeText: async (val: string) => {
        copiedValue = val;
      },
    };

    const ok = await copyTextToClipboard('AB-7Q2K', mockClipboard);
    assert.strictEqual(ok, true);
    assert.strictEqual(copiedValue, 'AB-7Q2K');

    // Empty code returns false without writing
    const emptyRes = await copyTextToClipboard('', mockClipboard);
    assert.strictEqual(emptyRes, false);

    // Rejected clipboard returns false cleanly (no uncaught exception)
    const failingClipboard = {
      writeText: async () => {
        throw new Error('Permission denied');
      },
    };
    const failRes = await copyTextToClipboard('AB-7Q2K', failingClipboard);
    assert.strictEqual(failRes, false);
  });

  // --------------------------------------------------------------------------
  // Test 4: Join form validation & normalization
  // --------------------------------------------------------------------------
  test('Test 4: validateInviteCodeInput trims/uppercases valid codes and rejects empty, short, long, or invalid input', () => {
    assert.strictEqual(normalizeInviteCode('  ab-7q2k  '), 'AB-7Q2K');

    assert.strictEqual(validateInviteCodeInput('').valid, false);
    assert.strictEqual(validateInviteCodeInput('   ').valid, false);
    assert.strictEqual(validateInviteCodeInput('AB').valid, false);
    assert.strictEqual(validateInviteCodeInput('A'.repeat(65)).valid, false);
    assert.strictEqual(validateInviteCodeInput('AB 7Q2K!').valid, false);

    const valid = validateInviteCodeInput(' ab-7q2k ');
    assert.strictEqual(valid.valid, true);
    assert.strictEqual(valid.normalized, 'AB-7Q2K');
    assert.strictEqual(valid.error, undefined);
  });

  // --------------------------------------------------------------------------
  // Test 5: Successful invitation acceptance
  // --------------------------------------------------------------------------
  test('Test 5: apiClient.joinTripByCode posts inviteCode to /api/v1/invitations/join and returns membership & trip', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedBody: Record<string, unknown> = {};

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method || 'GET';
      capturedBody = JSON.parse(String(init?.body || '{}'));

      const response: JoinTripResponse = {
        tripId: 'trip_lisbon_01',
        membership: {
          tripId: 'trip_lisbon_01',
          userId: 'usr_bob',
          email: 'bob@example.com',
          displayName: 'Bob Traveler',
          roomRole: 'planner',
          personalBudgetCeiling: 400,
          weightShare: 1,
          isMuted: false,
          isLeader: false,
          joinedAt: '2027-06-03T13:00:00Z',
        },
        trip: {
          id: 'trip_lisbon_01',
          tripId: 'trip_lisbon_01',
          name: 'Lisbon Spring Getaway 2027',
          destination: 'Lisbon, Portugal',
          startDate: '2027-05-01',
          endDate: '2027-05-05',
          totalBudget: 500,
          maxParticipants: 8,
          participantCount: 2,
          inviteCode: 'AB-7Q2K',
          status: 'drafting',
          isLocked: false,
          leaderUserId: 'usr_leader',
          myRoomRole: 'planner',
          finalizedAt: null,
          createdAt: '2027-05-01T10:00:00Z',
          updatedAt: '2027-05-01T10:00:00Z',
        },
      };

      return new Response(JSON.stringify(response), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    try {
      const joined = await apiClient.joinTripByCode({ inviteCode: 'AB-7Q2K' });
      assert.strictEqual(capturedMethod, 'POST');
      assert.strictEqual(capturedUrl, '/api/v1/invitations/join');
      assert.strictEqual(capturedBody.inviteCode, 'AB-7Q2K');
      assert.strictEqual(joined.tripId, 'trip_lisbon_01');
      assert.strictEqual(joined.membership.roomRole, 'planner');
      assert.strictEqual(joined.trip.participantCount, 2);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 6: Invalid, expired, revoked, and inactive invitation handling
  // --------------------------------------------------------------------------
  test('Test 6: Invalid, expired, and revoked codes map to clear actionable user errors', async () => {
    const cases = [
      { status: 404, code: 'INVALID_INVITATION_CODE', matchTitle: /Invalid Invitation Code/i },
      { status: 400, code: 'INVITATION_EXPIRED', matchTitle: /Invitation Expired/i },
      { status: 400, code: 'INVITATION_REVOKED', matchTitle: /Invitation Revoked/i },
      { status: 400, code: 'INVITATION_INACTIVE', matchTitle: /Invitation Unavailable/i },
    ];

    const originalFetch = globalThis.fetch;
    try {
      for (const tc of cases) {
        globalThis.fetch = async () =>
          new Response(
            JSON.stringify({
              error: {
                code: tc.code,
                message: `Server message for ${tc.code}`,
              },
            }),
            {
              status: tc.status,
              headers: { 'Content-Type': 'application/json' },
            }
          );

        let caught: unknown;
        try {
          await apiClient.joinTripByCode({ inviteCode: 'AB-BAD1' });
        } catch (err) {
          caught = err;
        }
        assert(caught instanceof ApiClientError);
        assert.strictEqual(caught.code, tc.code);
        const display = mapJoinErrorMessage(caught);
        assert.match(display.title, tc.matchTitle);
        assert.ok(display.message.length > 10);
      }
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 7: Duplicate membership, capacity full, locked trip, email mismatch
  // --------------------------------------------------------------------------
  test('Test 7: Duplicate membership, capacity limit, locked trip, and email mismatch map accurately', () => {
    const dup = mapJoinErrorMessage(
      new ApiClientError('Already a participant.', 409, 'DUPLICATE_TRIP_MEMBERSHIP')
    );
    assert.strictEqual(dup.title, 'Already a Member');
    assert.match(dup.message, /already a participant/i);

    const full = mapJoinErrorMessage(
      new ApiClientError('Trip Room is full.', 409, 'PARTICIPANT_LIMIT_REACHED')
    );
    assert.strictEqual(full.title, 'Trip Room Full');

    const locked = mapJoinErrorMessage(
      new ApiClientError('Locked.', 409, 'TRIP_CLOSED_OR_LOCKED')
    );
    assert.strictEqual(locked.title, 'Trip Room Locked');

    const mismatch = mapJoinErrorMessage(
      new ApiClientError('Email mismatch.', 403, 'INVITATION_EMAIL_MISMATCH')
    );
    assert.strictEqual(mismatch.title, 'Email Mismatch');
  });

  // --------------------------------------------------------------------------
  // Test 8: Role-based visibility (RBAC)
  // --------------------------------------------------------------------------
  test('Test 8: canManageInvitations grants management strictly to leaders and admins', () => {
    assert.strictEqual(canManageInvitations('leader', false), true);
    assert.strictEqual(canManageInvitations('admin', false), true);
    assert.strictEqual(canManageInvitations('LEADER', false), true);
    assert.strictEqual(canManageInvitations('planner', true), true);

    assert.strictEqual(canManageInvitations('planner', false), false);
    assert.strictEqual(canManageInvitations('viewer', false), false);
    assert.strictEqual(canManageInvitations(null, false), false);
    assert.strictEqual(canManageInvitations(undefined, undefined), false);
  });

  // --------------------------------------------------------------------------
  // Test 9: Leader invitation regeneration, revocation, and 403 RBAC rejection
  // --------------------------------------------------------------------------
  test('Test 9: createOrRegenerateInvitation and revokeInvitation honor REST endpoints and surface 403 RBAC errors', async () => {
    const calls: Array<{ method: string; url: string; body?: Record<string, unknown> }> = [];
    const originalFetch = globalThis.fetch;

    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      const method = init?.method || 'GET';
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });

      if (method === 'POST') {
        return new Response(
          JSON.stringify(
            makeInvitation({
              id: 'inv_new',
              code: 'AB-9Z4M',
              assignedRole: 'viewer',
            })
          ),
          { status: 201, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (method === 'DELETE') {
        return new Response(
          JSON.stringify(makeInvitation({ id: 'inv_new', status: 'revoked' })),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response('{}', { status: 200 });
    };

    try {
      const created = await apiClient.createOrRegenerateInvitation('trip_lisbon_01', {
        assignedRole: 'viewer',
        expiresInHours: 48,
        regenerate: true,
      });
      assert.strictEqual(created.code, 'AB-9Z4M');
      assert.strictEqual(created.assignedRole, 'viewer');

      const revoked = await apiClient.revokeInvitation('trip_lisbon_01', 'inv_new');
      assert.strictEqual(revoked.status, 'revoked');

      assert.strictEqual(calls[0].method, 'POST');
      assert.strictEqual(calls[0].url, '/api/v1/trips/trip_lisbon_01/invitations');
      assert.strictEqual(calls[0].body?.assignedRole, 'viewer');
      assert.strictEqual(calls[0].body?.regenerate, true);

      assert.strictEqual(calls[1].method, 'DELETE');
      assert.strictEqual(
        calls[1].url,
        '/api/v1/trips/trip_lisbon_01/invitations/inv_new'
      );

      // Non-leader 403 Forbidden
      globalThis.fetch = async () =>
        new Response(
          JSON.stringify({
            error: {
              code: 'INSUFFICIENT_ROOM_ROLE',
              message: 'Trip Leader role is required to manage invitations.',
            },
          }),
          { status: 403, headers: { 'Content-Type': 'application/json' } }
        );

      await assert.rejects(
        () => apiClient.createOrRegenerateInvitation('trip_lisbon_01', { regenerate: true }),
        (err: unknown) => {
          assert(err instanceof ApiClientError);
          assert.strictEqual(err.status, 403);
          assert.strictEqual(err.code, 'INSUFFICIENT_ROOM_ROLE');
          return true;
        }
      );
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
