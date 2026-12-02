/**
 * TRAVELMATE AI — Pure Domain Helpers for Group Chat & Grounded AI Concierge
 *
 * Designed for deterministic state merging, duplicate message prevention,
 * reconnect sync normalization, strict citation extraction, and transparent
 * synthesis/fallback status classification (zero fabricated citations or mocks).
 */

import type {
  AIConciergeAskResponse,
  AISuggestionWsPayload,
  ChatMessageResponse,
  ItineraryItemResponse,
  RoomSyncResponse,
} from '../types';

export const MAX_MESSAGE_LENGTH = 2000;

export interface ValidationResult {
  valid: boolean;
  trimmed: string;
  error?: string;
}

export interface ConciergeSynthesisModeInfo {
  mode: 'live_llm' | 'deterministic_fallback' | 'clarification_required' | 'no_matches';
  label: string;
  description: string;
  isFallback: boolean;
}

export interface ExtractedChatCitations {
  sourceEvents: string[];
  suggestedVenueId?: string;
  providerUsed?: string;
  fallbackUsed: boolean;
  fallbackReason?: string;
  question?: string;
}

/**
 * Validate a chat message draft against backend ChatMessageCreateRequest constraints (1..2000 chars).
 */
export function validateChatMessageDraft(rawBody: string): ValidationResult {
  const trimmed = rawBody.trim();
  if (!trimmed) {
    return {
      valid: false,
      trimmed: '',
      error: 'Message cannot be empty.',
    };
  }
  if (trimmed.length > MAX_MESSAGE_LENGTH) {
    return {
      valid: false,
      trimmed,
      error: `Message cannot exceed ${MAX_MESSAGE_LENGTH} characters.`,
    };
  }
  return { valid: true, trimmed };
}

/**
 * Validate an AI Concierge question draft against backend AIConciergeAskRequest constraints (1..2000 chars).
 */
export function validateConciergeQuestionDraft(rawQuestion: string): ValidationResult {
  const trimmed = rawQuestion.trim();
  if (!trimmed) {
    return {
      valid: false,
      trimmed: '',
      error: 'Please enter a question for the AI Concierge.',
    };
  }
  if (trimmed.length > MAX_MESSAGE_LENGTH) {
    return {
      valid: false,
      trimmed,
      error: `Question cannot exceed ${MAX_MESSAGE_LENGTH} characters.`,
    };
  }
  return { valid: true, trimmed };
}

/**
 * Generate a unique client-side message identifier for idempotent server & client deduplication.
 */
export function generateClientMessageId(): string {
  const rand = Math.random().toString(36).slice(2, 10);
  return `cmsg_${Date.now()}_${rand}`;
}

/**
 * Resolve canonical deduplication key for a ChatMessageResponse.
 */
function getMessagePrimaryId(msg: ChatMessageResponse): string {
  return msg.id || msg.messageId;
}

function getClientMessageId(msg: ChatMessageResponse): string | undefined {
  const raw = msg.metadata?.clientMessageId;
  return typeof raw === 'string' && raw.trim() ? raw.trim() : undefined;
}

/**
 * Deterministically merge and deduplicate chat messages from REST history, REST POST response,
 * live WebSocket `trip.chat.message` / `trip.ai.suggestion` events, and reconnect `recentChat` snapshots.
 *
 * Guarantees:
 * - Zero duplicate messages by `id` / `messageId` or `metadata.clientMessageId`.
 * - Chronological ascending order (`ts` ASC, then `createdAt` ASC, then `id` ASC).
 */
export function mergeChatMessages(
  existing: readonly ChatMessageResponse[],
  incoming: readonly ChatMessageResponse[]
): ChatMessageResponse[] {
  const byId = new Map<string, ChatMessageResponse>();
  const clientMsgIdToPrimary = new Map<string, string>();

  const upsert = (msg: ChatMessageResponse) => {
    if (!msg) return;
    const primaryId = getMessagePrimaryId(msg);
    if (!primaryId) return;

    const clientMsgId = getClientMessageId(msg);
    if (clientMsgId && clientMsgIdToPrimary.has(clientMsgId)) {
      const existingPrimary = clientMsgIdToPrimary.get(clientMsgId)!;
      byId.set(existingPrimary, { ...byId.get(existingPrimary)!, ...msg });
      return;
    }

    const prev = byId.get(primaryId);
    byId.set(primaryId, prev ? { ...prev, ...msg } : msg);
    if (clientMsgId) {
      clientMsgIdToPrimary.set(clientMsgId, primaryId);
    }
  };

  for (const m of existing) upsert(m);
  for (const m of incoming) upsert(m);

  return Array.from(byId.values()).sort((a, b) => {
    if (a.ts !== b.ts) return a.ts - b.ts;
    const timeA = a.createdAt || a.timestamp || '';
    const timeB = b.createdAt || b.timestamp || '';
    if (timeA !== timeB) return timeA.localeCompare(timeB);
    return getMessagePrimaryId(a).localeCompare(getMessagePrimaryId(b));
  });
}

/**
 * Convert a live WebSocket `trip.ai.suggestion` payload into a ChatMessageResponse
 * so AI answers triggered by any room participant appear in the shared chat timeline
 * without duplicating the persisted `chat_messages` row (matched by `messageId`).
 */
export function aiSuggestionPayloadToChatMessage(
  payload: AISuggestionWsPayload,
  tripId: string
): ChatMessageResponse | null {
  if (!payload || typeof payload.answer !== 'string' || !payload.answer.trim()) {
    return null;
  }
  const msgId = payload.messageId || `ai_${payload.generatedAt || Date.now()}`;
  const generatedIso = payload.generatedAt || new Date().toISOString();
  const parsedMs = Date.parse(generatedIso);
  const tsMs = Number.isFinite(parsedMs) ? parsedMs : Date.now();

  return {
    id: msgId,
    messageId: msgId,
    tripId,
    userId: payload.askedByUserId ?? null,
    senderName: 'AI Concierge',
    msgType: 'ai_answer',
    body: payload.answer,
    metadata: {
      question: payload.question,
      askedByDisplayName: payload.askedByDisplayName,
      suggestedVenueId: payload.suggestedVenueId ?? null,
      recommendedVenueIds: payload.recommendedVenueIds || [],
      sourceEvents: payload.sourceEvents || [],
      constraintsApplied: payload.constraintsApplied,
      rejectedCount: payload.rejectedCount ?? 0,
      providerUsed: payload.providerUsed,
      fallbackUsed: Boolean(payload.fallbackUsed),
      fallbackReason: payload.fallbackReason ?? null,
      needsClarification: Boolean(payload.needsClarification),
      latencyMs: payload.latencyMs,
    },
    ts: tsMs,
    tsSeconds: Math.floor(tsMs / 1000),
    timestamp: generatedIso,
    createdAt: generatedIso,
  };
}

/**
 * Extract grounded citation metadata attached to a persisted `ai_answer` chat message.
 * Never fabricates citations when backend metadata does not provide them.
 */
export function extractCitationsFromChatMessage(
  msg: ChatMessageResponse
): ExtractedChatCitations {
  const meta = msg.metadata || {};
  const rawSources = meta.sourceEvents;
  const sourceEvents = Array.isArray(rawSources)
    ? rawSources.filter((s): s is string => typeof s === 'string' && s.trim().length > 0)
    : [];

  return {
    sourceEvents,
    suggestedVenueId:
      typeof meta.suggestedVenueId === 'string' && meta.suggestedVenueId.trim()
        ? meta.suggestedVenueId
        : undefined,
    providerUsed:
      typeof meta.providerUsed === 'string' && meta.providerUsed.trim()
        ? meta.providerUsed
        : undefined,
    fallbackUsed: Boolean(meta.fallbackUsed),
    fallbackReason:
      typeof meta.fallbackReason === 'string' && meta.fallbackReason.trim()
        ? meta.fallbackReason
        : undefined,
    question:
      typeof meta.question === 'string' && meta.question.trim() ? meta.question : undefined,
  };
}

/**
 * Classify how the AI Concierge backend synthesized a response so the UI clearly
 * distinguishes live LLM answers, deterministic grounded fallback, clarification prompts,
 * and zero-match responses.
 */
export function classifyConciergeSynthesisMode(
  response: AIConciergeAskResponse
): ConciergeSynthesisModeInfo {
  if (response.needsClarification) {
    return {
      mode: 'clarification_required',
      label: 'Clarification Required',
      description:
        response.clarificationReason ||
        'Please refine your query constraints (e.g., specify EUR budget or clearer criteria).',
      isFallback: Boolean(response.fallbackUsed),
    };
  }

  const providerLower = (response.providerUsed || '').toLowerCase();
  const isDeterministic =
    Boolean(response.fallbackUsed) ||
    providerLower === 'deterministic' ||
    providerLower.includes('deterministic') ||
    providerLower.includes('fallback');

  if ((response.recommendations?.length ?? 0) === 0 && !response.suggestedVenueId) {
    return {
      mode: 'no_matches',
      label: isDeterministic
        ? 'No Matching Venues (Deterministic)'
        : 'No Matching Venues',
      description:
        'Zero catalog venues satisfied every active hard constraint (budget, dietary tags, hours, proximity).',
      isFallback: isDeterministic,
    };
  }

  if (isDeterministic) {
    const label = response.fallbackUsed
      ? 'Grounded Fallback Mode'
      : 'Deterministic Grounded Mode';
    const description = response.fallbackReason
      ? `Deterministic grounded synthesizer active (${response.fallbackReason}). All recommendations remain strictly verified against venue metadata.`
      : response.fallbackUsed
      ? 'Deterministic grounded fallback active (external LLM unavailable). All recommendations remain strictly verified against venue metadata.'
      : 'Deterministic grounded synthesizer active (no external LLM configured). All recommendations remain strictly verified against venue metadata.';

    return {
      mode: 'deterministic_fallback',
      label,
      description,
      isFallback: true,
    };
  }

  return {
    mode: 'live_llm',
    label: `Grounded LLM (${response.providerUsed})`,
    description: 'Synthesized by live LLM provider and verified against deterministic hard constraints.',
    isFallback: false,
  };
}

/**
 * Normalize `RoomSyncResponse.board` which backend sends as `ItineraryItemResponse[]`
 * (or legacy `{ items: ItineraryItemResponse[] }`).
 */
export function normalizeRoomSyncBoard(sync: RoomSyncResponse): ItineraryItemResponse[] | null {
  if (!sync || !sync.board) return null;
  if (Array.isArray(sync.board)) return sync.board;
  if (Array.isArray(sync.board.items)) return sync.board.items;
  return null;
}

/**
 * Normalize `RoomSyncResponse.recentChat` into `ChatMessageResponse[]` for reconnect catch-up.
 */
export function normalizeRoomSyncChat(sync: RoomSyncResponse): ChatMessageResponse[] {
  if (!sync) return [];
  if (Array.isArray(sync.recentChat)) {
    return sync.recentChat;
  }
  return [];
}
