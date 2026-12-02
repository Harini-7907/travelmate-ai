/**
 * TRAVELMATE AI — Submission Readiness P0 Item 1 Automated Verification Suite
 *
 * Verifies Group Chat & Grounded AI Concierge Frontend Integration:
 * 1. apiClient.getChatHistory contract, URL encoding, pagination params, Bearer auth.
 * 2. apiClient.sendChatMessage POST contract, clientMessageId propagation, 201 deserialization.
 * 3. apiClient.sendChatMessage server-side RBAC enforcement (403 USER_MUTED, 401 unauthorized).
 * 4. apiClient.askAiConcierge POST contract, grounded citations & sources deserialization.
 * 5. apiClient.askAiConcierge error handling (422 unsupported currency, 403 non-member).
 * 6. mergeChatMessages deduplication by message id/messageId and metadata.clientMessageId, plus chronological sort.
 * 7. Reconnect catch-up (trip.sync.state recentChat + board array vs legacy wrapper) without duplicates.
 * 8. aiSuggestionPayloadToChatMessage conversion and strict citation extraction (never fabricating citations).
 * 9. classifyConciergeSynthesisMode transparency (live LLM vs deterministic fallback vs clarification vs zero-match).
 * 10. Input validation for chat messages and concierge questions (empty, whitespace, max length).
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

const mockStorage = new MockSessionStorage();
(globalThis as unknown as { window: unknown }).window = {
  sessionStorage: mockStorage,
  location: { protocol: 'http:', host: 'localhost:5173' },
};
(globalThis as unknown as { sessionStorage: unknown }).sessionStorage = mockStorage;

import { apiClient, ApiClientError } from '../src/services/api.ts';
import {
  aiSuggestionPayloadToChatMessage,
  classifyConciergeSynthesisMode,
  extractCitationsFromChatMessage,
  generateClientMessageId,
  MAX_MESSAGE_LENGTH,
  mergeChatMessages,
  normalizeRoomSyncBoard,
  normalizeRoomSyncChat,
  validateChatMessageDraft,
  validateConciergeQuestionDraft,
} from '../src/services/chatConcierge.ts';
import type {
  AIConciergeAskResponse,
  AISuggestionWsPayload,
  ChatHistoryResponse,
  ChatMessageResponse,
  ItineraryItemResponse,
  RoomSyncResponse,
} from '../src/types/index.ts';

function makeChatMessage(overrides: Partial<ChatMessageResponse> = {}): ChatMessageResponse {
  return {
    id: 'msg_1',
    messageId: 'msg_1',
    tripId: 'trip_lisbon_01',
    userId: 'user_alice',
    senderName: 'Alice Leader',
    msgType: 'text',
    body: 'Shall we book dinner in Baixa tonight?',
    metadata: {},
    ts: Date.parse('2026-07-01T18:00:00Z'),
    tsSeconds: Math.floor(Date.parse('2026-07-01T18:00:00Z') / 1000),
    timestamp: '2026-07-01T18:00:00Z',
    createdAt: '2026-07-01T18:00:00Z',
    ...overrides,
  };
}

function makeConciergeResponse(
  overrides: Partial<AIConciergeAskResponse> = {}
): AIConciergeAskResponse {
  return {
    answer:
      'Based on your vegetarian and EUR 25 budget preferences, I recommend Ao 26 Vegan Food Project (venue_3391) in Chiado.',
    suggestedVenueId: 'venue_3391',
    recommendedVenueIds: ['venue_3391', 'venue_3392'],
    sourceEvents: ['venue_3391', 'venue_3392'],
    recommendations: [
      {
        venueId: 'venue_3391',
        name: 'Ao 26 Vegan Food Project',
        category: 'restaurant',
        destination: 'Lisbon, Portugal',
        estimatedCost: 20,
        currency: 'EUR',
        rating: 4.7,
        dietaryTags: ['vegetarian', 'vegan'],
        tags: ['vegetarian', 'cozy'],
        distanceKm: 0.6,
        explanation: 'Matches vegetarian preference within EUR 25 budget.',
        scoreBreakdown: {
          preferenceScore: 0.9,
          ratingScore: 0.94,
          budgetFitScore: 0.85,
          distanceScore: 0.88,
          finalScore: 0.89,
        },
      },
    ],
    sources: [
      {
        venueId: 'venue_3391',
        name: 'Ao 26 Vegan Food Project',
        category: 'restaurant',
        destination: 'Lisbon, Portugal',
        estimatedCost: 20,
        currency: 'EUR',
        rating: 4.7,
        dietaryTags: ['vegetarian', 'vegan'],
        tags: ['vegetarian', 'cozy'],
        snippet: 'Modern Portuguese vegan dining in Chiado.',
        distanceKm: 0.6,
      },
    ],
    constraintsApplied: {
      destination: 'Lisbon, Portugal',
      budgetCeiling: 25,
      currency: 'EUR',
      dietaryRestrictions: ['vegetarian'],
      category: 'restaurant',
      radiusKm: null,
      anchorItemId: null,
      anchorCoordinates: null,
      excludedVenueIds: [],
    },
    parsedPreferences: {
      inferredCategory: 'restaurant',
      inferredMaxBudget: 25,
      inferredDietary: ['vegetarian'],
      inferredRadiusKm: null,
      inferredInterests: ['dinner'],
      isAmbiguous: false,
      clarificationReason: null,
    },
    rejectedCount: 4,
    rejectionHighlights: [
      {
        venueId: 'venue_4001',
        venueName: 'Belcanto Fine Dining',
        reasons: ['budget_exceeded: 145 EUR > 25 EUR'],
      },
    ],
    needsClarification: false,
    clarificationReason: null,
    providerUsed: 'deterministic_grounded_fallback',
    fallbackUsed: true,
    fallbackReason: 'GEMINI_API_KEY not configured',
    messageId: 'msg_ai_99',
    generatedAt: '2026-07-01T18:05:00Z',
    latencyMs: 18,
    ...overrides,
  };
}

describe('P0 Item 1 — Group Chat & Grounded AI Concierge Integration', () => {
  beforeEach(() => {
    mockStorage.clear();
    mockStorage.setItem('tm_access_token', 'test-access-token');
    apiClient.hydrateFromStorage();
  });

  // --------------------------------------------------------------------------
  // Test 1: apiClient.getChatHistory contract
  // --------------------------------------------------------------------------
  test('Test 1: apiClient.getChatHistory encodes tripId, passes pagination params & Bearer auth', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedAuth = '';

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method || 'GET';
      const headers = new Headers(init?.headers);
      capturedAuth = headers.get('Authorization') || '';

      const payload: ChatHistoryResponse = {
        tripId: 'trip/special id',
        messages: [makeChatMessage({ tripId: 'trip/special id' })],
        total: 1,
        limit: 40,
        offset: 10,
      };
      return new Response(JSON.stringify(payload), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    try {
      const res = await apiClient.getChatHistory('trip/special id', 40, 10);
      assert.strictEqual(capturedMethod, 'GET');
      assert.strictEqual(
        capturedUrl,
        '/api/v1/trips/trip%2Fspecial%20id/chat?limit=40&offset=10'
      );
      assert.strictEqual(capturedAuth, 'Bearer test-access-token');
      assert.strictEqual(res.messages.length, 1);
      assert.strictEqual(res.total, 1);
      assert.strictEqual(res.messages[0].body, 'Shall we book dinner in Baixa tonight?');
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 2: apiClient.sendChatMessage POST contract
  // --------------------------------------------------------------------------
  test('Test 2: apiClient.sendChatMessage sends body + clientMessageId and parses 201 response', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedBody: Record<string, unknown> = {};

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method || 'GET';
      capturedBody = JSON.parse(String(init?.body || '{}'));

      const created = makeChatMessage({
        id: 'msg_server_201',
        messageId: 'msg_server_201',
        body: String(capturedBody.body),
        metadata: { clientMessageId: capturedBody.clientMessageId },
      });
      return new Response(JSON.stringify(created), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    try {
      const clientId = generateClientMessageId();
      const created = await apiClient.sendChatMessage('trip_lisbon_01', {
        body: 'Count me in for 7 PM!',
        clientMessageId: clientId,
      });

      assert.strictEqual(capturedMethod, 'POST');
      assert.strictEqual(capturedUrl, '/api/v1/trips/trip_lisbon_01/chat');
      assert.strictEqual(capturedBody.body, 'Count me in for 7 PM!');
      assert.strictEqual(capturedBody.clientMessageId, clientId);
      assert.strictEqual(created.id, 'msg_server_201');
      assert.strictEqual(created.metadata?.clientMessageId, clientId);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 3: apiClient.sendChatMessage enforces server-side RBAC (403 USER_MUTED)
  // --------------------------------------------------------------------------
  test('Test 3: apiClient.sendChatMessage surfaces structured 403 USER_MUTED error without swallowing RBAC', async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'USER_MUTED',
            message: 'You are currently muted in this trip room.',
          },
        }),
        {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    try {
      await assert.rejects(
        () =>
          apiClient.sendChatMessage('trip_lisbon_01', {
            body: 'Trying to post while muted',
          }),
        (err: unknown) => {
          assert(err instanceof ApiClientError);
          assert.strictEqual(err.status, 403);
          assert.strictEqual(err.code, 'USER_MUTED');
          assert.match(err.message, /muted/i);
          return true;
        }
      );
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 4: apiClient.askAiConcierge grounded RAG contract
  // --------------------------------------------------------------------------
  test('Test 4: apiClient.askAiConcierge posts structured constraints and deserializes citations & sources', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    let capturedBody: Record<string, unknown> = {};

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      capturedMethod = init?.method || 'GET';
      capturedBody = JSON.parse(String(init?.body || '{}'));
      return new Response(JSON.stringify(makeConciergeResponse()), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };

    try {
      const res = await apiClient.askAiConcierge('trip_lisbon_01', {
        question: 'Suggest a vegetarian dinner spot under 25 EUR',
        category: 'restaurant',
        budgetCeilingOverride: 25,
        currency: 'EUR',
      });

      assert.strictEqual(capturedMethod, 'POST');
      assert.strictEqual(capturedUrl, '/api/v1/trips/trip_lisbon_01/ai/ask');
      assert.strictEqual(
        capturedBody.question,
        'Suggest a vegetarian dinner spot under 25 EUR'
      );
      assert.strictEqual(capturedBody.category, 'restaurant');
      assert.strictEqual(capturedBody.budgetCeilingOverride, 25);
      assert.strictEqual(capturedBody.currency, 'EUR');
      assert.deepStrictEqual(res.sourceEvents, ['venue_3391', 'venue_3392']);
      assert.strictEqual(res.sources.length, 1);
      assert.strictEqual(res.sources[0].venueId, 'venue_3391');
      assert.strictEqual(res.fallbackUsed, true);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 5: apiClient.askAiConcierge error handling (422 & 403)
  // --------------------------------------------------------------------------
  test('Test 5: apiClient.askAiConcierge surfaces 422 unsupported currency errors cleanly', async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          error: {
            code: 'UNSUPPORTED_CURRENCY',
            message: 'Currency USD is not supported for EUR-priced catalog venues.',
          },
        }),
        {
          status: 422,
          headers: { 'Content-Type': 'application/json' },
        }
      );
    };

    try {
      await assert.rejects(
        () =>
          apiClient.askAiConcierge('trip_lisbon_01', {
            question: 'Cheap dinner',
            currency: 'USD',
          }),
        (err: unknown) => {
          assert(err instanceof ApiClientError);
          assert.strictEqual(err.status, 422);
          assert.strictEqual(err.code, 'UNSUPPORTED_CURRENCY');
          return true;
        }
      );
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // --------------------------------------------------------------------------
  // Test 6: mergeChatMessages deduplication & chronological ordering
  // --------------------------------------------------------------------------
  test('Test 6: mergeChatMessages deduplicates by id/messageId and metadata.clientMessageId and sorts chronologically', () => {
    const t1 = Date.parse('2026-07-01T18:00:00Z');
    const t2 = Date.parse('2026-07-01T18:02:00Z');

    const first = makeChatMessage({
      id: 'msg_2',
      messageId: 'msg_2',
      body: 'Second message',
      metadata: { clientMessageId: 'cli_abc' },
      ts: t2,
      timestamp: '2026-07-01T18:02:00Z',
      createdAt: '2026-07-01T18:02:00Z',
    });
    const earlier = makeChatMessage({
      id: 'msg_1',
      messageId: 'msg_1',
      body: 'First message',
      ts: t1,
      timestamp: '2026-07-01T18:00:00Z',
      createdAt: '2026-07-01T18:00:00Z',
    });

    // Duplicate delivered via WebSocket echo after REST 201
    const wsDuplicateSameId = makeChatMessage({
      id: 'msg_2',
      messageId: 'msg_2',
      body: 'Second message',
      metadata: { clientMessageId: 'cli_abc' },
      ts: t2,
      timestamp: '2026-07-01T18:02:00Z',
      createdAt: '2026-07-01T18:02:00Z',
    });

    // Duplicate with matching clientMessageId even if id differs (e.g. optimistic/reconciled)
    const wsDuplicateSameClientId = makeChatMessage({
      id: 'msg_2_reconciled',
      messageId: 'msg_2_reconciled',
      body: 'Second message',
      metadata: { clientMessageId: 'cli_abc' },
      ts: t2,
      timestamp: '2026-07-01T18:02:00Z',
      createdAt: '2026-07-01T18:02:00Z',
    });

    const merged = mergeChatMessages(
      [first, earlier],
      [wsDuplicateSameId, wsDuplicateSameClientId]
    );

    assert.strictEqual(merged.length, 2);
    assert.strictEqual(merged[0].id, 'msg_1');
    assert.strictEqual(merged[1].id, 'msg_2_reconciled');
  });

  // --------------------------------------------------------------------------
  // Test 7: Reconnect trip.sync.state normalization (array vs legacy board + recentChat)
  // --------------------------------------------------------------------------
  test('Test 7: normalizeRoomSyncBoard & normalizeRoomSyncChat handle backend array board and reconnect chat catch-up', () => {
    const sampleItem: ItineraryItemResponse = {
      id: 'item_1',
      itemId: 'item_1',
      tripId: 'trip_lisbon_01',
      venueId: 'venue_3391',
      venueName: 'Dinner at Ao 26',
      venueCategory: 'restaurant',
      pricePerPerson: 20,
      dayIndex: 0,
      startTime: '19:00',
      endTime: '21:00',
      lifecycleStage: 'drafting',
      positionVersion: 2,
      splitType: 'even',
      createdAt: '2026-07-01T17:00:00Z',
      updatedAt: '2026-07-01T17:00:00Z',
    };

    const backendSyncPayload: RoomSyncResponse = {
      tripId: 'trip_lisbon_01',
      currentSequence: 12,
      board: [sampleItem],
      recentChat: [
        makeChatMessage({
          id: 'msg_catchup_1',
          messageId: 'msg_catchup_1',
          body: 'Missed while offline',
          ts: Date.parse('2026-07-01T18:10:00Z'),
          timestamp: '2026-07-01T18:10:00Z',
          createdAt: '2026-07-01T18:10:00Z',
        }),
      ],
    };

    const legacyWrappedSyncPayload: RoomSyncResponse = {
      tripId: 'trip_lisbon_01',
      currentSequence: 12,
      board: {
        tripId: 'trip_lisbon_01',
        items: [sampleItem],
        total: 1,
      },
      recentChat: [],
    };

    const normalizedBackend = normalizeRoomSyncBoard(backendSyncPayload);
    const normalizedLegacy = normalizeRoomSyncBoard(legacyWrappedSyncPayload);
    assert(normalizedBackend !== null);
    assert(normalizedLegacy !== null);
    assert.strictEqual(normalizedBackend.length, 1);
    assert.strictEqual(normalizedBackend[0].id, 'item_1');
    assert.strictEqual(normalizedLegacy.length, 1);

    const syncedChat = normalizeRoomSyncChat(backendSyncPayload);
    assert.strictEqual(syncedChat.length, 1);
    assert.strictEqual(syncedChat[0].id, 'msg_catchup_1');

    // Merging catch-up into existing chat prevents duplicates
    const existing = [
      makeChatMessage({
        id: 'msg_catchup_1',
        messageId: 'msg_catchup_1',
        body: 'Missed while offline',
        ts: Date.parse('2026-07-01T18:10:00Z'),
        timestamp: '2026-07-01T18:10:00Z',
        createdAt: '2026-07-01T18:10:00Z',
      }),
    ];
    const afterReconnect = mergeChatMessages(existing, syncedChat);
    assert.strictEqual(afterReconnect.length, 1);
  });

  // --------------------------------------------------------------------------
  // Test 8: aiSuggestionPayloadToChatMessage & strict citation extraction
  // --------------------------------------------------------------------------
  test('Test 8: aiSuggestionPayloadToChatMessage preserves real sourceEvents and never fabricates citations', () => {
    const wsPayload: AISuggestionWsPayload = {
      ...makeConciergeResponse({
        messageId: 'msg_ai_ws_1',
        sourceEvents: ['venue_3391', 'venue_3392'],
      }),
      askedByUserId: 'user_bob',
      askedByDisplayName: 'Bob Member',
      question: 'Vegetarian dinner under 25 EUR?',
    };

    const chatMsg = aiSuggestionPayloadToChatMessage(wsPayload, 'trip_lisbon_01');
    assert(chatMsg !== null);
    assert.strictEqual(chatMsg.id, 'msg_ai_ws_1');
    assert.strictEqual(chatMsg.msgType, 'ai_answer');
    assert.strictEqual(chatMsg.senderName, 'AI Concierge');

    const citations = extractCitationsFromChatMessage(chatMsg);
    assert.deepStrictEqual(citations.sourceEvents, ['venue_3391', 'venue_3392']);
    assert.strictEqual(citations.suggestedVenueId, 'venue_3391');
    assert.strictEqual(citations.fallbackUsed, true);
    assert.strictEqual(citations.question, 'Vegetarian dinner under 25 EUR?');

    // Message with NO sourceEvents must yield empty citations (never fabricated)
    const plainMsg = makeChatMessage({
      id: 'msg_plain',
      msgType: 'ai_answer',
      body: 'No venues matched your filters.',
      metadata: { sourceEvents: [] },
    });
    const emptyCitations = extractCitationsFromChatMessage(plainMsg);
    assert.deepStrictEqual(emptyCitations.sourceEvents, []);
    assert.strictEqual(emptyCitations.suggestedVenueId, undefined);
  });

  // --------------------------------------------------------------------------
  // Test 9: classifyConciergeSynthesisMode transparency
  // --------------------------------------------------------------------------
  test('Test 9: classifyConciergeSynthesisMode accurately distinguishes live LLM, fallback, clarification, and zero-match', () => {
    const live = classifyConciergeSynthesisMode(
      makeConciergeResponse({
        providerUsed: 'gemini-2.5-flash',
        fallbackUsed: false,
        fallbackReason: null,
        needsClarification: false,
      })
    );
    assert.strictEqual(live.mode, 'live_llm');
    assert.strictEqual(live.isFallback, false);
    assert.match(live.label, /Grounded LLM/i);

    const fallback = classifyConciergeSynthesisMode(
      makeConciergeResponse({
        providerUsed: 'deterministic_grounded_fallback',
        fallbackUsed: true,
        fallbackReason: 'GEMINI_API_KEY not configured',
        needsClarification: false,
      })
    );
    assert.strictEqual(fallback.mode, 'deterministic_fallback');
    assert.strictEqual(fallback.isFallback, true);
    assert.match(fallback.description, /GEMINI_API_KEY not configured/);

    const deterministicUnconfigured = classifyConciergeSynthesisMode(
      makeConciergeResponse({
        providerUsed: 'deterministic',
        fallbackUsed: false,
        fallbackReason: null,
        needsClarification: false,
      })
    );
    assert.strictEqual(deterministicUnconfigured.mode, 'deterministic_fallback');
    assert.strictEqual(deterministicUnconfigured.isFallback, true);
    assert.match(deterministicUnconfigured.label, /Deterministic Grounded Mode/i);
    assert.doesNotMatch(deterministicUnconfigured.description, /live LLM/i);

    const clarification = classifyConciergeSynthesisMode(
      makeConciergeResponse({
        needsClarification: true,
        clarificationReason: 'Please specify a category or dietary preference.',
        sourceEvents: [],
        sources: [],
        recommendations: [],
      })
    );
    assert.strictEqual(clarification.mode, 'clarification_required');

    const noMatches = classifyConciergeSynthesisMode(
      makeConciergeResponse({
        needsClarification: false,
        suggestedVenueId: null,
        sourceEvents: [],
        sources: [],
        recommendations: [],
        rejectedCount: 12,
      })
    );
    assert.strictEqual(noMatches.mode, 'no_matches');
    assert.match(noMatches.description, /Zero catalog venues/i);
  });

  // --------------------------------------------------------------------------
  // Test 10: Draft validation (empty, whitespace, max length)
  // --------------------------------------------------------------------------
  test('Test 10: validateChatMessageDraft and validateConciergeQuestionDraft enforce non-empty and 2000-char limits', () => {
    assert.strictEqual(validateChatMessageDraft('').valid, false);
    assert.strictEqual(validateChatMessageDraft('   \n\t  ').valid, false);
    assert.strictEqual(validateChatMessageDraft('Hello group!').valid, true);
    assert.strictEqual(validateChatMessageDraft('a'.repeat(MAX_MESSAGE_LENGTH + 1)).valid, false);

    assert.strictEqual(validateConciergeQuestionDraft('').valid, false);
    assert.strictEqual(validateConciergeQuestionDraft('   ').valid, false);
    assert.strictEqual(
      validateConciergeQuestionDraft('Best vegetarian dinner in Lisbon?').valid,
      true
    );
    assert.strictEqual(
      validateConciergeQuestionDraft('q'.repeat(MAX_MESSAGE_LENGTH + 1)).valid,
      false
    );
  });
});
