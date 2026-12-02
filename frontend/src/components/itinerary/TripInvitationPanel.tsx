/**
 * TRAVELMATE AI — Trip Room Invitation Panel
 *
 * Wired directly to existing backend invitation endpoints:
 * - GET /api/v1/trips/{tripId}/invitations
 * - POST /api/v1/trips/{tripId}/invitations (Leader/Admin only)
 * - DELETE /api/v1/trips/{tripId}/invitations/{invitationId} (Leader/Admin only)
 *
 * Enforces strict UI + server-side RBAC:
 * - Leaders/Admins view and copy the active invite code, inspect status/expiry,
 *   regenerate codes for 'planner' or 'viewer' roles, and revoke active invites.
 * - Planners/Viewers see server-masked codes and an RBAC notice with zero
 *   management controls.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Ban,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  Key,
  Loader2,
  Lock,
  RefreshCw,
  Shield,
  Users,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../../services/api';
import {
  canManageInvitations,
  copyTextToClipboard,
  formatInvitationExpiry,
  getPrimaryInvitation,
} from '../../services/invitations';
import type {
  InvitableRole,
  InvitationListResponse,
  InvitationResponse,
  InvitationStatus,
} from '../../types';

export interface TripInvitationPanelProps {
  tripId: string;
  userRole?: string | null;
  isLeader?: boolean;
  isTripLocked?: boolean;
  tripStatus?: string | null;
  participantCount?: number;
  maxParticipants?: number;
}

const STATUS_BADGE_STYLES: Record<InvitationStatus, string> = {
  pending: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  accepted: 'border-sky-500/40 bg-sky-500/15 text-sky-300',
  expired: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  revoked: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  declined: 'border-slate-700 bg-slate-800 text-slate-300',
};

export const TripInvitationPanel: React.FC<TripInvitationPanelProps> = ({
  tripId,
  userRole,
  isLeader = false,
  isTripLocked = false,
  tripStatus,
  participantCount,
  maxParticipants,
}) => {
  const [data, setData] = useState<InvitationListResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [copiedCode, setCopiedCode] = useState<string | null>(null);
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null);
  const [selectedRole, setSelectedRole] = useState<InvitableRole>('planner');
  const [isGenerating, setIsGenerating] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [showAllInvitations, setShowAllInvitations] = useState(false);

  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const canManage = canManageInvitations(userRole, isLeader);
  const isClosed =
    isTripLocked || (tripStatus ? tripStatus.toLowerCase() === 'finalized' : false);

  const loadInvitations = useCallback(async () => {
    if (!tripId) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await apiClient.getTripInvitations(tripId);
      setData(res);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message || 'Unable to load trip invitations.');
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Unable to load trip invitations.');
      }
    } finally {
      setIsLoading(false);
    }
  }, [tripId]);

  useEffect(() => {
    setCopiedCode(null);
    setCopyFeedback(null);
    setActionNotice(null);
    setShowAllInvitations(false);
    loadInvitations();
  }, [loadInvitations]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  const handleCopy = async (codeToCopy: string) => {
    if (!codeToCopy || !canManage) return;
    const ok = await copyTextToClipboard(codeToCopy);
    if (copyTimerRef.current) clearTimeout(copyTimerRef.current);

    if (ok) {
      setCopiedCode(codeToCopy);
      setCopyFeedback(`Invitation code ${codeToCopy} copied to clipboard.`);
    } else {
      setCopiedCode(null);
      setCopyFeedback('Clipboard unavailable — please select and copy the code manually.');
    }

    copyTimerRef.current = setTimeout(() => {
      setCopiedCode(null);
      setCopyFeedback(null);
    }, 2500);
  };

  const handleRegenerate = async () => {
    if (!canManage || isClosed || isGenerating) return;
    setIsGenerating(true);
    setError(null);
    setActionNotice(null);
    try {
      const created = await apiClient.createOrRegenerateInvitation(tripId, {
        assignedRole: selectedRole,
        expiresInHours: 168,
        regenerate: true,
      });
      await loadInvitations();
      setActionNotice(
        `New ${created.assignedRole} invitation code ${created.code || ''} generated.`
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message || 'Failed to regenerate invitation code.');
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to regenerate invitation code.');
      }
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRevoke = async (invitation: InvitationResponse) => {
    if (!canManage || revokingId) return;
    setRevokingId(invitation.id);
    setError(null);
    setActionNotice(null);
    try {
      await apiClient.revokeInvitation(tripId, invitation.id);
      await loadInvitations();
      setActionNotice('Invitation revoked and room code rotated.');
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message || 'Failed to revoke invitation.');
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to revoke invitation.');
      }
    } finally {
      setRevokingId(null);
    }
  };

  const primaryInvitation = getPrimaryInvitation(data);
  const activeCode = canManage ? data?.activeInviteCode || null : null;
  const maskedDisplayCode = primaryInvitation?.code || 'AB-****';
  const primaryExpiry = formatInvitationExpiry(primaryInvitation?.expiresAt);
  const primaryStatus: InvitationStatus = primaryInvitation?.status || 'pending';

  return (
    <section
      data-testid="trip-invitation-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 sm:p-5 space-y-3 min-w-0 max-w-full"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
        <div className="flex items-center gap-2 min-w-0">
          <Key className="h-4 w-4 text-brand-400 shrink-0" />
          <h2 className="text-sm font-semibold text-white truncate">
            Trip Invitation
          </h2>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {typeof participantCount === 'number' && typeof maxParticipants === 'number' && (
            <span className="inline-flex items-center gap-1 rounded-full border border-slate-800 bg-slate-950/70 px-2 py-0.5 text-[10px] font-medium text-slate-300">
              <Users className="h-3 w-3 text-slate-400" />
              {participantCount}/{maxParticipants}
            </span>
          )}
          <button
            type="button"
            onClick={loadInvitations}
            disabled={isLoading}
            title="Refresh invitation status"
            className="rounded-lg border border-slate-800 bg-slate-950/60 p-1.5 text-slate-400 hover:border-slate-700 hover:text-white disabled:opacity-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Loading State */}
      {isLoading && !data && (
        <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-400 shrink-0" />
          <span>Loading invitation details...</span>
        </div>
      )}

      {/* Error Banner */}
      {error && (
        <div
          role="alert"
          data-testid="trip-invitation-error"
          className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-200"
        >
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
          <span className="break-words">{error}</span>
        </div>
      )}

      {/* Action Confirmation */}
      {actionNotice && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-xs text-emerald-200"
        >
          <Check className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
          <span className="break-words">{actionNotice}</span>
        </div>
      )}

      {/* Main Content */}
      {data && (
        <div className="space-y-3 min-w-0">
          {canManage ? (
            <>
              {/* Leader / Admin Active Invite Code Box */}
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 space-y-2.5 min-w-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    Active Invite Code
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {primaryInvitation && (
                      <span
                        data-testid="trip-invitation-status"
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          STATUS_BADGE_STYLES[primaryStatus] ||
                          STATUS_BADGE_STYLES.pending
                        }`}
                      >
                        {primaryStatus}
                      </span>
                    )}
                    {primaryInvitation && (
                      <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase text-sky-300">
                        {primaryInvitation.assignedRole}
                      </span>
                    )}
                  </div>
                </div>

                {activeCode ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                    <code
                      data-testid="trip-invite-code-value"
                      className="rounded-lg border border-brand-500/30 bg-brand-500/10 px-2.5 py-1.5 font-mono text-sm sm:text-base font-bold tracking-wider text-brand-300 break-all"
                    >
                      {activeCode}
                    </code>

                    <button
                      type="button"
                      data-testid="copy-invite-code-btn"
                      onClick={() => handleCopy(activeCode)}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition shrink-0 ${
                        copiedCode === activeCode
                          ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                          : 'border-slate-700 bg-slate-800 text-slate-200 hover:border-brand-500/50 hover:bg-slate-700 hover:text-white'
                      }`}
                    >
                      {copiedCode === activeCode ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-400" />
                          <span>Copied!</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          <span>Copy Code</span>
                        </>
                      )}
                    </button>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400">
                    No active invitation code available. Generate a new code below.
                  </p>
                )}

                {/* Copy feedback live region */}
                {copyFeedback && (
                  <p
                    role="status"
                    aria-live="polite"
                    data-testid="copy-invite-feedback"
                    className="text-[11px] font-medium text-emerald-300"
                  >
                    {copyFeedback}
                  </p>
                )}

                {/* Expiry & Trip Lock metadata */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2 text-[11px] text-slate-400">
                  <span
                    data-testid="trip-invitation-expiry"
                    className={`inline-flex items-center gap-1 ${
                      primaryExpiry.isExpired ? 'text-amber-300' : 'text-slate-400'
                    }`}
                  >
                    <Clock className="h-3 w-3 shrink-0" />
                    <span>{primaryExpiry.label}</span>
                  </span>
                  {isClosed && (
                    <span className="inline-flex items-center gap-1 text-amber-300">
                      <Lock className="h-3 w-3 shrink-0" />
                      <span>Room Locked</span>
                    </span>
                  )}
                </div>
              </div>

              {/* Leader-only Management Controls */}
              {!isClosed && (
                <div
                  data-testid="trip-invitation-manage-controls"
                  className="flex flex-wrap items-center gap-2 min-w-0"
                >
                  <label className="sr-only" htmlFor="invite-role-select">
                    Role for regenerated invitation
                  </label>
                  <select
                    id="invite-role-select"
                    data-testid="invite-role-select"
                    value={selectedRole}
                    onChange={(e) => setSelectedRole(e.target.value as InvitableRole)}
                    disabled={isGenerating}
                    className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-brand-500 focus:outline-none min-w-0"
                  >
                    <option value="planner">Join as Planner</option>
                    <option value="viewer">Join as Viewer</option>
                  </select>

                  <button
                    type="button"
                    data-testid="regenerate-invite-btn"
                    onClick={handleRegenerate}
                    disabled={isGenerating}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-brand-500/40 bg-brand-500/15 px-3 py-1.5 text-xs font-semibold text-brand-300 hover:bg-brand-500/25 hover:text-white disabled:opacity-50 transition"
                  >
                    {isGenerating ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <RefreshCw className="h-3.5 w-3.5" />
                    )}
                    <span>Regenerate Code</span>
                  </button>
                </div>
              )}

              {/* Expandable History & Revocation Drawer */}
              {data.invitations.length > 0 && (
                <div className="border-t border-slate-800/80 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowAllInvitations((v) => !v)}
                    className="flex w-full items-center justify-between text-[11px] font-medium text-slate-400 hover:text-slate-200 transition"
                  >
                    <span>Invitation History ({data.invitations.length})</span>
                    {showAllInvitations ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </button>

                  {showAllInvitations && (
                    <ul className="mt-2 space-y-1.5 max-h-48 overflow-y-auto pr-1">
                      {data.invitations.map((inv) => {
                        const invExpiry = formatInvitationExpiry(inv.expiresAt);
                        return (
                          <li
                            key={inv.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-2 text-[11px]"
                          >
                            <div className="min-w-0 space-y-0.5">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <code className="font-mono font-semibold text-slate-200 break-all">
                                  {inv.code || '—'}
                                </code>
                                <span
                                  className={`rounded border px-1.5 py-0.2 text-[9px] font-semibold uppercase ${
                                    STATUS_BADGE_STYLES[inv.status] ||
                                    STATUS_BADGE_STYLES.pending
                                  }`}
                                >
                                  {inv.status}
                                </span>
                                <span className="text-[10px] text-sky-300 uppercase">
                                  {inv.assignedRole}
                                </span>
                              </div>
                              <p className="text-[10px] text-slate-500">{invExpiry.label}</p>
                            </div>

                            {inv.status === 'pending' && (
                              <button
                                type="button"
                                onClick={() => handleRevoke(inv)}
                                disabled={revokingId === inv.id}
                                className="inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[10px] font-semibold text-rose-300 hover:bg-rose-500/20 disabled:opacity-50 transition shrink-0"
                                title="Revoke invitation"
                              >
                                {revokingId === inv.id ? (
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                ) : (
                                  <Ban className="h-3 w-3" />
                                )}
                                <span>Revoke</span>
                              </button>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              )}
            </>
          ) : (
            /* Non-Leader Member Masked View (RBAC Enforced) */
            <div
              data-testid="trip-invitation-masked-view"
              className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <code className="font-mono text-xs font-semibold text-slate-400">
                  {maskedDisplayCode}
                </code>
                {primaryInvitation && (
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      STATUS_BADGE_STYLES[primaryStatus] || STATUS_BADGE_STYLES.pending
                    }`}
                  >
                    {primaryStatus}
                  </span>
                )}
              </div>
              <div className="flex items-start gap-2 text-[11px] text-slate-400">
                <Shield className="h-3.5 w-3.5 text-slate-500 shrink-0 mt-0.5" />
                <span>
                  Only the Trip Leader can view, copy, or manage invitation codes for this
                  room.
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
};
