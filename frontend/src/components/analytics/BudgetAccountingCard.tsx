/**
 * TRAVELMATE AI — Comprehensive Budget Accounting & Allocation Card
 *
 * Displays authoritative planned vs recorded expenditure, remaining headroom,
 * group breach status, and participant split allocations.
 */

import React from 'react';
import { AlertCircle, CheckCircle2, Users, Wallet } from 'lucide-react';
import type { BudgetAccounting, ParticipantBudgetBreakdown } from '../../types';
import { formatCurrencyAmount } from '../../types';

export interface BudgetAccountingCardProps {
  budget: BudgetAccounting;
  currency?: string | null;
  className?: string;
}

export const BudgetAccountingCard: React.FC<BudgetAccountingCardProps> = ({
  budget,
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

  const formatWeightShare = (share: number): string => {
    if (typeof share !== 'number' || isNaN(share)) return '0%';
    return `${(share * 100).toFixed(1).replace(/\.0$/, '')}%`;
  };

  return (
    <article
      aria-label="Budget Accounting and Split Allocations"
      className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm flex flex-col justify-between ${className}`}
    >
      <div className="space-y-5">
        {/* Card Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
              <Wallet className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white leading-tight">
                Budget Accounting &amp; Split Allocations
              </h3>
              <p className="text-xs text-slate-400">
                Authoritative expenditure, planned variance, and personal headroom
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span
              data-testid="budget-allocation-method"
              className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300 font-medium"
            >
              Method: <strong className="text-slate-100">{budget.allocationMethod || 'N/A'}</strong>
            </span>
          </div>
        </div>

        {/* Financial Headline Cards */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {/* Total Budget */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Total Trip Budget</div>
            <div
              data-testid="total-trip-budget"
              className="text-xl font-bold font-mono text-white"
            >
              {renderMoney(budget.totalTripBudget)}
            </div>
            <div className="text-[11px] text-slate-400">Agreed group limit</div>
          </div>

          {/* Planned Expenditure */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Planned Spending</div>
            <div
              data-testid="planned-expenditure"
              className="text-xl font-bold font-mono text-sky-400"
            >
              {renderMoney(budget.plannedExpenditure)}
            </div>
            <div className="text-[11px] text-slate-400">Estimated from itinerary</div>
          </div>

          {/* Recorded Expenditure */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Recorded Spending</div>
            <div
              data-testid="recorded-expenditure"
              className="text-xl font-bold font-mono text-amber-300"
            >
              {renderMoney(budget.recordedExpenditure)}
            </div>
            <div className="text-[11px] text-slate-400">Booked budget records</div>
          </div>

          {/* Allocated Expenditure */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="text-xs font-medium text-slate-400">Allocated Spending</div>
            <div
              data-testid="allocated-expenditure"
              className="text-xl font-bold font-mono text-purple-300"
            >
              {renderMoney(budget.allocatedExpenditure)}
            </div>
            <div className="text-[11px] text-slate-400">Sum of participant splits</div>
          </div>

          {/* Remaining Headroom */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1 sm:col-span-2 lg:col-span-1">
            <div className="text-xs font-medium text-slate-400">Group Headroom</div>
            <div
              data-testid="remaining-group-budget"
              className={`text-xl font-bold font-mono ${
                budget.isGroupBudgetBreached ? 'text-rose-400' : 'text-emerald-400'
              }`}
            >
              {renderMoney(budget.remainingGroupBudget)}
            </div>
            <div className="text-[11px] text-slate-400">
              {budget.isGroupBudgetBreached ? 'Deficit amount' : 'Available balance'}
            </div>
          </div>
        </div>

        {/* Group Breach or Health Banner (with unconditional planned-vs-recorded variance display) */}
        {budget.isGroupBudgetBreached ? (
          <div
            data-testid="group-budget-breach-banner"
            className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs text-rose-300"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
              <div>
                <span className="font-bold text-rose-200">Group Budget Breached:</span> Recorded
                spending exceeds group limit by{' '}
                <strong data-testid="group-over-budget-amount" className="font-mono text-white">
                  {renderMoney(budget.groupOverBudgetAmount)}
                </strong>.
              </div>
            </div>
            <div
              data-testid="planned-vs-recorded-variance"
              className="text-[11px] font-mono text-rose-200 bg-rose-950/50 border border-rose-500/30 px-2.5 py-1 rounded-lg"
            >
              Planned vs Recorded Variance: {renderMoney(budget.plannedVsRecordedVariance)}
            </div>
          </div>
        ) : (
          <div
            data-testid="group-budget-healthy-banner"
            className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 flex flex-wrap items-center justify-between gap-3 text-xs text-emerald-300"
          >
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
              <span>Within group budget limits.</span>
            </div>
            <div
              data-testid="planned-vs-recorded-variance"
              className="text-[11px] text-emerald-400 font-mono bg-emerald-950/50 border border-emerald-500/30 px-2.5 py-1 rounded-lg"
            >
              Planned vs Recorded Variance: {renderMoney(budget.plannedVsRecordedVariance)}
            </div>
          </div>
        )}

        {/* Participant Split Table */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <Users className="h-3.5 w-3.5 text-slate-500" />
              <span>
                Participant Allocation Breakdown (
                <span data-testid="participant-count-badge">{budget.participantCount}</span> travelers)
              </span>
            </h4>
          </div>

          {!budget.participants || budget.participants.length === 0 ? (
            <div
              data-testid="empty-participants-state"
              className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-6 text-center text-xs text-slate-400"
            >
              No participant budget allocations recorded.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table
                data-testid="participant-budget-table"
                className="w-full text-left text-xs border border-slate-800 rounded-xl overflow-hidden"
              >
                <thead className="bg-slate-950/80 text-[11px] font-semibold text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2.5 px-3">Participant</th>
                    <th className="py-2.5 px-2 text-center">Role</th>
                    <th className="py-2.5 px-2 text-center">Share</th>
                    <th className="py-2.5 px-3 text-right">Allocated</th>
                    <th className="py-2.5 px-3 text-right">Ceiling</th>
                    <th className="py-2.5 px-3 text-right">Headroom</th>
                    <th className="py-2.5 px-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 bg-slate-900/40 font-mono">
                  {budget.participants.map((p: ParticipantBudgetBreakdown) => (
                    <tr key={p.userId} data-testid={`participant-row-${p.userId}`}>
                      <td className="py-2.5 px-3 font-sans font-medium text-slate-200">
                        {p.displayName || p.userId}
                      </td>
                      <td className="py-2.5 px-2 text-center font-sans">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-300">
                          {p.roomRole}
                        </span>
                      </td>
                      <td className="py-2.5 px-2 text-center text-slate-300">
                        {formatWeightShare(p.weightShare)}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-100 font-semibold">
                        {renderMoney(p.allocatedAmount)}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300">
                        {renderMoney(p.personalBudgetCeiling)}
                      </td>
                      <td
                        className={`py-2.5 px-3 text-right font-semibold ${
                          p.isPersonalBudgetBreached ? 'text-rose-400' : 'text-emerald-400'
                        }`}
                      >
                        {renderMoney(p.remainingPersonalHeadroom)}
                      </td>
                      <td className="py-2.5 px-3 text-right font-sans">
                        {p.isPersonalBudgetBreached ? (
                          <span
                            data-testid={`participant-breached-${p.userId}`}
                            className="inline-flex items-center gap-1 rounded bg-rose-500/10 border border-rose-500/30 px-2 py-0.5 text-[10px] font-semibold text-rose-300"
                          >
                            Breached (+{renderMoney(p.overBudgetAmount)})
                          </span>
                        ) : (
                          <span
                            data-testid={`participant-healthy-${p.userId}`}
                            className="inline-flex items-center gap-1 text-[11px] text-emerald-400"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Within Limit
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
    </article>
  );
};
