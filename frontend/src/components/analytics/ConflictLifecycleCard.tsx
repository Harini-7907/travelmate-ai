/**
 * TRAVELMATE AI — Conflict Detection & Resolution Lifecycle Card
 *
 * Displays authoritative conflict lifecycle tracking, resolution rates,
 * and categorized type breakdowns (schedule overlaps vs budget breaches).
 */

import React from 'react';
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import type { ConflictAnalytics } from '../../types';

export interface ConflictLifecycleCardProps {
  conflictMetrics: ConflictAnalytics;
  className?: string;
}

export const ConflictLifecycleCard: React.FC<ConflictLifecycleCardProps> = ({
  conflictMetrics,
  className = '',
}) => {
  const hasZeroConflicts = conflictMetrics.totalConflictsFlagged === 0;

  // Format category type labels while preserving exact camelCase backend keys
  const formatCategoryLabel = (key: string): string => {
    switch (key) {
      case 'scheduleOverlap':
        return 'Schedule Overlap';
      case 'budgetBreach':
        return 'Budget Ceiling Breach';
      default:
        return key.replace(/([A-Z])/g, ' $1').trim();
    }
  };

  const byTypeEntries = Object.entries(conflictMetrics.byType || {});

  return (
    <article
      aria-label="Conflict Detection and Resolution Lifecycle"
      className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm flex flex-col justify-between ${className}`}
    >
      <div className="space-y-5">
        {/* Card Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-400">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white leading-tight">
                Conflict Lifecycle &amp; Resolution
              </h3>
              <p className="text-xs text-slate-400">
                Itinerary schedule overlaps and group budget breaches
              </p>
            </div>
          </div>

          {/* Completeness Badge */}
          <span
            data-testid="lifecycle-completeness-badge"
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
              conflictMetrics.lifecycleCompleteness === 'COMPLETE'
                ? 'border border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border border-amber-500/30 bg-amber-500/10 text-amber-300'
            }`}
          >
            {conflictMetrics.lifecycleCompleteness === 'COMPLETE' ? (
              <CheckCircle2 className="h-3 w-3 text-emerald-400" />
            ) : (
              <AlertTriangle className="h-3 w-3 text-amber-400" />
            )}
            Lifecycle: {conflictMetrics.lifecycleCompleteness}
          </span>
        </div>

        {/* Resolution Rate & Summary Counters */}
        <div className="grid gap-3 sm:grid-cols-4">
          {/* Resolution Rate */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1 sm:col-span-2">
            <div className="text-xs font-medium text-slate-400">Resolution Rate</div>
            <div
              data-testid="conflict-resolution-rate"
              className="text-2xl font-bold font-mono text-white"
            >
              {hasZeroConflicts
                ? 'N/A — No conflicts flagged'
                : `${conflictMetrics.resolutionRatePct.toFixed(1)}%`}
            </div>
            <div className="text-[11px] text-slate-400">
              {hasZeroConflicts ? (
                <span data-testid="zero-conflict-note" className="text-emerald-400 font-medium">
                  Clean Planning Lifecycle — 0 Conflicts Flagged
                </span>
              ) : (
                <span>
                  {conflictMetrics.totalConflictsResolved} of {conflictMetrics.totalConflictsFlagged}{' '}
                  conflicts resolved
                </span>
              )}
            </div>
          </div>

          {/* Active Conflicts */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Active Conflicts</div>
            <div
              data-testid="conflict-active-count"
              className={`text-2xl font-bold font-mono ${
                conflictMetrics.activeConflictsCount > 0 ? 'text-rose-400' : 'text-slate-200'
              }`}
            >
              {conflictMetrics.activeConflictsCount}
            </div>
            <div className="text-[11px] text-slate-400">Awaiting group resolution</div>
          </div>

          {/* Average Resolution Time */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Avg Resolution Speed</div>
            <div
              data-testid="conflict-avg-resolution-time"
              className="text-2xl font-bold font-mono text-slate-200"
            >
              {typeof conflictMetrics.avgResolutionTimeSeconds === 'number'
                ? `${conflictMetrics.avgResolutionTimeSeconds.toFixed(1)}s`
                : 'N/A'}
            </div>
            <div className="text-[11px] text-slate-400">Average time to consensus</div>
          </div>
        </div>

        {/* Breakdown by Type Table */}
        <div className="space-y-2">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400">
            Categorized Conflict Types
          </h4>

          {byTypeEntries.length === 0 ? (
            <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-4 text-center text-xs text-slate-400">
              No conflict types recorded.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table
                data-testid="conflict-by-type-table"
                className="w-full text-left text-xs border border-slate-800 rounded-xl overflow-hidden"
              >
                <thead className="bg-slate-950/80 text-[11px] font-semibold text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 px-3">Conflict Category</th>
                    <th className="py-2 px-3 text-center">Flagged</th>
                    <th className="py-2 px-3 text-center">Resolved</th>
                    <th className="py-2 px-3 text-center">Active</th>
                    <th className="py-2 px-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 bg-slate-900/40 font-mono">
                  {byTypeEntries.map(([typeKey, counts]) => (
                    <tr key={typeKey} data-testid={`conflict-row-${typeKey}`}>
                      <td className="py-2.5 px-3 font-sans font-medium text-slate-200">
                        {formatCategoryLabel(typeKey)}
                      </td>
                      <td className="py-2.5 px-3 text-center text-amber-300 font-semibold">
                        {counts.flagged}
                      </td>
                      <td className="py-2.5 px-3 text-center text-emerald-400 font-semibold">
                        {counts.resolved}
                      </td>
                      <td
                        className={`py-2.5 px-3 text-center font-semibold ${
                          counts.active > 0 ? 'text-rose-400' : 'text-slate-400'
                        }`}
                      >
                        {counts.active}
                      </td>
                      <td className="py-2.5 px-3 text-right font-sans">
                        {counts.active === 0 ? (
                          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400">
                            <CheckCircle2 className="h-3 w-3" /> Resolved
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[11px] text-rose-400">
                            <AlertTriangle className="h-3 w-3" /> Active ({counts.active})
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Unknown Lifecycle State Counter (visibly displayed unconditionally) */}
      <div
        data-testid="unknown-lifecycle-footer"
        className={`mt-4 pt-3 border-t border-slate-800/60 flex items-center justify-between text-xs ${
          conflictMetrics.unknownLifecycleCount > 0 ? 'text-amber-400' : 'text-slate-500'
        }`}
      >
        <div className="flex items-center gap-1.5">
          {conflictMetrics.unknownLifecycleCount > 0 ? (
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          ) : (
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500/70" />
          )}
          <span>Unknown / Incomplete Lifecycle Records:</span>
        </div>
        <span
          data-testid="unknown-lifecycle-count"
          className="font-mono font-semibold"
        >
          {conflictMetrics.unknownLifecycleCount}
        </span>
      </div>
    </article>
  );
};
