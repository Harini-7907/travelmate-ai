import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Compass,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../services/api';
import type {
  DashboardTrip,
  RecommendationRailResponse,
  VenueAffinity,
} from '../types';
import { ConstraintFilterBar } from './ConstraintFilterBar';
import { RecommendationCard } from './RecommendationCard';
import { RejectionHighlightsModal } from './RejectionHighlightsModal';

export interface RecommendationRailProps {
  activeTrips?: DashboardTrip[];
  selectedTripId?: string;
  onSelectTripId?: (tripId: string) => void;
  currency?: string;
  className?: string;
}

export const RecommendationRail: React.FC<RecommendationRailProps> = ({
  activeTrips = [],
  selectedTripId,
  onSelectTripId,
  currency,
  className = '',
}) => {
  // 1. Active Trip Resolution
  const [internalTripId, setInternalTripId] = useState<string | null>(() => {
    if (selectedTripId) return selectedTripId;
    if (activeTrips.length === 1) return activeTrips[0].tripId;
    return null;
  });

  const activeTripId = selectedTripId !== undefined ? selectedTripId : internalTripId;

  // Active Trip Metadata
  const currentTrip = activeTrips.find((t) => t.tripId === activeTripId);
  const effectiveCurrency = currency ?? currentTrip?.currency;

  // 2. Query & Rail State
  const [selectedCategory, setSelectedCategory] = useState<string | undefined>(undefined);
  const [railData, setRailData] = useState<RecommendationRailResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // 3. User Feedback & Interaction State
  const [venueAffinities, setVenueAffinities] = useState<Record<string, VenueAffinity>>({});
  const [submittingVenues, setSubmittingVenues] = useState<Set<string>>(new Set());
  const [feedbackNotice, setFeedbackNotice] = useState<string | null>(null);
  const [showRejectionModal, setShowRejectionModal] = useState<boolean>(false);

  // 4. Stale-Response Protection Ref
  const requestSeqRef = useRef<number>(0);

  // Sync external selectedTripId if provided
  useEffect(() => {
    if (selectedTripId !== undefined) {
      setInternalTripId(selectedTripId);
    } else if (activeTrips.length === 1 && !internalTripId) {
      setInternalTripId(activeTrips[0].tripId);
    }
  }, [selectedTripId, activeTrips, internalTripId]);

  // Fetch recommendations with stale-response protection
  const fetchRecommendations = useCallback(
    async (tripId: string, category?: string, silent: boolean = false) => {
      const seq = ++requestSeqRef.current;

      if (!silent) {
        setLoading(true);
      } else {
        setIsRefreshing(true);
      }
      setError(null);

      try {
        const response = await apiClient.getRecommendations(tripId, {
          category,
          limit: 5,
          alpha: 0.6,
        });

        // Discard stale responses from previous trips or categories
        if (seq !== requestSeqRef.current) {
          return;
        }

        setRailData(response);
      } catch (err) {
        if (seq !== requestSeqRef.current) {
          return;
        }

        if (err instanceof ApiClientError) {
          if (err.status === 403) {
            setError('Access Denied: You are not an authorized member of this trip room.');
          } else if (err.status === 404) {
            setError('Trip not found or has been closed.');
          } else {
            setError(err.message || 'Failed to load recommendations.');
          }
        } else {
          setError('Network error while loading recommendations. Please retry.');
        }
      } finally {
        if (seq === requestSeqRef.current) {
          setLoading(false);
          setIsRefreshing(false);
        }
      }
    },
    []
  );

  // Load recommendations when activeTripId or selectedCategory changes
  useEffect(() => {
    if (!activeTripId) {
      setRailData(null);
      return;
    }
    fetchRecommendations(activeTripId, selectedCategory, false);
  }, [activeTripId, selectedCategory, fetchRecommendations]);

  // Handle explicit trip change
  const handleTripChange = (newTripId: string) => {
    if (onSelectTripId) {
      onSelectTripId(newTripId);
    }
    setInternalTripId(newTripId);
    setSelectedCategory(undefined);
    setVenueAffinities({});
    setError(null);
    setFeedbackNotice(null);
  };

  // Optimistic Like / Dislike Handler
  const handleRateVenue = async (venueId: string, liked: boolean) => {
    if (!activeTripId) return;

    const currentAffinity = venueAffinities[venueId] || null;
    const newAffinity: VenueAffinity = liked ? 'liked' : 'disliked';

    // Prevent duplicate submission if already in the target state
    if (currentAffinity === newAffinity || submittingVenues.has(venueId)) {
      return;
    }

    // 1. Optimistic Update
    setVenueAffinities((prev) => ({ ...prev, [venueId]: newAffinity }));
    setSubmittingVenues((prev) => new Set(prev).add(venueId));
    setFeedbackNotice(null);

    try {
      // 2. Submit interaction without client userId to prevent anti-spoofing rejection
      await apiClient.recordInteraction({
        tripId: activeTripId,
        venueId,
        liked,
      });

      setFeedbackNotice(`Feedback recorded! Preferences dynamically updated.`);

      // 3. Silent re-fetch to reflect dynamic re-ranking without layout jump
      fetchRecommendations(activeTripId, selectedCategory, true);
    } catch (err) {
      // 4. Rollback on failure
      setVenueAffinities((prev) => ({ ...prev, [venueId]: currentAffinity }));
      const msg = err instanceof ApiClientError ? err.message : 'Failed to save feedback.';
      setError(`Interaction failed: ${msg}`);
    } finally {
      setSubmittingVenues((prev) => {
        const next = new Set(prev);
        next.delete(venueId);
        return next;
      });
    }
  };

  // --------------------------------------------------------------------------
  // Scenario A: Zero Active Trips
  // --------------------------------------------------------------------------
  if (activeTrips.length === 0 && !activeTripId) {
    return (
      <section className={`rounded-2xl border border-slate-800 bg-slate-900/40 p-6 ${className}`}>
        <div className="flex items-center gap-2 text-sm font-bold text-white mb-2">
          <Sparkles className="h-4 w-4 text-brand-400" />
          <span>Recommended for Your Group</span>
        </div>
        <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-6 text-center space-y-2">
          <Compass className="mx-auto h-8 w-8 text-slate-500" />
          <h4 className="text-sm font-semibold text-slate-300">No Active Trip Selected</h4>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Create or join an active Trip Room to unlock personalized group recommendations blended from your travel preferences and room companions' feedback.
          </p>
        </div>
      </section>
    );
  }

  // --------------------------------------------------------------------------
  // Scenario B: Active Trip Selected
  // --------------------------------------------------------------------------
  return (
    <section className={`rounded-2xl border border-slate-800 bg-slate-900/40 p-6 space-y-5 ${className}`}>
      {/* Rail Header with Trip Selector & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-500/30 bg-brand-500/10 px-2.5 py-0.5 text-xs font-semibold text-brand-400">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Recommended for Your Group</span>
            </span>

            {isRefreshing && (
              <span className="inline-flex items-center gap-1 text-[11px] text-brand-400 font-mono animate-pulse">
                <RefreshCw className="h-3 w-3 animate-spin" />
                <span>Updating rankings...</span>
              </span>
            )}
          </div>

          <h2 className="text-lg font-bold text-white">
            {currentTrip
              ? `Personalized Picks: ${currentTrip.name}`
              : 'Trip Group Recommendations'}
          </h2>

          {currentTrip && (
            <p className="text-xs text-slate-400">
              Destination: <strong className="text-slate-200">{currentTrip.destination}</strong> ·{' '}
              {currentTrip.participantCount} active room members
            </p>
          )}
        </div>

        {/* Multiple Active Trip Selector */}
        {activeTrips.length > 1 && (
          <div className="flex items-center gap-2">
            <label htmlFor="active-trip-selector" className="text-xs font-medium text-slate-400">
              Trip:
            </label>
            <select
              id="active-trip-selector"
              value={activeTripId || ''}
              onChange={(e) => handleTripChange(e.target.value)}
              className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-200 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
            >
              {activeTrips.map((trip) => (
                <option key={trip.tripId} value={trip.tripId}>
                  {trip.name} ({trip.destination})
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Constraint Filter Bar */}
      <ConstraintFilterBar
        selectedCategory={selectedCategory}
        onSelectCategory={(cat) => setSelectedCategory(cat)}
        rejectedCount={railData?.rejectedCount || 0}
        onViewRejections={() => setShowRejectionModal(true)}
        destination={currentTrip?.destination || railData?.destination}
      />

      {/* Dismissible Feedback Notification */}
      {feedbackNotice && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300 flex items-center justify-between">
          <span>{feedbackNotice}</span>
          <button
            type="button"
            onClick={() => setFeedbackNotice(null)}
            className="text-[10px] text-emerald-400 hover:text-white ml-2 underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Error & Retry Banner */}
      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start justify-between gap-3">
          <div className="flex items-start gap-2">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
          {activeTripId && (
            <button
              type="button"
              onClick={() => fetchRecommendations(activeTripId, selectedCategory, false)}
              className="rounded-lg bg-rose-600 px-3 py-1 text-xs font-semibold text-white hover:bg-rose-500 transition shrink-0"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Loading Skeletons */}
      {loading && !railData && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-64 rounded-2xl border border-slate-800 bg-slate-900/40 p-5 animate-pulse flex flex-col justify-between"
            >
              <div className="space-y-3">
                <div className="h-4 w-24 rounded bg-slate-800" />
                <div className="h-5 w-40 rounded bg-slate-800" />
                <div className="h-16 rounded bg-slate-800/60" />
              </div>
              <div className="h-8 rounded bg-slate-800" />
            </div>
          ))}
        </div>
      )}

      {/* Recommendation Cards Grid */}
      {!loading && railData && railData.items.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {railData.items.map((item) => (
            <RecommendationCard
              key={item.venueId}
              item={item}
              affinity={venueAffinities[item.venueId] || null}
              isSubmitting={submittingVenues.has(item.venueId)}
              currency={effectiveCurrency}
              onLike={(vid) => handleRateVenue(vid, true)}
              onDislike={(vid) => handleRateVenue(vid, false)}
            />
          ))}
        </div>
      )}

      {/* Empty State: Zero Eligible Venues for Category */}
      {!loading && railData && railData.items.length === 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-8 text-center space-y-3">
          <AlertCircle className="mx-auto h-7 w-7 text-amber-400/80" />
          <h4 className="text-sm font-semibold text-white">
            No Recommended Venues Available
          </h4>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            {selectedCategory
              ? `No candidate venues for category '${selectedCategory}' passed your group's hard budget and dietary constraints.`
              : "No candidate venues in this destination passed your group's hard constraints."}
          </p>
          {selectedCategory && (
            <button
              type="button"
              onClick={() => setSelectedCategory(undefined)}
              className="rounded-xl border border-brand-500/30 bg-brand-500/10 px-4 py-2 text-xs font-semibold text-brand-300 hover:bg-brand-500/20 transition"
            >
              Clear Category Filter
            </button>
          )}
        </div>
      )}

      {/* Rejection Highlights Modal */}
      <RejectionHighlightsModal
        isOpen={showRejectionModal}
        onClose={() => setShowRejectionModal(false)}
        highlights={railData?.rejectionHighlights || []}
        destination={currentTrip?.destination || railData?.destination}
      />
    </section>
  );
};
