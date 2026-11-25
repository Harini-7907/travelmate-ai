/**
 * TRAVELMATE AI — Verifiable 100% Decimal Reconciliation Audit Ledger Card
 *
 * Displays authoritative financial audit status (RECONCILED, VARIANCE_DETECTED, INCOMPLETE_RECORDS),
 * exact Decimal variances, audit timestamp, and itemized discrepancy IDs.
 */

import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  Layers,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import type { LedgerAuditReceipt, ReconciliationStatus } from '../../types';
import { formatCurrencyAmount } from '../../types';

export interface LedgerReconciliationCardProps {
  audit: LedgerAuditReceipt;
  currency?: string | null;
  className?: string;
}

export const LedgerReconciliationCard: React.FC<LedgerReconciliationCardProps> = ({
  audit,
  currency,
  className = '',
}) => {
  const renderMoney = (amount?: number | null) => {
    const res = formatCurrencyAmount(amount, currency);
    if (!res.isAmountAvailable) {
      return (
        <span data-testid="amount-unavailable" className="text-slate-400 font-normal">
          {res.formattedPrice}
        </span>
      );
    }
    return (
      <span>
        {res.formattedPrice}
        {!res.isCurrencyAvailable && (
          <span
            data-testid="currency-unavailable-flag"
            className="text-[10px] text-amber-400 font-normal ml-1"
          >
            (currency unavailable)
          </span>
        )}
      </span>
    );
  };

  const formatTimestamp = (isoString?: string | null): string => {
    if (!isoString) return 'N/A';
    try {
      const d = new Date(isoString);
      return `${d.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })} UTC`;
    } catch {
      return isoString;
    }
  };

  // Status-driven styling and narrative
  const getStatusConfig = (status: ReconciliationStatus, isReconciled: boolean) => {
    switch (status) {
      case 'RECONCILED':
        return {
          label: 'RECONCILED',
          badgeClass: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
          icon: <ShieldCheck className="h-4 w-4 text-emerald-400" />,
          narrative: 'Audit Verified — 100% exact Decimal reconciliation balanced.',
          panelClass: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
        };
      case 'VARIANCE_DETECTED':
        return {
          label: 'VARIANCE_DETECTED',
          badgeClass: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
          icon: <AlertCircle className="h-4 w-4 text-rose-400" />,
          narrative: 'Reconciliation Variance Detected — Recorded vs allocated expenditure mismatch.',
          panelClass: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
        };
      case 'INCOMPLETE_RECORDS':
        return {
          label: 'INCOMPLETE_RECORDS',
          badgeClass: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
          icon: <AlertTriangle className="h-4 w-4 text-amber-400" />,
          narrative: 'Audit Incomplete — Missing, unpriced, or unallocated planning items detected.',
          panelClass: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
        };
      default:
        return {
          label: status || (isReconciled ? 'RECONCILED' : 'UNRECONCILED'),
          badgeClass: 'border-slate-700 bg-slate-800 text-slate-300',
          icon: isReconciled ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          ) : (
            <HelpCircle className="h-4 w-4 text-slate-400" />
          ),
          narrative: isReconciled
            ? 'Audit status indicates balanced records.'
            : 'Audit status indicates pending reconciliation.',
          panelClass: 'border-slate-800 bg-slate-950/60 text-slate-300',
        };
    }
  };

  const statusConfig = getStatusConfig(audit.reconciliationStatus, audit.isReconciled);

  // Collect Discrepancy Categories
  const discrepancyCategories = [
    { label: 'Unrecorded Itinerary Items', ids: audit.unrecordedItemIds || [], testId: 'unrecorded-items' },
    { label: 'Unpriced Itinerary Items', ids: audit.unpricedItemIds || [], testId: 'unpriced-items' },
    { label: 'Unallocated Budget Records', ids: audit.unallocatedRecordIds || [], testId: 'unallocated-records' },
    { label: 'Inconsistent Records', ids: audit.inconsistentRecordIds || [], testId: 'inconsistent-records' },
    { label: 'Orphaned Budget Splits', ids: audit.orphanedSplitIds || [], testId: 'orphaned-splits' },
  ];

  const totalDiscrepancies = discrepancyCategories.reduce((acc, cat) => acc + cat.ids.length, 0);

  return (
    <article
      aria-label="Verifiable 100% Decimal Reconciliation Audit Ledger"
      className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm flex flex-col justify-between ${className}`}
    >
      <div className="space-y-5">
        {/* Card Header & Primary Status Badge */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
              <Scale className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white leading-tight">
                100% Decimal Reconciliation Audit
              </h3>
              <p className="text-xs text-slate-400">
                Mathematical double-entry ledger verification
              </p>
            </div>
          </div>

          {/* Primary Status Indicator */}
          <span
            data-testid="reconciliation-status-badge"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold uppercase tracking-wider font-mono ${statusConfig.badgeClass}`}
          >
            {statusConfig.icon}
            {statusConfig.label}
          </span>
        </div>

        {/* Narrative & Secondary Accuracy Banner */}
        <div
          data-testid="reconciliation-narrative-panel"
          className={`rounded-xl border p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs ${statusConfig.panelClass}`}
        >
          <div className="flex items-center gap-2">
            <span>{statusConfig.narrative}</span>
          </div>

          <div
            data-testid="reconciliation-accuracy-secondary"
            className="text-[11px] font-mono font-medium opacity-90"
          >
            Verification Accuracy: {audit.reconciliationAccuracyPct.toFixed(1)}%
          </div>
        </div>

        {/* Authoritative Audit Headline Numbers Grid (3 Expenditure Totals + 2 Invariant Variances) */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {/* 1. Recorded Expenditure */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Recorded Expenditure</div>
            <div
              data-testid="audit-recorded-expenditure"
              className="text-xl font-bold font-mono text-amber-300"
            >
              {renderMoney(audit.recordedExpenditure)}
            </div>
            <div className="text-[11px] text-slate-400">Booked budget records</div>
          </div>

          {/* 2. Allocated Expenditure */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Allocated Expenditure</div>
            <div
              data-testid="audit-allocated-expenditure"
              className="text-xl font-bold font-mono text-purple-300"
            >
              {renderMoney(audit.allocatedExpenditure)}
            </div>
            <div className="text-[11px] text-slate-400">Total active split assignments</div>
          </div>

          {/* 3. Participant Allocations Total */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Participant Split Total</div>
            <div
              data-testid="audit-participant-allocations-total"
              className="text-xl font-bold font-mono text-white"
            >
              {renderMoney(audit.participantAllocationsTotal)}
            </div>
            <div className="text-[11px] text-slate-400">Sum across all participants</div>
          </div>

          {/* 4. Recorded vs Allocated Variance (Primary Invariant) */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Recorded-Allocated Variance</div>
            <div
              data-testid="variance-recorded-allocated"
              className={`text-xl font-bold font-mono ${
                typeof audit.recordedAllocatedVariance === 'number' && audit.recordedAllocatedVariance !== 0
                  ? 'text-rose-400'
                  : typeof audit.recordedAllocatedVariance === 'number'
                  ? 'text-emerald-400'
                  : 'text-slate-400'
              }`}
            >
              {renderMoney(audit.recordedAllocatedVariance)}
            </div>
            <div className="text-[11px] text-slate-400">Recorded vs split allocation delta</div>
          </div>

          {/* 5. Allocated vs Participant Variance (Primary Invariant) */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1 sm:col-span-2 lg:col-span-1">
            <div className="text-xs font-medium text-slate-400">Allocated-Participant Variance</div>
            <div
              data-testid="variance-allocated-participant"
              className={`text-xl font-bold font-mono ${
                typeof audit.allocatedParticipantVariance === 'number' && audit.allocatedParticipantVariance !== 0
                  ? 'text-rose-400'
                  : typeof audit.allocatedParticipantVariance === 'number'
                  ? 'text-emerald-400'
                  : 'text-slate-400'
              }`}
            >
              {renderMoney(audit.allocatedParticipantVariance)}
            </div>
            <div className="text-[11px] text-slate-400">Sum of participant splits delta</div>
          </div>
        </div>

        {/* Itemized Discrepancy Lists */}
        <div className="space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <Layers className="h-3.5 w-3.5 text-slate-500" />
              <span>Ledger Discrepancy Audit ({totalDiscrepancies} records flagged)</span>
            </span>
          </h4>

          {totalDiscrepancies === 0 ? (
            <div
              data-testid="zero-discrepancies-banner"
              className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 flex items-center gap-2 text-xs text-emerald-300"
            >
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
              <span>
                0 Unrecorded Items · 0 Unpriced Items · 0 Unallocated Records · 0 Inconsistent Records · 0 Orphaned Splits
              </span>
            </div>
          ) : (
            <div className="space-y-2.5">
              {discrepancyCategories.map((category) => {
                if (category.ids.length === 0) return null;
                return (
                  <div
                    key={category.label}
                    data-testid={`discrepancy-category-${category.testId}`}
                    className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-amber-200">
                        {category.label} ({category.ids.length})
                      </span>
                      <span className="text-[10px] text-amber-400/80 font-mono">
                        Authoritative IDs
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {category.ids.map((id) => (
                        <code
                          key={id}
                          data-testid={`discrepancy-id-${id}`}
                          className="rounded bg-slate-950 border border-amber-500/30 px-2 py-0.5 text-xs font-mono text-amber-300 select-all"
                        >
                          {id}
                        </code>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Audit Timestamp Footer */}
      <div className="mt-4 pt-3 border-t border-slate-800/60 flex items-center justify-between text-[11px] text-slate-500">
        <div className="flex items-center gap-1.5 font-mono">
          <Clock className="h-3 w-3 shrink-0" />
          <span data-testid="audit-generated-timestamp">
            Audit generated: {formatTimestamp(audit.auditTimestamp)}
          </span>
        </div>
        <div className="font-mono text-[10px] text-slate-600">
          Double-Entry Decimal Invariant
        </div>
      </div>
    </article>
  );
};
