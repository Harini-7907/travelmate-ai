/**
 * TRAVELMATE AI — War Room Realtime WebSocket Hook
 *
 * Implements resilient, single-use ticket WebSocket connectivity with
 * automatic ticket acquisition, message deserialization, duplicate prevention,
 * sequence tracking, reconnection sync, and clean unmount teardown.
 */

import { useEffect, useRef, useState, useCallback } from 'react';
import { apiClient } from '../../services/api';
import type {
  AISuggestionWsPayload,
  ChatMessageResponse,
  ItineraryConflictDetails,
  ItineraryItemResponse,
  RoomSyncResponse,
  WebSocketEnvelope,
} from '../../types';

export interface UseWarRoomSocketOptions {
  tripId?: string;
  enabled?: boolean;
  onItemCreated?: (item: ItineraryItemResponse) => void;
  onItemUpdated?: (item: ItineraryItemResponse) => void;
  onItemMoved?: (item: ItineraryItemResponse) => void;
  onItemDeleted?: (data: { itemId: string; tripId?: string; dayIndex?: number }) => void;
  onConflict?: (conflict: ItineraryConflictDetails) => void;
  onSyncState?: (sync: RoomSyncResponse) => void;
  onChatMessage?: (message: ChatMessageResponse) => void;
  onAiSuggestion?: (suggestion: AISuggestionWsPayload) => void;
  onConnectionChange?: (status: { isConnected: boolean; connectionError: string | null }) => void;
}

export function useWarRoomSocket({
  tripId,
  enabled = true,
  onItemCreated,
  onItemUpdated,
  onItemMoved,
  onItemDeleted,
  onConflict,
  onSyncState,
  onChatMessage,
  onAiSuggestion,
  onConnectionChange,
}: UseWarRoomSocketOptions) {
  const [isConnected, setIsConnected] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const socketRef = useRef<WebSocket | null>(null);
  const isMountedRef = useRef(true);
  const lastSequenceRef = useRef<number>(0);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectAttemptsRef = useRef<number>(0);

  // Keep latest callbacks in ref to prevent stale closures
  const callbacksRef = useRef({
    onItemCreated,
    onItemUpdated,
    onItemMoved,
    onItemDeleted,
    onConflict,
    onSyncState,
    onChatMessage,
    onAiSuggestion,
    onConnectionChange,
  });
  callbacksRef.current = {
    onItemCreated,
    onItemUpdated,
    onItemMoved,
    onItemDeleted,
    onConflict,
    onSyncState,
    onChatMessage,
    onAiSuggestion,
    onConnectionChange,
  };

  const updateConnectionState = useCallback((connected: boolean, err: string | null) => {
    setIsConnected(connected);
    setConnectionError(err);
    callbacksRef.current.onConnectionChange?.({
      isConnected: connected,
      connectionError: err,
    });
  }, []);

  const connect = useCallback(async () => {
    if (!tripId || !enabled || !isMountedRef.current) return;

    try {
      // 1. Acquire single-use authentication ticket
      const ticketRes = await apiClient.getWsTicket(tripId);
      if (!isMountedRef.current) return;

      // 2. Build WebSocket endpoint URL
      const protocol = typeof window !== 'undefined' && window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const host = typeof window !== 'undefined' ? window.location.host : 'localhost:5173';
      const wsUrl = `${protocol}//${host}/api/v1/ws/trips/${encodeURIComponent(tripId)}?ticket=${ticketRes.ticket}`;

      const ws = new WebSocket(wsUrl);
      socketRef.current = ws;

      ws.onopen = () => {
        if (!isMountedRef.current) {
          ws.close();
          return;
        }
        updateConnectionState(true, null);
        reconnectAttemptsRef.current = 0;

        // If reconnecting with a known sequence, request missed events sync
        if (lastSequenceRef.current > 0) {
          try {
            ws.send(
              JSON.stringify({
                event: 'trip.sync.request',
                payload: { lastSequence: lastSequenceRef.current },
              })
            );
          } catch {
            // Non-critical if fails
          }
        }
      };

      ws.onmessage = (event) => {
        if (!isMountedRef.current) return;
        try {
          const envelope = JSON.parse(event.data) as WebSocketEnvelope;
          const { event: eventName, payload, sequence } = envelope;

          if (!eventName) return;

          if (typeof sequence === 'number' && sequence > lastSequenceRef.current) {
            lastSequenceRef.current = sequence;
          }

          switch (eventName) {
            case 'trip.board.item.created': {
              const item = payload as unknown as ItineraryItemResponse;
              if (item?.id || item?.itemId) {
                callbacksRef.current.onItemCreated?.(item);
              }
              break;
            }

            case 'trip.board.item.updated':
            case 'trip.board.update': {
              const item = payload as unknown as ItineraryItemResponse;
              if (item?.id || item?.itemId) {
                callbacksRef.current.onItemUpdated?.(item);
              }
              break;
            }

            case 'trip.board.item.moved': {
              const item = payload as unknown as ItineraryItemResponse;
              if (item?.id || item?.itemId) {
                callbacksRef.current.onItemMoved?.(item);
              }
              break;
            }

            case 'trip.board.item.deleted': {
              const data = payload as { itemId: string; tripId?: string; dayIndex?: number };
              if (data?.itemId) {
                callbacksRef.current.onItemDeleted?.(data);
              }
              break;
            }

            case 'trip.board.conflict': {
              const conflict = payload as { conflictType: string; details?: ItineraryConflictDetails };
              if (conflict?.details) {
                callbacksRef.current.onConflict?.(conflict.details);
              }
              break;
            }

            case 'trip.chat.message': {
              const msg = payload as unknown as ChatMessageResponse;
              if (msg && (msg.id || msg.messageId) && typeof msg.body === 'string') {
                callbacksRef.current.onChatMessage?.(msg);
              }
              break;
            }

            case 'trip.ai.suggestion': {
              const suggestion = payload as unknown as AISuggestionWsPayload;
              if (suggestion && typeof suggestion.answer === 'string') {
                callbacksRef.current.onAiSuggestion?.(suggestion);
              }
              break;
            }

            case 'trip.sync.state': {
              const syncResp = payload as unknown as RoomSyncResponse;
              if (syncResp?.currentSequence && syncResp.currentSequence > lastSequenceRef.current) {
                lastSequenceRef.current = syncResp.currentSequence;
              }
              callbacksRef.current.onSyncState?.(syncResp);
              break;
            }

            default:
              // Other room events (e.g. presence, votes) can be consumed by dedicated handlers
              break;
          }
        } catch {
          // Ignore malformed message frames
        }
      };

      ws.onclose = (e) => {
        if (!isMountedRef.current) return;
        socketRef.current = null;

        // Do not auto-reconnect if closed due to permissions or clean exit
        if (e.code === 4001 || e.code === 4003 || e.code === 4004) {
          updateConnectionState(
            false,
            'WebSocket access denied. Please verify room permissions.'
          );
          return;
        }

        updateConnectionState(false, 'Connection interrupted — reconnecting...');

        // Reconnect with exponential backoff (capped at 10s)
        const delay = Math.min(1000 * Math.pow(1.5, reconnectAttemptsRef.current), 10000);
        reconnectAttemptsRef.current += 1;
        reconnectTimeoutRef.current = setTimeout(() => {
          if (isMountedRef.current) {
            connect();
          }
        }, delay);
      };

      ws.onerror = () => {
        if (isMountedRef.current) {
          updateConnectionState(false, 'WebSocket connection error');
        }
      };
    } catch (err) {
      if (isMountedRef.current) {
        updateConnectionState(
          false,
          err instanceof Error ? err.message : 'Failed to connect to real-time gateway'
        );
      }
    }
  }, [tripId, enabled, updateConnectionState]);

  useEffect(() => {
    isMountedRef.current = true;
    lastSequenceRef.current = 0;
    connect();

    return () => {
      isMountedRef.current = false;
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (socketRef.current) {
        socketRef.current.close();
        socketRef.current = null;
      }
      setIsConnected(false);
    };
  }, [connect]);

  return {
    isConnected,
    connectionError,
  };
}
