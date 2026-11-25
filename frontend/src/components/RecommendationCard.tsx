import React from 'react';
import { Clock, Loader2, Sparkles, Star, ThumbsDown, ThumbsUp } from 'lucide-react';
import type { RecommendationItem, VenueAffinity } from '../types';
import { formatPricePerPerson } from '../types';

export interface RecommendationCardProps {
  item: RecommendationItem;
  affinity: VenueAffinity;
  isSubmitting: boolean;
  currency?: string | null;
  onLike: (venueId: string) => void;
  onDislike: (venueId: string) => void;
}

export const RecommendationCard: React.FC<RecommendationCardProps> = ({
  item,
  affinity,
  isSubmitting,
  currency,
  onLike,
  onDislike,
}) => {
  const isLiked = affinity === 'liked';
  const isDisliked = affinity === 'disliked';
  const priceInfo = formatPricePerPerson(item.pricePerPerson, currency);

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-lg hover:border-slate-700 transition duration-200">
      <div className="space-y-3">
        {/* Header: Name, Category, Price, Rating */}
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-brand-400">
                {item.category}
              </span>
              {item.rating > 0 && (
                <span className="inline-flex items-center gap-1 rounded bg-amber-500/10 px-1.5 py-0.5 text-[11px] font-semibold text-amber-300">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                  <span>{item.rating.toFixed(1)}</span>
                </span>
              )}
            </div>
            <h3 className="text-base font-bold text-white leading-snug">{item.name}</h3>
          </div>

          <div className="text-right whitespace-nowrap">
            {priceInfo && (
              <span className="text-sm font-semibold text-emerald-400 font-mono">
                {priceInfo.formattedPrice}
                {!priceInfo.isCurrencyAvailable && (
                  <span className="text-[10px] text-amber-400/90 font-normal ml-1">
                    (currency unavailable)
                  </span>
                )}
                <span className="text-[10px] text-slate-400 font-normal"> / person</span>
              </span>
            )}
          </div>
        </div>

        {/* Dietary Badges & Operating Hours */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {item.dietaryTags && item.dietaryTags.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {item.dietaryTags.map((tag) => (
                <span
                  key={tag}
                  className="rounded-md bg-emerald-950/60 border border-emerald-500/20 px-1.5 py-0.5 text-[10px] font-medium text-emerald-400"
                >
                  {tag}
                </span>
              ))}
            </div>
          )}

          {item.hours && item.hours.open && item.hours.close && (
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-400 font-mono">
              <Clock className="h-3 w-3 text-slate-500" />
              <span>
                {item.hours.open} – {item.hours.close}
              </span>
            </span>
          )}
        </div>

        {/* Server Recommendation Reason */}
        <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3 text-xs">
          <div className="flex items-start gap-1.5 text-slate-300">
            <Sparkles className="h-3.5 w-3.5 text-brand-400 shrink-0 mt-0.5" />
            <p className="italic leading-relaxed text-[11px] text-slate-300">
              "{item.recommendationReason}"
            </p>
          </div>
        </div>

        {/* Score Breakdown Transparency */}
        <div className="flex flex-wrap items-center justify-between gap-1 border-t border-slate-800/60 pt-2 text-[10px] text-slate-400 font-mono">
          <span>
            Hybrid Score: <strong className="text-slate-200">{item.hybridScore.toFixed(3)}</strong>
          </span>
          <span className="text-slate-500">
            (Content {item.contentScore.toFixed(2)} · Collab {item.collaborativeScore.toFixed(2)})
          </span>
        </div>
      </div>

      {/* Interactive Affinity Controls (Like / Dislike) */}
      <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between gap-3">
        <span className="text-[11px] text-slate-400">Rate venue for group:</span>

        <div className="flex items-center gap-1.5">
          {/* Like Button */}
          <button
            type="button"
            onClick={() => onLike(item.venueId)}
            disabled={isSubmitting || isLiked}
            aria-label={`Like ${item.name}`}
            className={`inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-semibold transition ${
              isLiked
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm shadow-emerald-500/20 cursor-default'
                : 'border border-slate-800 bg-slate-900 text-slate-400 hover:border-emerald-500/40 hover:text-emerald-400 disabled:opacity-50'
            }`}
          >
            {isSubmitting && isLiked ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <ThumbsUp className={`h-3.5 w-3.5 ${isLiked ? 'fill-current' : ''}`} />
            )}
            <span>Like</span>
          </button>

          {/* Dislike Button */}
          <button
            type="button"
            onClick={() => onDislike(item.venueId)}
            disabled={isSubmitting || isDisliked}
            aria-label={`Dislike ${item.name}`}
            className={`inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-semibold transition ${
              isDisliked
                ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40 shadow-sm shadow-rose-500/20 cursor-default'
                : 'border border-slate-800 bg-slate-900 text-slate-400 hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50'
            }`}
          >
            {isSubmitting && isDisliked ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <ThumbsDown className={`h-3.5 w-3.5 ${isDisliked ? 'fill-current' : ''}`} />
            )}
            <span>Dislike</span>
          </button>
        </div>
      </div>
    </article>
  );
};
