/**
 * TRAVELMATE AI — Interactive Day-by-Day Itinerary Canvas
 *
 * Implements:
 * - Multi-tab Day-by-Day schedule layout with accurate calendar date projection
 * - Strict Day 1 -> dayIndex 0 mapping (never exposes dayIndex === tripDays)
 * - Chronological item sorting (startTime ASC)
 * - Full CRUD mutations with optimistic concurrency (expectedVersion == positionVersion)
 * - 409 Conflict mitigation with server-item absorption from error.details.currentItem
 * - Real-time multi-client WebSocket synchronization
 * - Informative empty state and catalog seeding alerts
 */

import React, { useEffect, useState, useMemo, useCallback, useRef } from 'react';
import {
  AlertCircle,
  Calendar,
  Compass,
  Loader2,
  Plus,
  RefreshCw,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../../services/api';
import type {
  AISuggestionWsPayload,
  ChatMessageResponse,
  ItineraryConflictDetails,
  ItineraryItemResponse,
  RoomSyncResponse,
} from '../../types';
import { AddItineraryItemModal } from './AddItineraryItemModal';
import { ItineraryItemCard } from './ItineraryItemCard';
import { useWarRoomSocket } from './useWarRoomSocket';
import {
  normalizeRoomSyncBoard,
  normalizeRoomSyncChat,
} from '../../services/chatConcierge';

import {
  calculateTripDays,
  formatDayCalendarDate,
  sortItineraryItemsChronologically,
  checkItineraryPermissions,
} from '../../services/itinerary';

export {
  calculateTripDays,
  formatDayCalendarDate,
  sortItineraryItemsChronologically,
  checkItineraryPermissions,
};

export interface DayByDayCanvasProps {
  tripId: string;
  startDate?: string | null;
  endDate?: string | null;
  destination: string;
  userRole?: string | null;
  isLeader?: boolean;
  currency?: string;
  onItineraryChanged?: () => void;
  onChatMessageReceived?: (message: ChatMessageResponse) => void;
  onAiSuggestionReceived?: (suggestion: AISuggestionWsPayload) => void;
  onSyncChatReceived?: (messages: ChatMessageResponse[]) => void;
  onSocketStatusChange?: (status: {
    isConnected: boolean;
    connectionError: string | null;
  }) => void;
}

export const DayByDayCanvas: React.FC<DayByDayCanvasProps> = ({
  tripId,
  startDate,
  endDate,
  destination,
  userRole,
  isLeader = false,
  currency = 'EUR',
  onItineraryChanged,
  onChatMessageReceived,
  onAiSuggestionReceived,
  onSyncChatReceived,
  onSocketStatusChange,
}) => {
  const [items, setItems] = useState<ItineraryItemResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [conflictNotice, setConflictNotice] = useState<string | null>(null);
  const [mutatingItemId, setMutatingItemId] = useState<string | null>(null);

  const [activeDayIndex, setActiveDayIndex] = useState(0);
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);

  const onItineraryChangedRef = useRef(onItineraryChanged);
  onItineraryChangedRef.current = onItineraryChanged;
  const onChatMessageReceivedRef = useRef(onChatMessageReceived);
  onChatMessageReceivedRef.current = onChatMessageReceived;
  const onAiSuggestionReceivedRef = useRef(onAiSuggestionReceived);
  onAiSuggestionReceivedRef.current = onAiSuggestionReceived;
  const onSyncChatReceivedRef = useRef(onSyncChatReceived);
  onSyncChatReceivedRef.current = onSyncChatReceived;
  const onSocketStatusChangeRef = useRef(onSocketStatusChange);
  onSocketStatusChangeRef.current = onSocketStatusChange;

  // Compute total days and validate boundaries
  const totalDays = useMemo(() => calculateTripDays(startDate, endDate), [startDate, endDate]);

  const normalizedRole = userRole?.toLowerCase();
  const isViewer = normalizedRole === 'viewer' || !normalizedRole;

  // Ensure activeDayIndex is strictly within valid bounds (0 to totalDays - 1)
  useEffect(() => {
    if (activeDayIndex >= totalDays) {
      setActiveDayIndex(Math.max(0, totalDays - 1));
    }
  }, [totalDays, activeDayIndex]);

  // Load initial board items
  const loadBoardItems = useCallback(async () => {
    if (!tripId) return;
    setIsLoading(true);
    setFetchError(null);
    try {
      const res = await apiClient.getBoardItems(tripId);
      setItems(res.items || []);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setFetchError(err.message || 'Failed to load itinerary items.');
      } else if (err instanceof Error) {
        setFetchError(err.message);
      } else {
        setFetchError('An unexpected error occurred while loading the itinerary.');
      }
    } finally {
      setIsLoading(false);
    }
  }, [tripId]);

  useEffect(() => {
    loadBoardItems();
  }, [loadBoardItems]);

  // Real-time WebSocket integration callbacks
  const handleItemCreated = useCallback((newItem: ItineraryItemResponse) => {
    setItems((prev) => {
      // Prevent duplicate insertion
      const exists = prev.some((it) => it.id === newItem.id || it.itemId === newItem.itemId);
      if (exists) return prev;
      return [...prev, newItem];
    });
    onItineraryChangedRef.current?.();
  }, []);

  const handleItemUpdated = useCallback((updatedItem: ItineraryItemResponse) => {
    setItems((prev) =>
      prev.map((it) =>
        it.id === updatedItem.id || it.itemId === updatedItem.itemId ? updatedItem : it
      )
    );
    onItineraryChangedRef.current?.();
  }, []);

  const handleItemMoved = useCallback((movedItem: ItineraryItemResponse) => {
    setItems((prev) =>
      prev.map((it) =>
        it.id === movedItem.id || it.itemId === movedItem.itemId ? movedItem : it
      )
    );
    onItineraryChangedRef.current?.();
  }, []);

  const handleItemDeleted = useCallback((data: { itemId: string }) => {
    setItems((prev) => prev.filter((it) => it.id !== data.itemId && it.itemId !== data.itemId));
    onItineraryChangedRef.current?.();
  }, []);

  const handleConflictEvent = useCallback((conflict: ItineraryConflictDetails) => {
    if (conflict.currentItem) {
      const serverItem = conflict.currentItem;
      setItems((prev) =>
        prev.map((it) => (it.id === serverItem.id ? serverItem : it))
      );
      setConflictNotice(
        'A concurrent edit conflict occurred on this activity. The canvas has been updated to the latest server state.'
      );
    } else if (conflict.expectedVersion !== undefined && conflict.currentVersion !== undefined) {
      setConflictNotice(
        `Version conflict detected (expected v${conflict.expectedVersion}, current v${conflict.currentVersion}).`
      );
    }
  }, []);

  const handleSyncState = useCallback((sync: RoomSyncResponse) => {
    const syncedBoard = normalizeRoomSyncBoard(sync);
    if (syncedBoard !== null) {
      setItems(syncedBoard);
    }
    const syncedChat = normalizeRoomSyncChat(sync);
    if (syncedChat.length > 0) {
      onSyncChatReceivedRef.current?.(syncedChat);
    }
  }, []);

  const handleChatMessage = useCallback((message: ChatMessageResponse) => {
    onChatMessageReceivedRef.current?.(message);
  }, []);

  const handleAiSuggestion = useCallback((suggestion: AISuggestionWsPayload) => {
    onAiSuggestionReceivedRef.current?.(suggestion);
  }, []);

  const handleSocketConnectionChange = useCallback(
    (status: { isConnected: boolean; connectionError: string | null }) => {
      onSocketStatusChangeRef.current?.(status);
    },
    []
  );

  // Connect WebSocket gateway
  const { isConnected, connectionError } = useWarRoomSocket({
    tripId,
    enabled: Boolean(tripId),
    onItemCreated: handleItemCreated,
    onItemUpdated: handleItemUpdated,
    onItemMoved: handleItemMoved,
    onItemDeleted: handleItemDeleted,
    onConflict: handleConflictEvent,
    onSyncState: handleSyncState,
    onChatMessage: handleChatMessage,
    onAiSuggestion: handleAiSuggestion,
    onConnectionChange: handleSocketConnectionChange,
  });

  // Filter and sort items chronologically for the active day tab
  const dayItems = useMemo(() => {
    return sortItineraryItemsChronologically(
      items.filter((it) => it.dayIndex === activeDayIndex)
    );
  }, [items, activeDayIndex]);

  // Mutation Handlers with Optimistic Concurrency
  const handleEditTime = async (
    item: ItineraryItemResponse,
    newStartTime: string,
    newEndTime: string
  ) => {
    setMutatingItemId(item.id);
    setConflictNotice(null);
    try {
      const updated = await apiClient.updateBoardItem(tripId, item.id, {
        expectedVersion: item.positionVersion,
        startTime: newStartTime,
        endTime: newEndTime,
      });
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      onItineraryChangedRef.current?.();
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409) {
        // Read server's current item from error details if present
        const details = err.details as Record<string, unknown> | undefined;
        const currentItem = details?.currentItem as ItineraryItemResponse | undefined;
        if (currentItem) {
          setItems((prev) => prev.map((it) => (it.id === currentItem.id ? currentItem : it)));
          onItineraryChangedRef.current?.();
        }
        setConflictNotice(
          `Conflict detected: ${err.message}. The activity has been refreshed to the latest version.`
        );
      } else {
        setConflictNotice(err instanceof Error ? err.message : 'Failed to update activity time.');
      }
      throw err;
    } finally {
      setMutatingItemId(null);
    }
  };

  const handleMoveDay = async (item: ItineraryItemResponse, targetDayIndex: number) => {
    setMutatingItemId(item.id);
    setConflictNotice(null);
    try {
      const moved = await apiClient.moveBoardItem(tripId, item.id, {
        expectedVersion: item.positionVersion,
        dayIndex: targetDayIndex,
        startTime: item.startTime,
        endTime: item.endTime,
      });
      setItems((prev) => prev.map((it) => (it.id === moved.id ? moved : it)));
      onItineraryChangedRef.current?.();
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409) {
        const details = err.details as Record<string, unknown> | undefined;
        const currentItem = details?.currentItem as ItineraryItemResponse | undefined;
        if (currentItem) {
          setItems((prev) => prev.map((it) => (it.id === currentItem.id ? currentItem : it)));
          onItineraryChangedRef.current?.();
        }
        setConflictNotice(
          `Version conflict: ${err.message}. The card was updated by another participant.`
        );
      } else {
        setConflictNotice(err instanceof Error ? err.message : 'Failed to move activity.');
      }
    } finally {
      setMutatingItemId(null);
    }
  };

  const handleToggleLock = async (item: ItineraryItemResponse) => {
    setMutatingItemId(item.id);
    setConflictNotice(null);
    const shouldLock = item.lifecycleStage !== 'locked';
    try {
      const updated = await apiClient.lockBoardItem(tripId, item.id, {
        locked: shouldLock,
        expectedVersion: item.positionVersion,
      });
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      onItineraryChangedRef.current?.();
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409) {
        const details = err.details as Record<string, unknown> | undefined;
        const currentItem = details?.currentItem as ItineraryItemResponse | undefined;
        if (currentItem) {
          setItems((prev) => prev.map((it) => (it.id === currentItem.id ? currentItem : it)));
          onItineraryChangedRef.current?.();
        }
        setConflictNotice(`Lock operation conflict: ${err.message}.`);
      } else {
        setConflictNotice(err instanceof Error ? err.message : 'Failed to update lock state.');
      }
    } finally {
      setMutatingItemId(null);
    }
  };

  const handleDelete = async (item: ItineraryItemResponse) => {
    setMutatingItemId(item.id);
    setConflictNotice(null);
    try {
      await apiClient.deleteBoardItem(tripId, item.id, item.lifecycleStage === 'locked');
      setItems((prev) => prev.filter((it) => it.id !== item.id && it.itemId !== item.itemId));
      onItineraryChangedRef.current?.();
    } catch (err) {
      setConflictNotice(err instanceof Error ? err.message : 'Failed to delete activity.');
    } finally {
      setMutatingItemId(null);
    }
  };

  return (
    <div
      data-testid="itinerary-canvas"
      className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 sm:p-6 shadow-xl space-y-5"
    >
      {/* Top Header: Title, Realtime Status, Add Activity Action */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="min-w-0 space-y-1.5 flex-1">
          <div className="flex items-center gap-2 min-w-0">
            <Calendar className="h-5 w-5 text-brand-400 shrink-0" />
            <h3 className="text-sm sm:text-base font-bold text-white truncate">Day-by-Day Itinerary Canvas</h3>
          </div>
          <div>
            {/* Real-time Connection Indicator */}
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold shrink-0 transition ${
                isConnected
                  ? 'border border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                  : 'border border-amber-500/30 bg-amber-500/10 text-amber-400'
              }`}
              title={
                connectionError
                  ? `Connection error: ${connectionError}`
                  : isConnected
                  ? 'Live real-time WebSocket connection active'
                  : 'Connecting to real-time gateway...'
              }
            >
              {isConnected ? <Wifi className="h-2.5 w-2.5" /> : <WifiOff className="h-2.5 w-2.5" />}
              <span>{isConnected ? 'Realtime Synced' : connectionError ? 'Reconnecting...' : 'Syncing...'}</span>
            </span>
          </div>
          <p className="text-xs text-slate-400 break-words leading-relaxed">
            Collaborative itinerary for {destination}. Schedule activities, adjust time slots, and prevent conflicts.
          </p>
        </div>

        {/* Add Activity Button (Hidden/disabled for Viewers) */}
        <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
          {!isViewer && (
            <button
              type="button"
              data-testid="add-activity-btn"
              onClick={() => setIsAddModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-brand-600/25 hover:bg-brand-500 focus:outline-none transition"
            >
              <Plus className="h-4 w-4" />
              <span>Add Activity</span>
            </button>
          )}

          <button
            type="button"
            data-testid="refresh-canvas-btn"
            onClick={loadBoardItems}
            disabled={isLoading}
            className="rounded-xl border border-slate-800 bg-slate-900 p-2 text-slate-400 hover:text-white transition disabled:opacity-50"
            title="Refresh Canvas Items"
          >
            <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin text-brand-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* Conflict / Notice Banner */}
      {conflictNotice && (
        <div
          data-testid="conflict-notice-banner"
          className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-300"
        >
          <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-semibold text-amber-200">Notice: </span>
            {conflictNotice}
          </div>
          <button
            type="button"
            data-testid="dismiss-conflict-btn"
            aria-label="Dismiss notification"
            onClick={() => setConflictNotice(null)}
            className="rounded p-0.5 text-amber-400 hover:bg-amber-500/20 hover:text-amber-200 transition"
          >
            ×
          </button>
        </div>
      )}

      {/* Fetch Error Alert */}
      {fetchError && (
        <div
          data-testid="canvas-fetch-error-banner"
          className="flex items-center justify-between gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
            <span>{fetchError}</span>
          </div>
          <button
            type="button"
            data-testid="retry-canvas-fetch-btn"
            onClick={loadBoardItems}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/20 px-2.5 py-1 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/30 transition shrink-0"
          >
            <RefreshCw className="h-3 w-3" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Day Navigation Tabs */}
      <div
        role="tablist"
        aria-label="Trip Days"
        className="flex gap-2 overflow-x-auto pb-1 scrollbar-thin border-b border-slate-800/80"
      >
        {Array.from({ length: totalDays }, (_, idx) => {
          const isActive = idx === activeDayIndex;
          const dayDate = formatDayCalendarDate(startDate, idx);
          const itemCount = items.filter((it) => it.dayIndex === idx).length;

          return (
            <button
              key={idx}
              role="tab"
              aria-selected={isActive}
              data-testid={`day-tab-${idx}`}
              onClick={() => setActiveDayIndex(idx)}
              className={`flex shrink-0 items-center gap-2 rounded-xl border px-4 py-2.5 text-left transition ${
                isActive
                  ? 'border-brand-500/50 bg-brand-500/15 text-white shadow-sm'
                  : 'border-slate-800 bg-slate-950/40 text-slate-400 hover:border-slate-700 hover:text-slate-200'
              }`}
            >
              <div>
                <div className="flex items-center gap-1.5 text-xs font-bold">
                  <span>Day {idx + 1}</span>
                  {itemCount > 0 && (
                    <span
                      data-testid={`day-count-${idx}`}
                      className="rounded-full bg-brand-500/20 px-1.5 py-0.2 text-[10px] font-semibold text-brand-300"
                    >
                      {itemCount}
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-slate-400">{dayDate}</div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Active Day Activity Timeline */}
      <div className="space-y-3 min-h-[180px]">
        {isLoading ? (
          <div className="flex flex-col items-center justify-center py-12 text-slate-400 space-y-2">
            <Loader2 className="h-6 w-6 animate-spin text-brand-400" />
            <span className="text-xs">Loading scheduled activities...</span>
          </div>
        ) : dayItems.length === 0 ? (
          /* Empty Day State */
          <div
            data-testid="day-empty-state"
            className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-8 text-center space-y-3"
          >
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-slate-800 text-slate-400">
              <Compass className="h-6 w-6 text-brand-400" />
            </div>
            <div className="space-y-1">
              <h4 className="text-sm font-semibold text-slate-200">
                No activities scheduled for Day {activeDayIndex + 1}
              </h4>
              <p className="text-xs text-slate-400 max-w-sm">
                {isViewer
                  ? 'No itinerary items have been pinned to this day yet.'
                  : 'Plan your itinerary by selecting a catalog venue and assigning a time slot.'}
              </p>
            </div>
            {!isViewer && (
              <button
                type="button"
                data-testid="empty-state-add-btn"
                onClick={() => setIsAddModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3.5 py-1.5 text-xs font-semibold text-brand-300 hover:bg-brand-500/20 transition"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add Activity to Day {activeDayIndex + 1}</span>
              </button>
            )}
          </div>
        ) : (
          /* Activity Card List */
          <div className="space-y-3">
            {dayItems.map((item) => (
              <ItineraryItemCard
                key={item.id || item.itemId}
                item={item}
                totalDays={totalDays}
                userRole={userRole}
                isLeader={isLeader}
                currency={currency}
                onEditTime={handleEditTime}
                onMoveDay={handleMoveDay}
                onToggleLock={handleToggleLock}
                onDelete={handleDelete}
                isMutating={mutatingItemId === item.id}
              />
            ))}
          </div>
        )}
      </div>

      {/* Add Itinerary Item Modal */}
      {isAddModalOpen && (
        <AddItineraryItemModal
          isOpen={isAddModalOpen}
          onClose={() => setIsAddModalOpen(false)}
          tripId={tripId}
          destination={destination}
          totalDays={totalDays}
          initialDayIndex={activeDayIndex}
          startDateStr={startDate}
          onItemCreated={(created) => {
            handleItemCreated(created);
            // Switch to the day index where the activity was added
            setActiveDayIndex(created.dayIndex);
          }}
        />
      )}
    </div>
  );
};
