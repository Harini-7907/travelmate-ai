import React, { useEffect, useState, useCallback } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Loader2,
  PieChart,
  RefreshCw,
  Users,
  Wallet,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../../services/api';
import { formatCurrencyAmount } from '../../types';
import type { TripBudgetSummaryResponse } from '../../types';

export interface BudgetSummaryPanelProps {
  tripId: string;
  currency?: string;
  refreshTrigger?: number;
  onOpenAnalytics?: () => void;
}

export const BudgetSummaryPanel: React.FC<BudgetSummaryPanelProps> = ({
  tripId,
  currency: initialCurrency,
  refreshTrigger,
  onOpenAnalytics,
}) => {
  const [budget, setBudget] = useState<TripBudgetSummaryResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [showParticipants, setShowParticipants] = useState<boolean>(false);

  const fetchBudget = useCallback(async () => {
    if (!tripId) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiClient.getTripBudget(tripId);
      setBudget(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message || 'Failed to load trip budget.');
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to load trip budget.');
      }
    } finally {
      setIsLoading(false);
    }
  }, [tripId]);

  useEffect(() => {
    fetchBudget();
  }, [fetchBudget, refreshTrigger]);

  const activeCurrency = budget?.currency || initialCurrency || 'EUR';

  // Format currency helpers
  const totalBudgetFormatted = formatCurrencyAmount(budget?.totalBudget, activeCurrency).formattedPrice;
  const spentFormatted = formatCurrencyAmount(
    budget?.totalScheduledExpenditure,
    activeCurrency
  ).formattedPrice;
  const remainingFormatted = formatCurrencyAmount(
    budget?.remainingGroupBudget,
    activeCurrency
  ).formattedPrice;
  const overBudgetFormatted = formatCurrencyAmount(
    budget?.groupOverBudgetAmount,
    activeCurrency
  ).formattedPrice;

  const isBreached = budget?.isGroupBudgetBreached ?? false;

  return (
    <div
      data-testid="budget-summary-panel"
      className="rounded-2xl border border-slate-800 bg-slate-900/70 p-3.5 sm:p-5 shadow-xl space-y-4 min-w-0 max-w-full overflow-hidden"
    >
      {/* Panel Header */}
      <div className="flex flex-col xs:flex-row xs:items-center justify-between gap-2 border-b border-slate-800/80 pb-3 min-w-0">
        <div className="flex items-center gap-2 min-w-0">
          <div className="rounded-lg bg-emerald-500/10 p-1.5 text-emerald-400 shrink-0">
            <Wallet className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-white truncate">Live Budget Summary</h3>
            <p className="text-[10px] sm:text-[11px] text-slate-400 truncate">
              100% deterministic Decimal splits &amp; headroom
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-start xs:self-auto">
          {onOpenAnalytics && (
            <button
              type="button"
              data-testid="war-room-budget-analytics-link"
              onClick={onOpenAnalytics}
              className="text-[11px] font-semibold text-brand-400 hover:text-brand-300 transition underline shrink-0"
              title="Open Detailed Decimal Ledger Audit"
            >
              Audit Ledger
            </button>
          )}

          <button
            type="button"
            data-testid="budget-refresh-btn"
            onClick={fetchBudget}
            disabled={isLoading}
            className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-400 hover:text-white transition disabled:opacity-50 shrink-0"
            title="Refresh budget calculations"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin text-emerald-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* Loading Skeleton */}
      {isLoading && !budget && (
        <div className="flex items-center justify-center py-6 text-slate-400">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-400 mr-2" />
          <span className="text-xs">Computing group budget headroom...</span>
        </div>
      )}

      {/* Error Alert */}
      {error && (
        <div
          data-testid="budget-error-banner"
          className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300 flex items-start gap-2"
        >
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-semibold text-rose-200">Budget Load Error</p>
            <p className="mt-0.5 text-rose-300/90">{error}</p>
          </div>
          <button
            type="button"
            onClick={fetchBudget}
            className="rounded bg-rose-500/20 px-2 py-0.5 text-[10px] font-semibold text-rose-200 hover:bg-rose-500/30 transition shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* Main Budget Data Cards */}
      {budget && (
        <div className="space-y-3">
          {/* Group Breach Warning Banner */}
          {isBreached && (
            <div
              data-testid="budget-breach-alert"
              className="rounded-xl border border-rose-500/40 bg-rose-500/15 p-3 text-xs text-rose-200 flex items-start gap-2"
            >
              <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-rose-100">Group Budget Breached!</p>
                <p className="text-rose-200/90 mt-0.5">
                  Scheduled expenditure exceeds group ceiling by{' '}
                  <span className="font-semibold text-white">{overBudgetFormatted}</span>.
                </p>
              </div>
            </div>
          )}

          {/* Key Metrics Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 min-w-0">
            {/* Total Budget */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-2.5 min-w-0 flex sm:block items-center justify-between sm:justify-start">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 block truncate">
                Total Budget
              </span>
              <span
                data-testid="budget-total-amount"
                className="text-xs sm:text-sm font-bold text-white block sm:mt-0.5 truncate"
                title={totalBudgetFormatted}
              >
                {totalBudgetFormatted}
              </span>
            </div>

            {/* Scheduled Spent */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-2.5 min-w-0 flex sm:block items-center justify-between sm:justify-start">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 block truncate">
                Scheduled
              </span>
              <span
                data-testid="budget-spent-amount"
                className="text-xs sm:text-sm font-bold text-amber-300 block sm:mt-0.5 truncate"
                title={spentFormatted}
              >
                {spentFormatted}
              </span>
            </div>

            {/* Remaining Headroom */}
            <div
              className={`rounded-xl border p-2.5 min-w-0 flex sm:block items-center justify-between sm:justify-start ${
                isBreached
                  ? 'border-rose-500/30 bg-rose-500/10'
                  : 'border-emerald-500/30 bg-emerald-500/10'
              }`}
            >
              <span
                className={`text-[10px] font-semibold uppercase tracking-wider block truncate ${
                  isBreached ? 'text-rose-300' : 'text-emerald-300'
                }`}
              >
                {isBreached ? 'Over Budget' : 'Remaining'}
              </span>
              <span
                data-testid="budget-remaining-amount"
                className={`text-xs sm:text-sm font-bold block sm:mt-0.5 truncate ${
                  isBreached ? 'text-rose-200' : 'text-emerald-200'
                }`}
                title={isBreached ? overBudgetFormatted : remainingFormatted}
              >
                {isBreached ? `-${overBudgetFormatted}` : remainingFormatted}
              </span>
            </div>
          </div>

          {/* Budget Metadata Bar */}
          <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] text-slate-400 pt-1 min-w-0">
            <span className="flex items-center gap-1 min-w-0">
              <PieChart className="h-3 w-3 text-slate-400 shrink-0" />
              <span className="truncate">Split: <strong className="text-slate-300 capitalize">{budget.allocationMethod}</strong></span>
            </span>
            <span className="flex items-center gap-1 min-w-0">
              <Users className="h-3 w-3 text-slate-400 shrink-0" />
              <span className="truncate">
                Participants: <strong className="text-slate-300">{budget.participantCount}</strong>
              </span>
            </span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300 shrink-0">
              {activeCurrency}
            </span>
          </div>

          {/* Participant Breakdown Accordion */}
          {budget.participants && budget.participants.length > 0 && (
            <div className="border-t border-slate-800/80 pt-2.5 min-w-0">
              <button
                type="button"
                data-testid="toggle-participants-breakdown-btn"
                onClick={() => setShowParticipants((prev) => !prev)}
                className="w-full flex items-center justify-between text-xs font-semibold text-slate-300 hover:text-white transition py-1"
              >
                <span className="flex items-center gap-1.5 min-w-0 truncate">
                  <Users className="h-3.5 w-3.5 text-brand-400 shrink-0" />
                  <span className="truncate">Participant Headroom ({budget.participants.length})</span>
                </span>
                {showParticipants ? (
                  <ChevronUp className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                )}
              </button>

              {showParticipants && (
                <div className="mt-2 space-y-1.5 max-h-48 overflow-y-auto pr-1 scrollbar-thin">
                  {budget.participants.map((p) => {
                    const pAllocated = formatCurrencyAmount(p.allocatedAmount, activeCurrency).formattedPrice;
                    const pCeiling = formatCurrencyAmount(p.personalBudgetCeiling, activeCurrency).formattedPrice;
                    const pRemaining = formatCurrencyAmount(p.remainingPersonalHeadroom, activeCurrency).formattedPrice;
                    const pOver = formatCurrencyAmount(p.overBudgetAmount, activeCurrency).formattedPrice;

                    return (
                      <div
                        key={p.userId}
                        data-testid="budget-participant-row"
                        className={`rounded-lg border p-2 text-xs flex flex-col xs:flex-row xs:items-center justify-between gap-1.5 transition ${
                          p.isPersonalBudgetBreached
                            ? 'border-rose-500/30 bg-rose-500/10'
                            : 'border-slate-800/80 bg-slate-950/40'
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className="font-semibold text-white truncate max-w-[140px]">
                              {p.displayName}
                            </span>
                            <span className="rounded bg-slate-800 px-1 py-0.2 text-[9px] font-mono text-slate-400 capitalize shrink-0">
                              {p.roomRole}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400 mt-0.5 truncate">
                            Allocated: {pAllocated} / Ceiling: {pCeiling}
                          </div>
                        </div>

                        <div className="shrink-0 self-start xs:self-auto">
                          {p.isPersonalBudgetBreached ? (
                            <span className="rounded-full bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                              +{pOver} over
                            </span>
                          ) : (
                            <span className="text-[11px] font-semibold text-emerald-400">
                              {pRemaining} left
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
