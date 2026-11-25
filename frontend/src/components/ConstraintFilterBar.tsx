import React from 'react';
import { Filter, Lock, ShieldAlert } from 'lucide-react';

export interface ConstraintFilterBarProps {
  selectedCategory?: string;
  onSelectCategory: (category?: string) => void;
  rejectedCount?: number;
  onViewRejections?: () => void;
  destination?: string;
}

const CATEGORIES = [
  { label: 'All Categories', value: undefined },
  { label: 'Dinner', value: 'dinner' },
  { label: 'Tour', value: 'tour' },
  { label: 'Lunch', value: 'lunch' },
  { label: 'Nightlife', value: 'nightlife' },
  { label: 'Culture', value: 'culture' },
] as const;

export const ConstraintFilterBar: React.FC<ConstraintFilterBarProps> = ({
  selectedCategory,
  onSelectCategory,
  rejectedCount = 0,
  onViewRejections,
  destination,
}) => {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Category Filter Chips */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="flex items-center gap-1 text-xs font-medium text-slate-400 mr-1">
            <Filter className="h-3 w-3" />
            <span>Category:</span>
          </span>
          {CATEGORIES.map((cat) => {
            const isActive =
              cat.value === undefined
                ? selectedCategory === undefined
                : selectedCategory?.toLowerCase() === cat.value.toLowerCase();

            return (
              <button
                key={cat.label}
                type="button"
                onClick={() => onSelectCategory(cat.value)}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  isActive
                    ? 'bg-brand-600 text-white shadow-sm shadow-brand-600/30'
                    : 'border border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                }`}
              >
                {cat.label}
              </button>
            );
          })}
        </div>

        {/* Server Hard Constraints & Rejections Status */}
        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-[11px] text-slate-400"
            title="Hard constraints are enforced on the backend based on group members' budgets and dietary requirements"
          >
            <Lock className="h-3 w-3 text-brand-400" />
            <span>Group Budget &amp; Diet Enforced</span>
          </div>

          {rejectedCount > 0 && onViewRejections && (
            <button
              type="button"
              onClick={onViewRejections}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-300 hover:bg-amber-500/20 transition"
              title="Click to view candidate venues excluded by server hard constraints"
            >
              <ShieldAlert className="h-3 w-3 text-amber-400" />
              <span>{rejectedCount} Excluded by Constraints</span>
            </button>
          )}
        </div>
      </div>

      {destination && (
        <p className="text-[11px] text-slate-500">
          Showing hybrid recommendations grounded in {destination} destination catalog. Hard constraints strictly filter candidates before scoring.
        </p>
      )}
    </div>
  );
};
