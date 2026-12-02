/**
 * TRAVELMATE AI — Itinerary Item Card Component
 *
 * Displays a single pinned activity card on the collaborative War Room canvas.
 * Supports optimistic concurrency, inline time editing, day movement,
 * leader lock/unlock, and deletion with strict RBAC permission guards.
 */

import React, { useState } from 'react';
import {
  Clock,
  DollarSign,
  Edit2,
  Lock,
  Loader2,
  Tag,
  Trash2,
  Unlock,
  Users,
  X,
  Check,
} from 'lucide-react';
import type { ItineraryItemResponse } from '../../types';

export interface ItineraryItemCardProps {
  item: ItineraryItemResponse;
  totalDays: number;
  userRole?: string | null;
  isLeader?: boolean;
  currency?: string;
  onEditTime: (item: ItineraryItemResponse, newStartTime: string, newEndTime: string) => Promise<void>;
  onMoveDay: (item: ItineraryItemResponse, targetDayIndex: number) => Promise<void>;
  onToggleLock: (item: ItineraryItemResponse) => Promise<void>;
  onDelete: (item: ItineraryItemResponse) => Promise<void>;
  isMutating?: boolean;
}

export const ItineraryItemCard: React.FC<ItineraryItemCardProps> = ({
  item,
  totalDays,
  userRole,
  isLeader = false,
  currency = 'EUR',
  onEditTime,
  onMoveDay,
  onToggleLock,
  onDelete,
  isMutating = false,
}) => {
  const [isEditingTime, setIsEditingTime] = useState(false);
  const [editStartTime, setEditStartTime] = useState(item.startTime);
  const [editEndTime, setEditEndTime] = useState(item.endTime);
  const [timeError, setTimeError] = useState<string | null>(null);

  // RBAC Permission checks
  const normalizedRole = userRole?.toLowerCase();
  const isViewer = normalizedRole === 'viewer' || !normalizedRole;
  const canLock = isLeader || normalizedRole === 'admin' || normalizedRole === 'leader';
  const isItemLocked = item.lifecycleStage === 'locked';
  const isItemVoting = item.lifecycleStage === 'voting';

  // Planner can modify if item is not locked and not in voting
  // Leader can modify or override lock
  const canModify = !isViewer && !isItemVoting && (!isItemLocked || canLock);
  const canDelete = !isViewer && !isItemVoting && (!isItemLocked || canLock);

  const handleSaveTime = async () => {
    setTimeError(null);
    if (!editStartTime || !editEndTime) {
      setTimeError('Both start and end times are required.');
      return;
    }
    if (editEndTime <= editStartTime) {
      setTimeError('End time must be after start time.');
      return;
    }

    try {
      await onEditTime(item, editStartTime, editEndTime);
      setIsEditingTime(false);
    } catch {
      // Error is handled by parent canvas
    }
  };

  const handleCancelTime = () => {
    setEditStartTime(item.startTime);
    setEditEndTime(item.endTime);
    setTimeError(null);
    setIsEditingTime(false);
  };

  const handleDaySelect = async (e: React.ChangeEvent<HTMLSelectElement>) => {
    const targetDayIndex = parseInt(e.target.value, 10);
    if (!Number.isNaN(targetDayIndex) && targetDayIndex !== item.dayIndex) {
      await onMoveDay(item, targetDayIndex);
    }
  };

  const getCategoryBadgeClass = (category: string) => {
    switch (category.toLowerCase()) {
      case 'dinner':
      case 'lunch':
      case 'food':
      case 'restaurant':
        return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
      case 'tour':
      case 'sightseeing':
      case 'culture':
        return 'border-sky-500/30 bg-sky-500/10 text-sky-300';
      case 'nightlife':
      case 'bar':
        return 'border-purple-500/30 bg-purple-500/10 text-purple-300';
      default:
        return 'border-brand-500/30 bg-brand-500/10 text-brand-300';
    }
  };

  const getLifecycleBadge = () => {
    switch (item.lifecycleStage) {
      case 'locked':
        return (
          <span
            data-testid={`item-status-locked-${item.itemId}`}
            className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400"
            title="Locked: Changes require Trip Leader permission"
          >
            <Lock className="h-2.5 w-2.5" />
            <span>Locked</span>
          </span>
        );
      case 'voting':
        return (
          <span
            data-testid={`item-status-voting-${item.itemId}`}
            className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-400"
            title="Contested Slot Vote in Progress"
          >
            <Users className="h-2.5 w-2.5" />
            <span>Voting Active</span>
          </span>
        );
      default:
        return (
          <span
            data-testid={`item-status-drafting-${item.itemId}`}
            className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-slate-400"
          >
            <span>Drafting</span>
          </span>
        );
    }
  };

  const formattedPrice = item.pricePerPerson.toFixed(2);

  return (
    <div
      data-testid={`itinerary-item-${item.itemId}`}
      className={`group relative rounded-xl border transition shadow-sm ${
        isItemLocked
          ? 'border-emerald-500/30 bg-slate-900/90'
          : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
      } p-4`}
    >
      {/* Header: Venue Name, Category, Lifecycle Stage */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4
              data-testid={`item-venue-name-${item.itemId}`}
              className="font-semibold text-white text-sm"
            >
              {item.venueName}
            </h4>
            <span
              className={`rounded-md border px-2 py-0.5 text-[10px] font-medium capitalize ${getCategoryBadgeClass(
                item.venueCategory
              )}`}
            >
              <Tag className="mr-1 inline h-2.5 w-2.5" />
              {item.venueCategory}
            </span>
          </div>

          {/* Time and Price Details */}
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
            <span
              data-testid={`item-time-slot-${item.itemId}`}
              className="inline-flex items-center gap-1 font-mono text-slate-300"
            >
              <Clock className="h-3 w-3 text-slate-400" />
              {item.startTime} – {item.endTime}
            </span>

            <span
              data-testid={`item-price-${item.itemId}`}
              className="inline-flex items-center gap-1 text-slate-300 font-mono"
            >
              <DollarSign className="h-3 w-3 text-emerald-400" />
              {formattedPrice} {currency}/person
            </span>

            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
              <Users className="h-3 w-3" />
              Split: <span className="capitalize text-slate-400">{item.splitType}</span>
            </span>

            <span className="text-[10px] font-mono text-slate-500" title="Optimistic Version">
              v{item.positionVersion}
            </span>
          </div>
        </div>

        {/* Right Header: Lifecycle Badge & Action Controls */}
        <div className="flex items-center gap-2">
          {getLifecycleBadge()}

          {/* Leader Lock / Unlock Toggle Button */}
          {canLock && (
            <button
              type="button"
              disabled={isMutating}
              onClick={() => onToggleLock(item)}
              data-testid={`item-lock-btn-${item.itemId}`}
              className={`rounded-lg p-1.5 transition ${
                isItemLocked
                  ? 'text-emerald-400 hover:bg-emerald-500/20'
                  : 'text-slate-400 hover:bg-slate-800 hover:text-white'
              }`}
              title={isItemLocked ? 'Unlock Activity' : 'Lock Activity'}
            >
              {isMutating ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : isItemLocked ? (
                <Lock className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <Unlock className="h-3.5 w-3.5" />
              )}
            </button>
          )}

          {/* Delete Button (Guarded by RBAC) */}
          {canDelete && (
            <button
              type="button"
              disabled={isMutating}
              onClick={() => onDelete(item)}
              data-testid={`item-delete-btn-${item.itemId}`}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-400 transition"
              title="Delete Activity"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Inline Time Editor */}
      {isEditingTime && (
        <div className="mt-3 rounded-lg border border-slate-700 bg-slate-950/80 p-3 space-y-2">
          <div className="text-xs font-semibold text-slate-300">Edit Activity Time Slot:</div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="time"
              value={editStartTime}
              onChange={(e) => setEditStartTime(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white focus:border-brand-500 focus:outline-none"
            />
            <span className="text-xs text-slate-500">to</span>
            <input
              type="time"
              value={editEndTime}
              onChange={(e) => setEditEndTime(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white focus:border-brand-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={handleSaveTime}
              disabled={isMutating}
              data-testid={`item-save-time-${item.itemId}`}
              className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-500 transition disabled:opacity-50"
            >
              {isMutating ? <Loader2 className="h-3 w-3 animate-spin" /> : <Check className="h-3 w-3" />}
              <span>Save</span>
            </button>
            <button
              type="button"
              onClick={handleCancelTime}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:text-white transition"
            >
              <X className="h-3 w-3" />
              <span>Cancel</span>
            </button>
          </div>
          {timeError && <p className="text-xs text-rose-400">{timeError}</p>}
        </div>
      )}

      {/* Footer Controls: Edit Time Trigger & Move Day Dropdown (Non-viewers only) */}
      {!isViewer && !isEditingTime && (
        <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2">
            {canModify && (
              <button
                type="button"
                onClick={() => setIsEditingTime(true)}
                data-testid={`item-edit-time-btn-${item.itemId}`}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-brand-300 transition"
              >
                <Edit2 className="h-3 w-3" />
                <span>Change Time</span>
              </button>
            )}
          </div>

          {/* Move to another Day selector */}
          {canModify && totalDays > 1 && (
            <div className="flex items-center gap-1.5">
              <span className="text-[11px] text-slate-500">Move:</span>
              <select
                value={item.dayIndex}
                disabled={isMutating}
                onChange={handleDaySelect}
                data-testid={`item-move-select-${item.itemId}`}
                className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300 focus:border-brand-500 focus:outline-none"
              >
                {Array.from({ length: totalDays }, (_, idx) => (
                  <option key={idx} value={idx}>
                    Day {idx + 1}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
