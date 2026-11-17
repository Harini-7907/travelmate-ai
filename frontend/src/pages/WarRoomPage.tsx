import React from 'react';
import { Calendar, MessageSquare, ShieldAlert, Wallet } from 'lucide-react';

export const WarRoomPage: React.FC = () => {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Trip War Room Canvas Shell</h1>
          <p className="text-sm text-slate-400">
            Foundation layout for synchronized day-by-day itinerary planning, live budget splits,
            and AI Concierge RAG Q&amp;A.
          </p>
        </div>
        <span className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300">
          WebSocket Namespace: /ws/trips/&#123;tripId&#125;
        </span>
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
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Wallet className="h-4 w-4 text-emerald-400" />
              <span>Live Budget Summary Panel</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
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
    </div>
  );
};
