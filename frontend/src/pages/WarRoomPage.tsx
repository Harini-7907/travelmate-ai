import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, BarChart2, Calendar, Key, MessageSquare, ShieldAlert, Wallet } from 'lucide-react';
import { AnalyticsModal } from '../components/analytics/AnalyticsModal';
import { RecommendationRail } from '../components/RecommendationRail';
import { apiClient } from '../services/api';

export const WarRoomPage: React.FC = () => {
  const { tripId } = useParams<{ tripId?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTicket, setActiveTicket] = useState<string | null>(null);
  const [isAnalyticsOpen, setIsAnalyticsOpen] = useState(false);
  const [currencyState, setCurrencyState] = useState<{
    tripId?: string;
    currency?: string;
  }>({});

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

    if (!tripId) {
      setCurrencyState({});
      return () => {
        isMounted = false;
      };
    }

    apiClient
      .getDashboard()
      .then((data) => {
        // Discard stale responses if sequence advanced or component unmounted
        if (!isMounted || seq !== fetchSeqRef.current) return;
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
      })
      .catch(() => {
        // Non-blocking: leaves currency unavailable
        if (isMounted && seq === fetchSeqRef.current) {
          setCurrencyState({ tripId, currency: undefined });
        }
      });

    return () => {
      isMounted = false;
    };
  }, [tripId]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Link
              to="/"
              className="inline-flex items-center gap-1 rounded-lg text-xs font-semibold text-slate-400 hover:text-white transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Dashboard</span>
            </Link>
            {tripId && (
              <span className="rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-0.5 text-[10px] font-semibold text-brand-400 font-mono">
                Room: {tripId}
              </span>
            )}
            {activeTicket && (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
                <Key className="h-2.5 w-2.5" />
                Single-Use Ticket Consumed
              </span>
            )}
          </div>
          <h1 className="text-2xl font-bold text-white">Trip War Room Canvas</h1>
          <p className="text-sm text-slate-400">
            Synchronized day-by-day itinerary planning, live budget splits, and AI Concierge RAG Q&amp;A.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {tripId && (
            <button
              type="button"
              data-testid="war-room-view-analytics-btn"
              onClick={() => setIsAnalyticsOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:border-sky-500/50 hover:bg-sky-500/20 hover:text-white transition shadow-sm"
              title="View Trip Analytics & Decimal Audit"
            >
              <BarChart2 className="h-3.5 w-3.5 text-sky-400" />
              <span>Trip Analytics</span>
            </button>
          )}
          <span className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300">
            WebSocket Namespace: {tripId ? `/ws/trips/${tripId}` : '/ws/trips/{tripId}'}
          </span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Calendar className="h-4 w-4 text-brand-500" />
              <span>Day-by-Day Itinerary Canvas (Drafting → Voting → Locked)</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              Ready for Epic 1 implementation: optimistic concurrency via position_version and
              &lt; 100ms multi-client WebSocket fan-out.
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              <span>Proactive Conflict Detector &amp; Timed Contested-Slot Voting</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              Monitors schedule overlaps and per-traveler budget ceiling breaches in real time.
            </p>
          </div>
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Wallet className="h-4 w-4 text-emerald-400" />
                <span>Live Budget Summary Panel</span>
              </div>
              {tripId && (
                <button
                  type="button"
                  data-testid="war-room-budget-analytics-link"
                  onClick={() => setIsAnalyticsOpen(true)}
                  className="text-[11px] font-semibold text-brand-400 hover:text-brand-300 transition underline"
                  title="Open Detailed Decimal Ledger Audit"
                >
                  Audit Ledger
                </button>
              )}
            </div>
            <p className="text-xs text-slate-400">
              100% deterministic Decimal arithmetic for even and weighted per-person splits.
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <MessageSquare className="h-4 w-4 text-sky-400" />
              <span>Group Chat &amp; Grounded AI Concierge</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              RAG Q&amp;A backed by local destination metadata with explicit venueId citations.
            </p>
          </div>
        </aside>
      </div>

      {/* Recommended for Your Group Rail */}
      {tripId && (
        <section className="mt-8">
          <RecommendationRail selectedTripId={tripId} currency={tripCurrency} />
        </section>
      )}

      {/* Authoritative Trip Analytics & Decimal Audit Modal */}
      {isAnalyticsOpen && tripId && (
        <AnalyticsModal
          tripId={tripId}
          isOpen={isAnalyticsOpen}
          onClose={() => setIsAnalyticsOpen(false)}
        />
      )}
    </div>
  );
};
