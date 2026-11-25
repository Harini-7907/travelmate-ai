/**
 * TRAVELMATE AI — Travel Preference Profile Card
 *
 * Visualizes user's travel preferences aggregated deterministically from profile
 * and interaction history:
 * - Budget Ceiling & Dietary Restrictions
 * - Interaction Counts (Total, Positive Likes, Negative Dislikes)
 * - Ranked Favored & Disliked Categories
 * - Detailed Category Affinities with net score and +/- breakdowns
 */

import React from 'react';
import {
  Heart,
  PieChart,
  Tag,
  ThumbsDown,
  ThumbsUp,
  User,
  Utensils,
  Wallet,
} from 'lucide-react';
import { TravelPreferenceProfile } from '../types';

interface PreferenceProfileCardProps {
  profile: TravelPreferenceProfile;
}

export const PreferenceProfileCard: React.FC<PreferenceProfileCardProps> = ({ profile }) => {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-xl backdrop-blur-sm">
      {/* User Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500/20 to-brand-700/20 border border-brand-500/30 text-brand-400">
            <User className="h-6 w-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-bold text-white">{profile.displayName}</h2>
              <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-300">
                {profile.role}
              </span>
            </div>
            <p className="text-xs text-slate-400">{profile.email}</p>
          </div>
        </div>

        {/* Global Budget & System ID */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2">
            <Wallet className="h-4 w-4 text-emerald-400" />
            <div>
              <div className="text-[10px] font-medium uppercase text-slate-400">Personal Ceiling</div>
              <div className="text-sm font-bold text-white">
                {profile.currency} {Number(profile.budgetCeiling).toLocaleString(undefined, { minimumFractionDigits: 2 })}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Preferences Grid */}
      <div className="mt-5 grid gap-5 md:grid-cols-3">
        {/* Dietary Preferences */}
        <div className="space-y-2 rounded-xl border border-slate-800/80 bg-slate-950/40 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <Utensils className="h-3.5 w-3.5 text-brand-400" />
            <span>Dietary Restrictions</span>
          </div>
          <div className="flex flex-wrap gap-1.5 pt-1">
            {profile.dietaryTags && profile.dietaryTags.length > 0 ? (
              profile.dietaryTags.map((tag) => (
                <span
                  key={tag}
                  className="rounded-lg border border-brand-500/30 bg-brand-500/10 px-2.5 py-1 text-xs font-medium text-brand-300 capitalize"
                >
                  {tag}
                </span>
              ))
            ) : (
              <span className="text-xs text-slate-500 italic">No dietary restrictions specified</span>
            )}
          </div>
        </div>

        {/* Interaction Metrics */}
        <div className="space-y-2 rounded-xl border border-slate-800/80 bg-slate-950/40 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <PieChart className="h-3.5 w-3.5 text-sky-400" />
            <span>Interaction History</span>
          </div>
          <div className="grid grid-cols-3 gap-2 pt-1 text-center">
            <div className="rounded-lg bg-slate-900/80 p-2">
              <span className="block text-xs font-bold text-white">{profile.totalInteractions}</span>
              <span className="text-[10px] text-slate-400">Total</span>
            </div>
            <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-2">
              <span className="block text-xs font-bold text-emerald-400 flex items-center justify-center gap-1">
                <ThumbsUp className="h-3 w-3" />
                {profile.positiveInteractions}
              </span>
              <span className="text-[10px] text-emerald-300">Likes</span>
            </div>
            <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 p-2">
              <span className="block text-xs font-bold text-rose-400 flex items-center justify-center gap-1">
                <ThumbsDown className="h-3 w-3" />
                {profile.negativeInteractions}
              </span>
              <span className="text-[10px] text-rose-300">Dislikes</span>
            </div>
          </div>
        </div>

        {/* Favored & Disliked Summary */}
        <div className="space-y-2 rounded-xl border border-slate-800/80 bg-slate-950/40 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <Heart className="h-3.5 w-3.5 text-rose-400" />
            <span>Category Sentiment</span>
          </div>
          <div className="space-y-1.5 pt-1 text-xs">
            <div>
              <span className="text-[10px] font-medium text-slate-400 block mb-1">Favored:</span>
              <div className="flex flex-wrap gap-1">
                {profile.favoredCategories && profile.favoredCategories.length > 0 ? (
                  profile.favoredCategories.map((c) => (
                    <span
                      key={c}
                      className="rounded bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.5 text-[11px] font-medium text-emerald-300 capitalize"
                    >
                      {c}
                    </span>
                  ))
                ) : (
                  <span className="text-[11px] text-slate-500 italic">None yet</span>
                )}
              </div>
            </div>
            <div>
              <span className="text-[10px] font-medium text-slate-400 block mb-1">Disliked:</span>
              <div className="flex flex-wrap gap-1">
                {profile.dislikedCategories && profile.dislikedCategories.length > 0 ? (
                  profile.dislikedCategories.map((c) => (
                    <span
                      key={c}
                      className="rounded bg-rose-500/15 border border-rose-500/30 px-1.5 py-0.5 text-[11px] font-medium text-rose-300 capitalize"
                    >
                      {c}
                    </span>
                  ))
                ) : (
                  <span className="text-[11px] text-slate-500 italic">None</span>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Detailed Category Affinities Breakdown */}
      {profile.categoryAffinities && profile.categoryAffinities.length > 0 && (
        <div className="mt-5 border-t border-slate-800/80 pt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3 flex items-center gap-1.5">
            <Tag className="h-3.5 w-3.5 text-slate-500" />
            <span>Category Affinity Breakdown</span>
          </h4>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {profile.categoryAffinities.map((aff) => {
              const netIsPositive = aff.netScore > 0;
              const netIsNegative = aff.netScore < 0;
              return (
                <div
                  key={aff.category}
                  className="flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-950/60 px-3 py-2 text-xs"
                >
                  <span className="font-medium text-slate-200 capitalize">{aff.category}</span>
                  <div className="flex items-center gap-2 font-mono text-[11px]">
                    <span className="text-emerald-400">+{aff.positiveCount}</span>
                    <span className="text-slate-600">/</span>
                    <span className="text-rose-400">-{aff.negativeCount}</span>
                    <span
                      className={`ml-1 rounded px-1.5 py-0.5 font-bold ${
                        netIsPositive
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : netIsNegative
                          ? 'bg-rose-500/20 text-rose-300'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      Net {aff.netScore > 0 ? `+${aff.netScore}` : aff.netScore}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
