/**
 * TRAVELMATE AI — AI Concierge Usage & Latency Analytics Card
 *
 * Displays authoritative volume of actual user-submitted AI Concierge questions,
 * unique question askers, average response latency, and categorized question distributions.
 */

import React from 'react';
import { Bot, HelpCircle, Info, Sparkles, Timer, Users } from 'lucide-react';
import type { AIConciergeUsageMetrics } from '../../types';

export interface AIConciergeUsageCardProps {
  usage: AIConciergeUsageMetrics;
  className?: string;
}

export const AIConciergeUsageCard: React.FC<AIConciergeUsageCardProps> = ({
  usage,
  className = '',
}) => {
  const categoryEntries = Object.entries(usage.categoriesQueried || {}).sort(
    ([, countA], [, countB]) => countB - countA
  );

  const totalCategorizedQuestions = categoryEntries.reduce((sum, [, count]) => sum + count, 0);

  return (
    <article
      aria-label="AI Concierge Performance and Usage Metrics"
      className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm flex flex-col justify-between ${className}`}
    >
      <div className="space-y-5">
        {/* Card Header */}
        <div className="flex items-center gap-2.5 border-b border-slate-800 pb-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-500/10 border border-sky-500/30 text-sky-400">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-white leading-tight">
              AI Concierge Performance
            </h3>
            <p className="text-xs text-slate-400">Grounded RAG assistance volume and latency</p>
          </div>
        </div>

        {/* Primary Metric Tiles */}
        <div className="grid gap-3 sm:grid-cols-3">
          {/* Total Questions */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Total Questions</span>
              <Sparkles className="h-3.5 w-3.5 text-sky-400" />
            </div>
            <div
              data-testid="ai-total-questions"
              className="text-2xl font-bold font-mono text-white"
            >
              {usage.totalUserQuestions}
            </div>
            <div className="text-[11px] text-slate-400">Submitted by room members</div>
          </div>

          {/* Unique Askers */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Unique Askers</span>
              <Users className="h-3.5 w-3.5 text-brand-400" />
            </div>
            <div
              data-testid="ai-unique-askers"
              className="text-2xl font-bold font-mono text-brand-400"
            >
              {usage.uniqueQuestionAskers}
            </div>
            <div className="text-[11px] text-slate-400">Engaged trip participants</div>
          </div>

          {/* Avg Latency */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-1">
            <div className="flex items-center justify-between text-xs font-medium text-slate-400">
              <span>Avg Latency</span>
              <Timer className="h-3.5 w-3.5 text-emerald-400" />
            </div>
            <div
              data-testid="ai-avg-latency"
              className="text-2xl font-bold font-mono text-emerald-400"
            >
              {typeof usage.avgResponseLatencyMs === 'number'
                ? `${usage.avgResponseLatencyMs.toFixed(1)} ms`
                : 'N/A'}
            </div>
            <div className="text-[11px] text-slate-400">Average RAG response speed</div>
          </div>
        </div>

        {/* Categories Queried Breakdown */}
        <div className="space-y-2.5">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <HelpCircle className="h-3.5 w-3.5 text-slate-500" />
            <span>Question Topics Queried</span>
          </h4>

          {usage.totalUserQuestions === 0 ? (
            <div
              data-testid="ai-empty-questions-state"
              className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-4 text-center text-xs text-slate-400"
            >
              No AI Concierge questions asked yet during this trip session.
            </div>
          ) : categoryEntries.length === 0 ? (
            <div
              data-testid="ai-empty-categories-state"
              className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-4 text-center text-xs text-slate-400"
            >
              No categorized questions recorded.
            </div>
          ) : (
            <div data-testid="ai-categories-list" className="space-y-2">
              {categoryEntries.map(([category, count]) => {
                const percentage =
                  totalCategorizedQuestions > 0
                    ? Math.round((count / totalCategorizedQuestions) * 100)
                    : 0;

                return (
                  <div key={category} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-300 capitalize">{category}</span>
                      <span className="font-mono text-slate-400">
                        {count} ({percentage}%)
                      </span>
                    </div>
                    <div
                      role="progressbar"
                      aria-label={`Category ${category} questions`}
                      aria-valuenow={percentage}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="h-2 w-full rounded-full bg-slate-800 overflow-hidden"
                    >
                      <div
                        className="h-full rounded-full bg-sky-500 transition-all duration-300"
                        style={{ width: `${Math.min(100, Math.max(0, percentage))}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Technical Footnote: Deduplication Method */}
      <div className="mt-4 pt-3 border-t border-slate-800/60 flex items-center gap-1.5 text-[10px] text-slate-500 font-mono">
        <Info className="h-3 w-3 shrink-0 text-slate-600" />
        <span data-testid="ai-deduplication-footnote">
          Deduplication Method: {usage.deduplicationMethod}
        </span>
      </div>
    </article>
  );
};
