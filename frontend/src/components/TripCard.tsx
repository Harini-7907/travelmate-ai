/**
 * TRAVELMATE AI — Reusable Trip Card Component
 *
 * Renders individual trip room metadata from DashboardTrip schema:
 * - Trip name, destination, formatted dates, status badge
 * - Room role badge (Leader, Planner, Viewer)
 * - Deterministic budget & participant metrics
 * - Secure invite code handling (masked when expired/revoked)
 * - Single-click Quick Rejoin action triggering fresh single-use ticket acquisition
 */

import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart2,
  Calendar,
  Check,
  Copy,
  ExternalLink,
  Key,
  Loader2,
  Lock,
  MapPin,
  Sparkles,
  Users,
  Wallet,
} from 'lucide-react';
import { DashboardTrip } from '../types';
import { canManageInvitations, copyTextToClipboard } from '../services/invitations';

interface TripCardProps {
  trip: DashboardTrip;
  onRejoin?: (tripId: string) => void;
  isRejoining?: boolean;
  onViewAnalytics?: (tripId: string) => void;
}

export const TripCard: React.FC<TripCardProps> = ({
  trip,
  onRejoin,
  isRejoining = false,
  onViewAnalytics,
}) => {
  const [copiedInvite, setCopiedInvite] = useState(false);

  const formatDates = (start?: string | null, end?: string | null) => {
    if (!start && !end) return 'Dates flexible / TBD';
    if (start && !end) return `From ${start}`;
    if (!start && end) return `Until ${end}`;

    try {
      const s = new Date(start as string);
      const e = new Date(end as string);
      const sFmt = s.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
      const eFmt = e.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: s.getFullYear() === e.getFullYear() ? undefined : 'numeric',
      });
      return `${sFmt} – ${eFmt}`;
    } catch {
      return `${start} – ${end}`;
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status.toLowerCase()) {
      case 'live':
      case 'drafting':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
            {status.toUpperCase()}
          </span>
        );
      case 'locked':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-300">
            <Lock className="h-3 w-3" />
            LOCKED
          </span>
        );
      case 'finalized':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-purple-500/40 bg-purple-500/15 px-2.5 py-0.5 text-xs font-semibold text-purple-300">
            <Check className="h-3 w-3" />
            FINALIZED
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs font-semibold text-slate-300">
            {status.toUpperCase()}
          </span>
        );
    }
  };

  const getRoleBadge = (role: string, isLeader: boolean) => {
    if (isLeader || role.toLowerCase() === 'leader') {
      return (
        <span className="rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-0.5 text-[11px] font-semibold text-brand-400">
          ROOM LEADER
        </span>
      );
    }
    if (role.toLowerCase() === 'planner') {
      return (
        <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[11px] font-semibold text-sky-400">
          PLANNER
        </span>
      );
    }
    return (
      <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-400">
        VIEWER
      </span>
    );
  };

  const canShareInvite = canManageInvitations(trip.myRoomRole, trip.isLeader);

  const handleCopyInvite = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!trip.inviteCode || !canShareInvite) return;
    const ok = await copyTextToClipboard(trip.inviteCode);
    if (ok) {
      setCopiedInvite(true);
      setTimeout(() => setCopiedInvite(false), 2000);
    }
  };

  return (
    <div className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg transition-all duration-200 hover:border-slate-700 hover:bg-slate-900/90 hover:shadow-brand-500/5">
      {/* Top Bar: Role & Status */}
      <div>
        <div className="flex items-center justify-between gap-2">
          {getRoleBadge(trip.myRoomRole, trip.isLeader)}
          {getStatusBadge(trip.status)}
        </div>

        {/* Trip Title & Destination */}
        <div className="mt-3.5 space-y-1">
          <h3 className="text-base font-bold text-white transition group-hover:text-brand-400">
            {trip.name}
          </h3>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span className="truncate">{trip.destination}</span>
          </div>
        </div>

        {/* Key Metrics Grid */}
        <div className="mt-4 grid grid-cols-2 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/50 p-2.5 text-xs">
          <div className="flex items-center gap-2 text-slate-300">
            <Calendar className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span className="truncate">{formatDates(trip.startDate, trip.endDate)}</span>
          </div>
          <div className="flex items-center gap-2 text-slate-300">
            <Users className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span>
              {trip.participantCount} {trip.participantCount === 1 ? 'Traveler' : 'Travelers'}
            </span>
          </div>
          <div className="flex items-center gap-2 text-slate-300 col-span-2">
            <Wallet className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span>
              Budget: {trip.currency} {Number(trip.totalBudget).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </span>
          </div>
        </div>

        {/* Secure Invite Code Section (Only shown for authorized leaders on active unlocked trips) */}
        {trip.inviteCode && trip.canRejoin && canShareInvite && (
          <div className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/40 px-2.5 py-1.5 text-xs min-w-0">
            <div className="flex items-center gap-1.5 text-slate-400 font-mono text-[11px] min-w-0">
              <Key className="h-3 w-3 text-brand-400 shrink-0" />
              <span className="shrink-0">Invite:</span>
              <span
                data-testid={`trip-card-invite-code-${trip.tripId}`}
                className="font-semibold text-slate-200 truncate"
              >
                {trip.inviteCode}
              </span>
            </div>
            <button
              type="button"
              data-testid={`trip-card-copy-invite-${trip.tripId}`}
              onClick={handleCopyInvite}
              className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium text-slate-400 hover:bg-slate-800 hover:text-white transition shrink-0"
              title="Copy Invite Code"
            >
              {copiedInvite ? (
                <>
                  <Check className="h-3 w-3 text-emerald-400" />
                  <span className="text-emerald-400">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {/* Action Buttons */}
      <div className="mt-5 flex items-center gap-2 border-t border-slate-800/80 pt-4">
        {trip.canRejoin && onRejoin ? (
          <button
            type="button"
            onClick={() => onRejoin(trip.tripId)}
            disabled={isRejoining}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-brand-600 px-3 py-2 text-xs font-semibold text-white shadow-md shadow-brand-600/20 hover:bg-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-1 focus:ring-offset-slate-900 disabled:opacity-50 transition"
          >
            {isRejoining ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Issuing Ticket...</span>
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5 text-brand-200" />
                <span>Quick Rejoin</span>
              </>
            )}
          </button>
        ) : null}

        {onViewAnalytics && Boolean(trip.myRoomRole) && (
          <button
            type="button"
            data-testid={`view-analytics-btn-${trip.tripId}`}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              onViewAnalytics(trip.tripId);
            }}
            className="flex items-center justify-center gap-1.5 rounded-xl border border-sky-500/30 bg-sky-500/10 px-3 py-2 text-xs font-semibold text-sky-300 hover:border-sky-500/50 hover:bg-sky-500/20 hover:text-white transition"
            title="View Trip Analytics & Ledger Reconciliation"
          >
            <BarChart2 className="h-3.5 w-3.5 text-sky-400" />
            <span>Analytics</span>
          </button>
        )}

        <Link
          to={`/war-room/${trip.tripId}`}
          className={`flex items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:bg-slate-800 hover:text-white transition ${
            !trip.canRejoin && !onViewAnalytics ? 'flex-1' : ''
          }`}
        >
          <span>Canvas</span>
          <ExternalLink className="h-3 w-3 text-slate-500" />
        </Link>
      </div>
    </div>
  );
};
