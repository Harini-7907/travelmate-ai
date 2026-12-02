/**
 * TRAVELMATE AI — User Dashboard & Trip War Room Command Center
 *
 * Implements PRD Section 6.3 & FR-3.1:
 * - Deterministic Travel Preference Profile (Dietary, Budget, Favored/Disliked, Net Affinities)
 * - Categorized Trips: Active, Past, Finalized with real-time status & room roles
 * - Single-Click Quick Rejoin issuing fresh single-use WebSocket tickets
 * - Loading Skeletons, First-Time Empty States, Category Empty States, and Retryable Errors
 */

import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Archive,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  Compass,
  Key,
  Layers,
  LogIn,
  PlusCircle,
  RefreshCw,
  Sparkles,
  Wallet,
} from 'lucide-react';
import { AuthModal } from '../components/AuthModal';
import { AnalyticsModal } from '../components/analytics/AnalyticsModal';
import { CreateTripModal } from '../components/CreateTripModal';
import { JoinTripModal } from '../components/JoinTripModal';
import { PreferenceProfileCard } from '../components/PreferenceProfileCard';
import { RecommendationRail } from '../components/RecommendationRail';
import { TripCard } from '../components/TripCard';
import { useAuth } from '../context/AuthContext';
import { apiClient, ApiClientError } from '../services/api';
import {
  DashboardTrip,
  JoinTripResponse,
  TripResponse,
  UserDashboardResponse,
} from '../types';

type TripTab = 'all' | 'active' | 'past' | 'finalized';

export const DashboardPage: React.FC = () => {
  const { user, isAuthenticated, isLoading: authLoading } = useAuth();
  const navigate = useNavigate();

  const [dashboard, setDashboard] = useState<UserDashboardResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | Error | null>(null);

  // Tab filter
  const [activeTab, setActiveTab] = useState<TripTab>('active');

  // Quick Rejoin status
  const [rejoiningTripId, setRejoiningTripId] = useState<string | null>(null);
  const [rejoinError, setRejoinError] = useState<string | null>(null);

  // Auth modal toggle for guests
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);

  // Selected trip for analytics inspection
  const [selectedAnalyticsTripId, setSelectedAnalyticsTripId] = useState<string | null>(null);

  // Create Trip modal toggle
  const [isCreateTripModalOpen, setIsCreateTripModalOpen] = useState(false);

  // Join Trip by Code modal toggle
  const [isJoinTripModalOpen, setIsJoinTripModalOpen] = useState(false);

  const fetchDashboard = useCallback(async () => {
    if (!isAuthenticated) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiClient.getDashboard();
      setDashboard(data);
    } catch (err) {
      if (err instanceof ApiClientError || err instanceof Error) {
        setError(err);
      } else {
        setError(new Error('Failed to load dashboard.'));
      }
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (isAuthenticated) {
      fetchDashboard();
    } else {
      setDashboard(null);
    }
  }, [isAuthenticated, fetchDashboard]);

  /**
   * Quick Rejoin Handler:
   * Requests a fresh, single-use ticket immediately prior to connecting.
   * Redirects to the War Room canvas with the ticket.
   */
  const handleQuickRejoin = async (tripId: string) => {
    setRejoiningTripId(tripId);
    setRejoinError(null);

    try {
      const ticketResponse = await apiClient.getWsTicket(tripId);
      // Navigate to War Room with fresh single-use ticket
      navigate(`/war-room/${tripId}?ticket=${encodeURIComponent(ticketResponse.ticket)}`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 403) {
          setRejoinError('Access Denied: You are not an authorized member of this trip room.');
        } else if (err.status === 401) {
          setRejoinError('Your session has expired. Please sign in again.');
        } else if (err.status === 404) {
          setRejoinError('Trip room not found or has been closed.');
        } else {
          setRejoinError(err.message || 'Failed to acquire WebSocket ticket.');
        }
      } else if (err instanceof Error) {
        setRejoinError(err.message);
      } else {
        setRejoinError('An unexpected error occurred while rejoining.');
      }
    } finally {
      setRejoiningTripId(null);
    }
  };

  /**
   * Trip Creation Handler:
   * 1. Receive actual trip ID from backend
   * 2. Refresh dashboard data
   * 3. Navigate to /war-room/{tripId}
   * 4. Preserve authenticated session
   */
  const handleTripCreated = async (newTrip: TripResponse) => {
    const tripId = newTrip.tripId || newTrip.id;
    try {
      await fetchDashboard();
    } catch {
      // Non-blocking dashboard reload
    }
    navigate(`/war-room/${tripId}`);
  };

  /**
   * Trip Join-by-Code Handler:
   * Refreshes dashboard trip list immediately after successful membership creation.
   */
  const handleTripJoined = async (_joined: JoinTripResponse) => {
    setActiveTab('active');
    await fetchDashboard();
  };

  const handleOpenJoinedTrip = (tripId: string) => {
    setIsJoinTripModalOpen(false);
    handleQuickRejoin(tripId);
  };

  // Helper to get trips for current tab
  const getTabTrips = (): DashboardTrip[] => {
    if (!dashboard) return [];
    switch (activeTab) {
      case 'active':
        return dashboard.activeTrips;
      case 'past':
        return dashboard.pastTrips;
      case 'finalized':
        return dashboard.finalizedTrips;
      case 'all':
      default:
        return [
          ...dashboard.activeTrips,
          ...dashboard.pastTrips,
          ...dashboard.finalizedTrips,
        ];
    }
  };

  // --------------------------------------------------------------------------
  // Unauthenticated / Guest View
  // --------------------------------------------------------------------------
  if (!isAuthenticated && !authLoading) {
    return (
      <div className="space-y-8">
        <section className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900/90 to-slate-950 p-8 sm:p-12 shadow-2xl">
          <div className="max-w-2xl space-y-4">
            <span className="inline-flex items-center gap-2 rounded-full border border-brand-500/30 bg-brand-500/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-brand-400">
              <Sparkles className="h-3.5 w-3.5" />
              Airbnb AI Trip War Room
            </span>
            <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl leading-tight">
              Synchronized Group Itinerary Canvas
            </h1>
            <p className="text-base leading-relaxed text-slate-400">
              Real-time multiplayer trip planning with deterministic budget balancing, PostGIS
              geospatial proximity filtering, and AI Concierge venue recommendations.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                onClick={() => setIsAuthModalOpen(true)}
                className="flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-brand-600/25 hover:bg-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 focus:ring-offset-slate-950 transition"
              >
                <LogIn className="h-4 w-4" />
                <span>Sign In / Create Account</span>
              </button>
            </div>
          </div>
        </section>

        {/* Guest Features Showcase */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 space-y-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-400">
              <Layers className="h-5 w-5" />
            </div>
            <h3 className="font-semibold text-white">Live Multiplayer Canvas</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              Day-by-day itinerary boards with optimistic concurrency position versioning and
              instant room updates.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 space-y-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-400">
              <Wallet className="h-5 w-5" />
            </div>
            <h3 className="font-semibold text-white">Decimal Budget Balancing</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              100% accurate per-person split reconciliation with individual budget ceilings and zero
              rounding drift.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 space-y-2 sm:col-span-2 lg:col-span-1">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-500/20 text-sky-400">
              <Sparkles className="h-5 w-5" />
            </div>
            <h3 className="font-semibold text-white">Grounded AI Concierge</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              pgvector RAG recommendations with strict hard constraint checks: budget, dietary, hours,
              and 2km proximity.
            </p>
          </div>
        </section>

        <AuthModal
          isOpen={isAuthModalOpen}
          onClose={() => setIsAuthModalOpen(false)}
          initialMode="login"
        />
      </div>
    );
  }

  // --------------------------------------------------------------------------
  // Loading Skeleton State
  // --------------------------------------------------------------------------
  if (isLoading && !dashboard) {
    return (
      <div className="space-y-8 animate-pulse">
        {/* Header Skeleton */}
        <div className="h-32 rounded-3xl bg-slate-900/60 border border-slate-800 p-6 flex flex-col justify-between">
          <div className="h-4 w-40 rounded bg-slate-800" />
          <div className="h-8 w-72 rounded bg-slate-800" />
          <div className="h-3 w-96 rounded bg-slate-800" />
        </div>

        {/* Profile Card Skeleton */}
        <div className="h-56 rounded-2xl bg-slate-900/40 border border-slate-800 p-6 space-y-4">
          <div className="flex items-center gap-3">
            <div className="h-12 w-12 rounded-2xl bg-slate-800" />
            <div className="space-y-2">
              <div className="h-4 w-36 rounded bg-slate-800" />
              <div className="h-3 w-48 rounded bg-slate-800" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-4 pt-4">
            <div className="h-16 rounded-xl bg-slate-800" />
            <div className="h-16 rounded-xl bg-slate-800" />
            <div className="h-16 rounded-xl bg-slate-800" />
          </div>
        </div>

        {/* Trip Cards Skeleton Grid */}
        <div className="space-y-4">
          <div className="h-8 w-48 rounded bg-slate-800" />
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="h-56 rounded-2xl bg-slate-900/40 border border-slate-800" />
            <div className="h-56 rounded-2xl bg-slate-900/40 border border-slate-800" />
            <div className="h-56 rounded-2xl bg-slate-900/40 border border-slate-800" />
          </div>
        </div>
      </div>
    );
  }

  // --------------------------------------------------------------------------
  // Retryable Error State
  // --------------------------------------------------------------------------
  if (error && !dashboard) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-8 text-center space-y-4">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-500/20 text-rose-400">
          <AlertCircle className="h-6 w-6" />
        </div>
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-white">Failed to Load Dashboard</h2>
          <p className="text-xs text-rose-300 max-w-md mx-auto">{error.message}</p>
        </div>
        <button
          type="button"
          onClick={fetchDashboard}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-800 border border-slate-700 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-700 transition"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span>Retry Request</span>
        </button>
      </div>
    );
  }

  const tabTrips = getTabTrips();
  const mostRecentQuickRejoin = dashboard?.quickRejoinTrips?.[0];

  return (
    <div className="space-y-8">
      {/* Rejoin Error Toast / Banner */}
      {rejoinError && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/15 p-4 text-xs text-rose-200">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{rejoinError}</span>
          </div>
          <button
            type="button"
            onClick={() => setRejoinError(null)}
            className="text-xs font-semibold text-rose-300 underline hover:text-white"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Header Banner with Summary Counts */}
      <section className="relative overflow-hidden rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-950 p-6 sm:p-8 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand-400">
              <Compass className="h-3.5 w-3.5" />
              <span>Personal Command Center</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Welcome back, {user?.displayName}
            </h1>
            <p className="text-xs text-slate-400 max-w-xl">
              Monitor active War Rooms, track past itineraries, and explore your personal travel
              preference profile.
            </p>
          </div>

          {/* High-level Summary Pill Counters */}
          {dashboard && (
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
                <span className="block text-lg font-extrabold text-white">
                  {dashboard.summary.totalTrips}
                </span>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Total</span>
              </div>
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-2.5">
                <span className="block text-lg font-extrabold text-emerald-400">
                  {dashboard.summary.activeTripCount}
                </span>
                <span className="text-[10px] text-emerald-300 uppercase tracking-wider">Active</span>
              </div>
              <div className="rounded-xl border border-purple-500/30 bg-purple-500/10 p-2.5">
                <span className="block text-lg font-extrabold text-purple-400">
                  {dashboard.summary.finalizedTripCount}
                </span>
                <span className="text-[10px] text-purple-300 uppercase tracking-wider">Finalized</span>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Active Trip Quick Rejoin Banner (Surfaced if an active planning room exists) */}
      {mostRecentQuickRejoin && (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-brand-500/40 bg-gradient-to-r from-brand-950/60 via-slate-900 to-slate-900 p-5 shadow-lg">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-400 border border-brand-500/30">
              <Sparkles className="h-5 w-5 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-brand-400">
                  Active War Room in Progress
                </span>
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              </div>
              <h3 className="text-base font-bold text-white">{mostRecentQuickRejoin.name}</h3>
              <p className="text-xs text-slate-400">
                {mostRecentQuickRejoin.destination} • {mostRecentQuickRejoin.participantCount} active planners
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => handleQuickRejoin(mostRecentQuickRejoin.tripId)}
            disabled={rejoiningTripId === mostRecentQuickRejoin.tripId}
            className="flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-brand-600/30 hover:bg-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500 disabled:opacity-50 transition"
          >
            <span>Rejoin Planning Room</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </section>
      )}

      {/* User Travel Preference Profile */}
      {dashboard?.user && (
        <section>
          <PreferenceProfileCard profile={dashboard.user} />
        </section>
      )}

      {/* Categorized Trips Section */}
      <section className="space-y-4">
        {/* Section Tabs */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab('active')}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'active'
                  ? 'bg-emerald-500/15 border border-emerald-500/40 text-emerald-300'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <Clock className="h-3.5 w-3.5" />
              <span>Active ({dashboard?.activeTrips.length || 0})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('past')}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'past'
                  ? 'bg-slate-800 border border-slate-700 text-white'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <Calendar className="h-3.5 w-3.5" />
              <span>Past ({dashboard?.pastTrips.length || 0})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('finalized')}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'finalized'
                  ? 'bg-purple-500/15 border border-purple-500/40 text-purple-300'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Finalized ({dashboard?.finalizedTrips.length || 0})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('all')}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'all'
                  ? 'bg-brand-500/15 border border-brand-500/40 text-brand-300'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              <span>All ({dashboard?.summary.totalTrips || 0})</span>
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="dashboard-join-trip-btn"
              onClick={() => setIsJoinTripModalOpen(true)}
              className="flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-300 shadow-sm hover:border-sky-500/60 hover:bg-sky-500/25 hover:text-white transition"
            >
              <Key className="h-3.5 w-3.5" />
              <span>Join Trip</span>
            </button>
            <button
              type="button"
              data-testid="dashboard-new-trip-btn"
              onClick={() => setIsCreateTripModalOpen(true)}
              className="flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-brand-500 transition"
            >
              <PlusCircle className="h-3.5 w-3.5" />
              <span>New Trip</span>
            </button>
          </div>
        </div>

        {/* Empty States */}
        {dashboard && dashboard.summary.totalTrips === 0 ? (
          // First-Time User Empty State
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-12 text-center space-y-4">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-500/15 border border-brand-500/30 text-brand-400">
              <Compass className="h-7 w-7" />
            </div>
            <div className="space-y-1.5">
              <h3 className="text-lg font-bold text-white">No Trips Planned Yet</h3>
              <p className="text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
                You do not belong to any active or past Trip Rooms. Create a new trip or join a group
                planning room using an invitation code.
              </p>
            </div>
            <div className="pt-2 flex flex-wrap items-center justify-center gap-2.5">
              <button
                type="button"
                data-testid="dashboard-empty-join-trip-btn"
                onClick={() => setIsJoinTripModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-sky-500/40 bg-sky-500/15 px-4 py-2.5 text-xs font-semibold text-sky-200 shadow-md hover:bg-sky-500/25 hover:text-white transition"
              >
                <Key className="h-4 w-4" />
                <span>Join Trip by Code</span>
              </button>
              <button
                type="button"
                data-testid="dashboard-open-war-room-btn"
                onClick={() => setIsCreateTripModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-semibold text-white shadow-md hover:bg-brand-500 transition"
              >
                <PlusCircle className="h-4 w-4" />
                <span>Open War Room Canvas</span>
              </button>
            </div>
          </div>
        ) : tabTrips.length === 0 ? (
          // Category-Specific Empty State
          <div className="rounded-2xl border border-slate-800/80 bg-slate-950/40 p-10 text-center space-y-2">
            <Archive className="mx-auto h-8 w-8 text-slate-600" />
            <h4 className="text-sm font-semibold text-slate-300">
              No {activeTab.charAt(0).toUpperCase() + activeTab.slice(1)} Trips
            </h4>
            <p className="text-xs text-slate-500">
              There are no trips categorized as {activeTab} at this time.
            </p>
          </div>
        ) : (
          // Trip Cards Grid
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {tabTrips.map((trip) => (
              <TripCard
                key={trip.tripId}
                trip={trip}
                onRejoin={handleQuickRejoin}
                isRejoining={rejoiningTripId === trip.tripId}
                onViewAnalytics={(id) => setSelectedAnalyticsTripId(id)}
              />
            ))}
          </div>
        )}
      </section>

      {/* Recommended for Your Group (Stage 3 Hybrid Recommendation Rail) */}
      {dashboard && (
        <section>
          <RecommendationRail activeTrips={dashboard.activeTrips} />
        </section>
      )}

      {/* Authoritative Trip Analytics & Decimal Audit Modal */}
      {selectedAnalyticsTripId && (
        <AnalyticsModal
          tripId={selectedAnalyticsTripId}
          isOpen={Boolean(selectedAnalyticsTripId)}
          onClose={() => setSelectedAnalyticsTripId(null)}
        />
      )}

      {/* Interactive Trip Creation Modal */}
      {isCreateTripModalOpen && (
        <CreateTripModal
          isOpen={isCreateTripModalOpen}
          onClose={() => setIsCreateTripModalOpen(false)}
          onTripCreated={handleTripCreated}
        />
      )}

      {/* Join Trip by Invitation Code Modal */}
      {isJoinTripModalOpen && (
        <JoinTripModal
          isOpen={isJoinTripModalOpen}
          onClose={() => setIsJoinTripModalOpen(false)}
          onTripJoined={handleTripJoined}
          onOpenTrip={handleOpenJoinedTrip}
        />
      )}
    </div>
  );
};
