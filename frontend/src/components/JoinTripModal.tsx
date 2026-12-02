/**
 * TRAVELMATE AI — Join Trip by Invitation Code Modal
 *
 * Allows authenticated users to join an existing Trip Room using an invitation code
 * issued by a Trip Leader via POST /api/v1/invitations/join.
 *
 * Implements:
 * - Client-side code normalization & validation (3..64 chars, allowed charset)
 * - Duplicate-submission guard (ref + disabled state while request is in flight)
 * - Structured error feedback for invalid, expired, revoked, already-used,
 *   email-mismatched, capacity-full, locked, and duplicate-membership errors
 * - Success confirmation with assigned role, background dashboard refresh,
 *   and one-click navigation into the newly joined War Room
 */

import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Key,
  Loader2,
  MapPin,
  ShieldCheck,
  X,
} from 'lucide-react';
import { apiClient } from '../services/api';
import {
  mapJoinErrorMessage,
  validateInviteCodeInput,
  type JoinErrorDisplay,
} from '../services/invitations';
import type { JoinTripResponse } from '../types';

export interface JoinTripModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTripJoined: (response: JoinTripResponse) => void | Promise<void>;
  onOpenTrip: (tripId: string) => void;
}

export const JoinTripModal: React.FC<JoinTripModalProps> = ({
  isOpen,
  onClose,
  onTripJoined,
  onOpenTrip,
}) => {
  const [codeInput, setCodeInput] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<JoinErrorDisplay | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [joinedResult, setJoinedResult] = useState<JoinTripResponse | null>(null);

  // Ref-level lock guarantees zero duplicate submissions from rapid double-clicks/Enter
  const inFlightRef = useRef(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (isOpen) {
      setCodeInput('');
      setValidationError(null);
      setServerError(null);
      setIsSubmitting(false);
      setJoinedResult(null);
      inFlightRef.current = false;
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [isOpen]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen && !isSubmitting) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (inFlightRef.current || isSubmitting) return;

    const check = validateInviteCodeInput(codeInput);
    if (!check.valid) {
      setValidationError(check.error || 'Invalid invitation code.');
      setServerError(null);
      return;
    }

    inFlightRef.current = true;
    setIsSubmitting(true);
    setValidationError(null);
    setServerError(null);

    try {
      const response = await apiClient.joinTripByCode({
        inviteCode: check.normalized,
      });
      setJoinedResult(response);
      try {
        await onTripJoined(response);
      } catch {
        // Non-blocking dashboard refresh
      }
    } catch (err) {
      setServerError(mapJoinErrorMessage(err));
    } finally {
      inFlightRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget && !isSubmitting) {
      onClose();
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="join-trip-modal-title"
      data-testid="join-trip-modal"
      onClick={handleBackdropClick}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-3 sm:p-4 overflow-y-auto"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden max-h-[92vh] overflow-y-auto">
        {/* Modal Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 p-4 sm:p-5">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-brand-500/30 bg-brand-500/15 text-brand-400">
              <Key className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2
                id="join-trip-modal-title"
                className="text-base font-bold text-white truncate"
              >
                Join a Trip Room
              </h2>
              <p className="text-xs text-slate-400 truncate">
                Enter the invitation code shared by your Trip Leader.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close Join Trip dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-50 transition shrink-0"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-4 sm:p-5">
          {joinedResult ? (
            /* Success State */
            <div
              data-testid="join-trip-success"
              className="space-y-4"
            >
              <div className="flex items-start gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5">
                <CheckCircle2 className="h-5 w-5 text-emerald-400 shrink-0 mt-0.5" />
                <div className="space-y-1 min-w-0">
                  <p className="text-sm font-bold text-emerald-200">
                    Joined Trip Room Successfully
                  </p>
                  <p className="text-xs text-emerald-300/90">
                    Your Dashboard has been updated with this trip.
                  </p>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-white break-words">
                    {joinedResult.trip.name}
                  </h3>
                  <span
                    data-testid="join-trip-assigned-role"
                    className="inline-flex items-center gap-1 rounded-full border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase text-sky-300 shrink-0"
                  >
                    <ShieldCheck className="h-3 w-3" />
                    {joinedResult.membership.roomRole}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-slate-500 shrink-0" />
                    <span>{joinedResult.trip.destination}</span>
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="h-3.5 w-3.5 text-slate-500 shrink-0" />
                    <span>
                      {joinedResult.trip.startDate} – {joinedResult.trip.endDate}
                    </span>
                  </span>
                </div>
              </div>

              <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-1">
                <button
                  type="button"
                  data-testid="join-trip-done-btn"
                  onClick={onClose}
                  className="w-full sm:w-auto rounded-xl border border-slate-700 bg-slate-800 px-4 py-2.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 hover:text-white transition"
                >
                  View on Dashboard
                </button>
                <button
                  type="button"
                  data-testid="join-trip-open-war-room-btn"
                  onClick={() => onOpenTrip(joinedResult.tripId)}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-brand-600/25 hover:bg-brand-500 transition"
                >
                  <span>Open War Room</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ) : (
            /* Join Form */
            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label
                  htmlFor="join-trip-code-input"
                  className="block text-xs font-semibold text-slate-200"
                >
                  Invitation Code
                </label>
                <input
                  ref={inputRef}
                  id="join-trip-code-input"
                  data-testid="join-trip-code-input"
                  type="text"
                  value={codeInput}
                  onChange={(e) => {
                    setCodeInput(e.target.value);
                    if (validationError) setValidationError(null);
                    if (serverError) setServerError(null);
                  }}
                  placeholder="e.g. AB-7Q2K"
                  autoComplete="off"
                  spellCheck={false}
                  maxLength={64}
                  disabled={isSubmitting}
                  aria-invalid={Boolean(validationError || serverError)}
                  aria-describedby="join-trip-code-help"
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 font-mono text-sm tracking-wider text-white placeholder-slate-500 uppercase focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30 disabled:opacity-60 transition"
                />
                <p id="join-trip-code-help" className="text-[11px] text-slate-400">
                  Codes are case-insensitive and grant the role assigned by the Trip Leader
                  (Planner or Viewer).
                </p>
              </div>

              {validationError && (
                <div
                  role="alert"
                  data-testid="join-trip-validation-error"
                  className="flex items-start gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200"
                >
                  <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                  <span>{validationError}</span>
                </div>
              )}

              {serverError && (
                <div
                  role="alert"
                  data-testid="join-trip-error"
                  className="flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
                >
                  <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
                  <div className="space-y-0.5 min-w-0">
                    <p className="font-semibold text-rose-100">{serverError.title}</p>
                    <p className="text-rose-200/90 break-words">{serverError.message}</p>
                  </div>
                </div>
              )}

              <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={onClose}
                  disabled={isSubmitting}
                  className="w-full sm:w-auto rounded-xl border border-slate-700 bg-slate-800 px-4 py-2.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 hover:text-white disabled:opacity-50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  data-testid="join-trip-submit-btn"
                  disabled={isSubmitting}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-brand-600/25 hover:bg-brand-500 disabled:opacity-60 transition"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>Joining Trip...</span>
                    </>
                  ) : (
                    <>
                      <Key className="h-3.5 w-3.5" />
                      <span>Join Trip</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
