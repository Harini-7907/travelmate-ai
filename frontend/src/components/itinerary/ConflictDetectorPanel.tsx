import React, { useEffect, useState, useCallback } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  DollarSign,
  History,
  Loader2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../../services/api';
import type { TripConflictsResponse } from '../../types';

export interface ConflictDetectorPanelProps {
  tripId: string;
  refreshTrigger?: number;
}

export const ConflictDetectorPanel: React.FC<ConflictDetectorPanelProps> = ({
  tripId,
  refreshTrigger,
}) => {
  const [data, setData] = useState<TripConflictsResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [showResolved, setShowResolved] = useState<boolean>(false);

  const fetchConflicts = useCallback(async () => {
    if (!tripId) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await apiClient.getTripConflicts(tripId);
      setData(res);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message || 'Failed to evaluate itinerary conflicts.');
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to evaluate itinerary conflicts.');
      }
    } finally {
      setIsLoading(false);
    }
  }, [tripId]);

  useEffect(() => {
    fetchConflicts();
  }, [fetchConflicts, refreshTrigger]);

  const activeCount = data?.activeConflictCount ?? 0;
  const resolvedCount = data?.resolvedConflictCount ?? 0;
  const activeConflicts = data?.activeConflicts || [];
  const resolvedConflicts = data?.resolvedConflicts || [];

  return (
    <div
      data-testid="conflict-detector-panel"
      className="rounded-2xl border border-slate-800 bg-slate-900/70 p-3.5 sm:p-5 shadow-xl space-y-4 min-w-0 max-w-full overflow-hidden"
    >
      {/* Panel Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3 min-w-0">
        <div className="flex items-center gap-2 min-w-0">
          <div
            className={`rounded-lg p-1.5 shrink-0 transition ${
              activeCount > 0
                ? 'bg-amber-500/10 text-amber-400'
                : 'bg-emerald-500/10 text-emerald-400'
            }`}
          >
            {activeCount > 0 ? (
              <ShieldAlert className="h-4 w-4" />
            ) : (
              <ShieldCheck className="h-4 w-4" />
            )}
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 min-w-0">
              <h3 className="text-sm font-bold text-white truncate">Proactive Conflict Detector</h3>
              <span
                data-testid="conflict-active-badge"
                className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider shrink-0 ${
                  activeCount > 0
                    ? 'border border-amber-500/40 bg-amber-500/15 text-amber-300'
                    : 'border border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                }`}
              >
                {activeCount > 0 ? `${activeCount} Conflict${activeCount > 1 ? 's' : ''}` : '0 Conflicts'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 truncate">
              Deterministic schedule overlaps &amp; budget breach monitoring
            </p>
          </div>
        </div>

        <button
          type="button"
          data-testid="conflict-refresh-btn"
          onClick={fetchConflicts}
          disabled={isLoading}
          className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-400 hover:text-white transition disabled:opacity-50 shrink-0"
          title="Re-evaluate conflicts"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin text-amber-400' : ''}`} />
        </button>
      </div>

      {/* Loading State */}
      {isLoading && !data && (
        <div className="flex items-center justify-center py-6 text-slate-400">
          <Loader2 className="h-5 w-5 animate-spin text-amber-400 mr-2" />
          <span className="text-xs">Analyzing itinerary slots &amp; ceilings...</span>
        </div>
      )}

      {/* Error Alert */}
      {error && (
        <div
          data-testid="conflict-error-banner"
          className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300 flex items-start gap-2"
        >
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-semibold text-rose-200">Conflict Detection Error</p>
            <p className="mt-0.5 text-rose-300/90">{error}</p>
          </div>
          <button
            type="button"
            onClick={fetchConflicts}
            className="rounded bg-rose-500/20 px-2 py-0.5 text-[10px] font-semibold text-rose-200 hover:bg-rose-500/30 transition shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* Data Render */}
      {data && (
        <div className="space-y-3">
          {/* Zero Conflicts State */}
          {activeCount === 0 && (
            <div
              data-testid="conflict-all-clear"
              className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-center"
            >
              <CheckCircle2 className="mx-auto h-7 w-7 text-emerald-400" />
              <p className="mt-2 text-xs font-bold text-white">All Clear — No Conflicts Detected</p>
              <p className="mt-0.5 text-[11px] text-emerald-300/80">
                All scheduled itinerary slots and traveler budgets are aligned.
              </p>
            </div>
          )}

          {/* Active Conflicts List */}
          {activeCount > 0 && (
            <div className="space-y-2 max-h-60 overflow-y-auto pr-1 scrollbar-thin">
              {activeConflicts.map((c) => {
                const isOverlap = c.conflictType === 'overlap';

                return (
                  <div
                    key={c.conflictId || c.fingerprint}
                    data-testid="conflict-item-card"
                    className={`rounded-xl border p-3 text-xs space-y-1.5 transition ${
                      isOverlap
                        ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                        : 'border-rose-500/40 bg-rose-500/10 text-rose-200'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 font-bold">
                        {isOverlap ? (
                          <Clock className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                        ) : (
                          <DollarSign className="h-3.5 w-3.5 text-rose-400 shrink-0" />
                        )}
                        <span>
                          {isOverlap
                            ? `Schedule Overlap ${c.dayIndex !== null && c.dayIndex !== undefined ? `(Day ${c.dayIndex + 1})` : ''}`
                            : 'Budget Ceiling Breached'}
                        </span>
                      </div>
                      <span
                        className={`rounded px-1.5 py-0.2 text-[9px] font-bold uppercase tracking-wider ${
                          isOverlap
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-rose-500/20 text-rose-300'
                        }`}
                      >
                        {c.status}
                      </span>
                    </div>

                    <p className="text-[11px] leading-relaxed text-slate-200">
                      {c.message}
                    </p>

                    {/* Metadata tags */}
                    <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px] text-slate-400">
                      {c.dayIndex !== null && c.dayIndex !== undefined && (
                        <span className="rounded bg-slate-800/80 px-1.5 py-0.5 font-mono text-slate-300">
                          Day {c.dayIndex + 1}
                        </span>
                      )}
                      {c.itemIds && c.itemIds.length > 0 && (
                        <span className="rounded bg-slate-800/80 px-1.5 py-0.5 text-slate-300">
                          {c.itemIds.length} item{c.itemIds.length > 1 ? 's' : ''} affected
                        </span>
                      )}
                      {c.participantIds && c.participantIds.length > 0 && (
                        <span className="rounded bg-slate-800/80 px-1.5 py-0.5 text-slate-300">
                          {c.participantIds.length} participant{c.participantIds.length > 1 ? 's' : ''}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Resolved History Accordion */}
          {resolvedCount > 0 && (
            <div className="border-t border-slate-800/80 pt-2.5">
              <button
                type="button"
                data-testid="toggle-resolved-conflicts-btn"
                onClick={() => setShowResolved((prev) => !prev)}
                className="w-full flex items-center justify-between text-xs font-semibold text-slate-300 hover:text-white transition py-1"
              >
                <span className="flex items-center gap-1.5">
                  <History className="h-3.5 w-3.5 text-slate-400" />
                  <span>Resolved Conflicts History ({resolvedCount})</span>
                </span>
                {showResolved ? (
                  <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                )}
              </button>

              {showResolved && (
                <div className="mt-2 space-y-1.5 max-h-40 overflow-y-auto pr-1 scrollbar-thin">
                  {resolvedConflicts.map((rc) => (
                    <div
                      key={rc.conflictId || rc.fingerprint}
                      data-testid="resolved-conflict-row"
                      className="rounded-lg border border-slate-800 bg-slate-950/40 p-2 text-xs opacity-75"
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-400">
                        <span className="font-semibold text-slate-300">{rc.message}</span>
                        <span className="text-emerald-400 text-[10px]">Resolved</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
