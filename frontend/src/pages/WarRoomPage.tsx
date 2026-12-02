import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, BarChart2, Calendar, Key, MessageSquare, ShieldAlert, Wallet } from 'lucide-react';
import { AnalyticsModal } from '../components/analytics/AnalyticsModal';
import { RecommendationRail } from '../components/RecommendationRail';
import { DayByDayCanvas } from '../components/itinerary/DayByDayCanvas';
import { BudgetSummaryPanel } from '../components/itinerary/BudgetSummaryPanel';
import { ConflictDetectorPanel } from '../components/itinerary/ConflictDetectorPanel';
import { ChatAndConciergePanel } from '../components/itinerary/ChatAndConciergePanel';
import { TripInvitationPanel } from '../components/itinerary/TripInvitationPanel';
import { ErrorBoundary } from '../components/ErrorBoundary';
import { apiClient } from '../services/api';
import type {
  AISuggestionWsPayload,
  ChatMessageResponse,
  TripResponse,
} from '../types';

export const WarRoomPage: React.FC = () => {
  const { tripId } = useParams<{ tripId?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTicket, setActiveTicket] = useState<string | null>(null);
  const [isAnalyticsOpen, setIsAnalyticsOpen] = useState(false);
  const [trip, setTrip] = useState<TripResponse | null>(null);
  const [currencyState, setCurrencyState] = useState<{
    tripId?: string;
    currency?: string;
  }>({});
  const [itineraryMutationCount, setItineraryMutationCount] = useState<number>(0);
  const [wsStatus, setWsStatus] = useState<{
    isConnected: boolean;
    connectionError: string | null;
  }>({ isConnected: false, connectionError: null });
  const [incomingChatMessage, setIncomingChatMessage] =
    useState<ChatMessageResponse | null>(null);
  const [incomingAiSuggestion, setIncomingAiSuggestion] =
    useState<AISuggestionWsPayload | null>(null);
  const [syncedRecentChat, setSyncedRecentChat] = useState<
    ChatMessageResponse[] | null
  >(null);

  const handleItineraryChanged = useCallback(() => {
    setItineraryMutationCount((c) => c + 1);
  }, []);

  const handleChatMessageReceived = useCallback((message: ChatMessageResponse) => {
    setIncomingChatMessage(message);
  }, []);

  const handleAiSuggestionReceived = useCallback(
    (suggestion: AISuggestionWsPayload) => {
      setIncomingAiSuggestion(suggestion);
    },
    []
  );

  const handleSyncChatReceived = useCallback(
    (messages: ChatMessageResponse[]) => {
      setSyncedRecentChat(messages);
    },
    []
  );

  const handleSocketStatusChange = useCallback(
    (status: { isConnected: boolean; connectionError: string | null }) => {
      setWsStatus(status);
    },
    []
  );

  const tripCurrency =
    currencyState.tripId === tripId
      ? currencyState.currency
      : undefined;

  const fetchSeqRef = useRef<number>(0);

  useEffect(() => {
    const ticketParam = searchParams.get('ticket');
    if (ticketParam) {
      setActiveTicket(ticketParam);
      // Immediately scrub the single-use ticket from the address bar to prevent reuse
      searchParams.delete('ticket');
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  useEffect(() => {
    // Every trip change (or missing tripId) invalidates previous requests
    const seq = ++fetchSeqRef.current;
    let isMounted = true;

    setIncomingChatMessage(null);
    setIncomingAiSuggestion(null);
    setSyncedRecentChat(null);
    setWsStatus({ isConnected: false, connectionError: null });

    if (!tripId) {
      setTrip(null);
      setCurrencyState({});
      return () => {
        isMounted = false;
      };
    }

    // Load trip details and dashboard data in parallel
    Promise.allSettled([
      apiClient.getTrip(tripId),
      apiClient.getDashboard(),
    ]).then(([tripResult, dashResult]) => {
      if (!isMounted || seq !== fetchSeqRef.current) return;

      if (tripResult.status === 'fulfilled') {
        setTrip(tripResult.value);
      }

      if (dashResult.status === 'fulfilled') {
        const data = dashResult.value;
        const allTrips = [
          ...(data.activeTrips || []),
          ...(data.pastTrips || []),
          ...(data.finalizedTrips || []),
        ];
        const match = allTrips.find((t) => t.tripId === tripId);
        if (match?.currency) {
          setCurrencyState({ tripId, currency: match.currency });
        } else {
          setCurrencyState({ tripId, currency: undefined });
        }
      }
    });

    return () => {
      isMounted = false;
    };
  }, [tripId]);

  return (
    <div className="space-y-6">
      {/* Responsive Top Header: Navigation, Room ID, Live Indicator & Quick Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <Link
              to="/"
              className="inline-flex items-center gap-1 rounded-lg text-xs font-semibold text-slate-400 hover:text-white transition shrink-0"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Dashboard</span>
            </Link>
            {tripId && (
              <span className="rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-0.5 text-[10px] font-semibold text-brand-400 font-mono break-all sm:break-normal">
                Room: {tripId}
              </span>
            )}
            {activeTicket && (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400 shrink-0">
                <Key className="h-2.5 w-2.5" />
                Single-Use Ticket Consumed
              </span>
            )}
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight break-words">
            Trip War Room Canvas
          </h1>
          <p className="text-xs sm:text-sm text-slate-400 break-words leading-relaxed">
            Synchronized day-by-day itinerary planning, live budget splits, and AI Concierge RAG Q&amp;A.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          {tripId && (
            <button
              type="button"
              data-testid="war-room-view-analytics-btn"
              onClick={() => setIsAnalyticsOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:border-sky-500/50 hover:bg-sky-500/20 hover:text-white transition shadow-sm shrink-0"
              title="View Trip Analytics & Decimal Audit"
            >
              <BarChart2 className="h-3.5 w-3.5 text-sky-400" />
              <span>Trip Analytics</span>
            </button>
          )}
          <span className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 sm:px-3 sm:py-1.5 text-[11px] sm:text-xs font-medium text-slate-300 break-all max-w-full">
            WebSocket Namespace: {tripId ? `/ws/trips/${tripId}` : '/ws/trips/{tripId}'}
          </span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12 min-w-0 max-w-full">
        <div className="space-y-4 lg:col-span-8 min-w-0 max-w-full">
          {tripId ? (
            <ErrorBoundary sectionName="Itinerary Canvas">
              <DayByDayCanvas
                tripId={tripId}
                startDate={trip?.startDate}
                endDate={trip?.endDate}
                destination={trip?.destination || 'Lisbon, Portugal'}
                userRole={trip?.myRoomRole || 'viewer'}
                isLeader={trip?.myRoomRole === 'leader' || trip?.myRoomRole === 'admin'}
                currency={tripCurrency}
                onItineraryChanged={handleItineraryChanged}
                onChatMessageReceived={handleChatMessageReceived}
                onAiSuggestionReceived={handleAiSuggestionReceived}
                onSyncChatReceived={handleSyncChatReceived}
                onSocketStatusChange={handleSocketStatusChange}
              />
            </ErrorBoundary>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:p-6 min-w-0 max-w-full">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Calendar className="h-4 w-4 text-brand-500" />
                <span>Day-by-Day Itinerary Canvas</span>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                Please select or open a Trip Room to access the collaborative itinerary canvas.
              </p>
            </div>
          )}

          {/* Live Proactive Conflict Detector */}
          {tripId ? (
            <ErrorBoundary sectionName="Conflict Detector Panel">
              <ConflictDetectorPanel
                tripId={tripId}
                refreshTrigger={itineraryMutationCount}
              />
            </ErrorBoundary>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:p-6 min-w-0 max-w-full">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <ShieldAlert className="h-4 w-4 text-amber-400" />
                <span>Proactive Conflict Detector &amp; Timed Contested-Slot Voting</span>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                Monitors schedule overlaps and per-traveler budget ceiling breaches in real time.
              </p>
            </div>
          )}
        </div>

        <aside className="space-y-4 lg:col-span-4 min-w-0 max-w-full">
          {/* Trip Invitation & Role-Aware Share Code Panel */}
          {tripId && (
            <ErrorBoundary sectionName="Trip Invitation Panel">
              <TripInvitationPanel
                tripId={tripId}
                userRole={trip?.myRoomRole}
                isLeader={
                  trip?.myRoomRole === 'leader' || trip?.myRoomRole === 'admin'
                }
                isTripLocked={Boolean(trip?.isLocked)}
                tripStatus={trip?.status}
                participantCount={trip?.participantCount}
                maxParticipants={trip?.maxParticipants}
              />
            </ErrorBoundary>
          )}

          {/* Live Budget Summary Panel */}
          {tripId ? (
            <ErrorBoundary sectionName="Budget Summary Panel">
              <BudgetSummaryPanel
                tripId={tripId}
                currency={tripCurrency}
                refreshTrigger={itineraryMutationCount}
                onOpenAnalytics={() => setIsAnalyticsOpen(true)}
              />
            </ErrorBoundary>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-3.5 sm:p-5 space-y-2 min-w-0 max-w-full">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Wallet className="h-4 w-4 text-emerald-400" />
                  <span>Live Budget Summary Panel</span>
                </div>
              </div>
              <p className="text-xs text-slate-400">
                100% deterministic Decimal arithmetic for even and weighted per-person splits.
              </p>
            </div>
          )}

          {/* Live Group Chat & Grounded AI Concierge Panel */}
          {tripId ? (
            <ErrorBoundary sectionName="Group Chat & AI Concierge">
              <ChatAndConciergePanel
                tripId={tripId}
                destination={trip?.destination || 'Lisbon, Portugal'}
                isConnected={wsStatus.isConnected}
                connectionError={wsStatus.connectionError}
                incomingChatMessage={incomingChatMessage}
                incomingAiSuggestion={incomingAiSuggestion}
                syncedRecentChat={syncedRecentChat}
              />
            </ErrorBoundary>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-3.5 sm:p-5 min-w-0 max-w-full">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <MessageSquare className="h-4 w-4 text-sky-400" />
                <span>Group Chat &amp; Grounded AI Concierge</span>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                Select or open a Trip Room to chat with your group and ask the grounded AI Concierge.
              </p>
            </div>
          )}
        </aside>
      </div>

      {/* Recommended for Your Group Rail */}
      {tripId && (
        <section className="mt-8">
          <ErrorBoundary sectionName="Recommendation Rail">
            <RecommendationRail selectedTripId={tripId} currency={tripCurrency} />
          </ErrorBoundary>
        </section>
      )}

      {/* Authoritative Trip Analytics & Decimal Audit Modal */}
      {isAnalyticsOpen && tripId && (
        <ErrorBoundary sectionName="Analytics Modal">
          <AnalyticsModal
            tripId={tripId}
            isOpen={isAnalyticsOpen}
            onClose={() => setIsAnalyticsOpen(false)}
          />
        </ErrorBoundary>
      )}
    </div>
  );
};
