/**
 * TRAVELMATE AI — Session Duration & Concurrency Analytics Card
 *
 * Displays authoritative planning session duration, active/finalized state,
 * historical peak concurrency, and query-time live active planners snapshot.
 */

import React from 'react';
import { Activity, CheckCircle2, Clock, Info, Radio, Users } from 'lucide-react';
import type { SessionMetrics } from '../../types';

export interface SessionDurationCardProps {
  metrics: SessionMetrics;
  className?: string;
}

export const SessionDurationCard: React.FC<SessionDurationCardProps> = ({
  metrics,
  className = '',
}) => {
  const formatDate = (isoString?: string | null): string => {
    if (!isoString) return 'N/A';
    try {
      return new Date(isoString).toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return isoString;
    }
  };

  return (
    <article
      aria-label="Planning Session Duration and Concurrency Metrics"
      className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm flex flex-col justify-between ${className}`}
    >
      <div className="space-y-5">
        {/* Card Header with Active/Finalized State */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500/10 border border-brand-500/30 text-brand-400">
              <Clock className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white leading-tight">
                Planning Duration &amp; Concurrency
              </h3>
              <p className="text-xs text-slate-400">Session timeline and participant engagement</p>
            </div>
          </div>

          {/* Session Lifecycle Badge */}
          {metrics.isSessionActive ? (
            <span
              data-testid="session-active-badge"
              className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-semibold text-emerald-300 shadow-sm"
            >
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              Active Planning Session
            </span>
          ) : (
            <span
              data-testid="session-finalized-badge"
              className="inline-flex items-center gap-1.5 rounded-full border border-purple-500/40 bg-purple-500/15 px-3 py-1 text-xs font-semibold text-purple-300 shadow-sm"
            >
              <CheckCircle2 className="h-3.5 w-3.5 text-purple-400" />
              Session Finalized &amp; Frozen
            </span>
          )}
        </div>

        {/* Primary Metrics Grid */}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {/* Duration Metric */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-1.5">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Planning Duration</span>
              <Activity className="h-3.5 w-3.5 text-brand-400" />
            </div>
            <div
              data-testid="planning-duration-display"
              className="text-2xl font-bold font-mono text-white tracking-tight"
            >
              {metrics.planningDurationFormatted || '< 1m'}
            </div>
            <div className="text-[11px] text-slate-400 space-y-0.5 pt-1 border-t border-slate-800/60">
              <div data-testid="planning-started-at-timestamp">
                Started: <span className="text-slate-300">{formatDate(metrics.planningStartedAt)}</span>
              </div>
              {metrics.finalizedAt && (
                <div data-testid="finalized-at-timestamp">
                  Finalized: <span className="text-purple-300">{formatDate(metrics.finalizedAt)}</span>
                </div>
              )}
            </div>
          </div>

          {/* Historical Peak Concurrency Metric */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-1.5">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Peak Concurrency (Historical)</span>
              <Users className="h-3.5 w-3.5 text-sky-400" />
            </div>
            <div
              data-testid="historical-peak-concurrency"
              className="text-2xl font-bold font-mono text-sky-400 tracking-tight"
            >
              {metrics.historicalPeakConcurrentPlanners}{' '}
              <span className="text-sm font-normal text-slate-300">planners</span>
            </div>
            <div className="text-[11px] text-slate-400 pt-1 border-t border-slate-800/60">
              <span className="text-slate-300 font-medium">Historical maximum</span> simultaneous
              active planners
            </div>
          </div>

          {/* Live Planners Snapshot Metric */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-1.5 sm:col-span-2 lg:col-span-1">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Active Planners Snapshot</span>
              <Radio className="h-3.5 w-3.5 text-emerald-400" />
            </div>
            <div
              data-testid="live-active-planners"
              className="text-2xl font-bold font-mono text-emerald-400 tracking-tight"
            >
              {metrics.liveActivePlanners}{' '}
              <span className="text-sm font-normal text-slate-300">connected</span>
            </div>
            <p
              data-testid="live-planners-disclaimer"
              className="text-[10px] text-slate-400 pt-1 border-t border-slate-800/60 leading-tight"
            >
              Point-in-time snapshot when analytics was queried; not an auto-updating stream.
            </p>
          </div>
        </div>

        {/* Activity Volume Counters */}
        <div className="grid grid-cols-3 gap-3 pt-1">
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3 text-center">
            <div className="text-[11px] text-slate-400 font-medium">Total Participants</div>
            <div className="text-base font-bold font-mono text-white mt-0.5">
              {metrics.totalParticipants}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3 text-center">
            <div className="text-[11px] text-slate-400 font-medium">Itinerary Items</div>
            <div className="text-base font-bold font-mono text-white mt-0.5">
              {metrics.totalItineraryItems}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3 text-center">
            <div className="text-[11px] text-slate-400 font-medium">Chat Messages</div>
            <div className="text-base font-bold font-mono text-white mt-0.5">
              {metrics.totalChatMessages}
            </div>
          </div>
        </div>
      </div>

      {/* Technical Footnote: Concurrency Estimate Method */}
      <div className="mt-4 pt-3 border-t border-slate-800/60 flex items-center gap-1.5 text-[10px] text-slate-500 font-mono">
        <Info className="h-3 w-3 shrink-0 text-slate-600" />
        <span data-testid="concurrency-method-footnote">
          Concurrency Method: {metrics.concurrencyEstimateMethod}
        </span>
      </div>
    </article>
  );
};
