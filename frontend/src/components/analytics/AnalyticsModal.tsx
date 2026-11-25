/**
 * TRAVELMATE AI — Comprehensive Trip Analytics & Decimal Audit Modal
 *
 * Displays authoritative planning analytics across five specialized modules:
 * 1. Session Duration & Concurrency (SessionDurationCard)
 * 2. Grounded AI Concierge Performance (AIConciergeUsageCard)
 * 3. Conflict Lifecycle & Consensuses (ConflictLifecycleCard)
 * 4. Comprehensive Budget Accounting (BudgetAccountingCard)
 * 5. Verifiable 100% Decimal Reconciliation Audit (LedgerReconciliationCard)
 *
 * Implements accessible modal semantics, escape-key dismissal, background lock,
 * stale-response guards, and robust error/retry states (401, 403, 404, generic).
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Lock,
  MapPin,
  RefreshCw,
  X,
  Loader2,
} from 'lucide-react';
import type { TripAnalyticsResponse } from '../../types';
import { apiClient, ApiClientError } from '../../services/api';
import { SessionDurationCard } from './SessionDurationCard';
import { AIConciergeUsageCard } from './AIConciergeUsageCard';
import { ConflictLifecycleCard } from './ConflictLifecycleCard';
import { BudgetAccountingCard } from './BudgetAccountingCard';
import { LedgerReconciliationCard } from './LedgerReconciliationCard';

export interface AnalyticsModalProps {
  tripId: string;
  isOpen: boolean;
  onClose: () => void;
}

export const AnalyticsModal: React.FC<AnalyticsModalProps> = ({
  tripId,
  isOpen,
  onClose,
}) => {
  const [analytics, setAnalytics] = useState<TripAnalyticsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | Error | null>(null);

  const modalRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previouslyFocusedElementRef = useRef<HTMLElement | null>(null);
  const requestSeqRef = useRef<number>(0);
  const isMountedRef = useRef<boolean>(true);

  // Centralized data loader with strict sequence guard & unmount protection
  const loadAnalytics = useCallback(async (targetTripId: string) => {
    if (!targetTripId) return;

    const seq = ++requestSeqRef.current;
    setIsLoading(true);
    setError(null);
    setAnalytics(null);

    try {
      const data = await apiClient.getTripAnalytics(targetTripId);
      if (isMountedRef.current && requestSeqRef.current === seq) {
        setAnalytics(data);
        setError(null);
      }
    } catch (err) {
      if (isMountedRef.current && requestSeqRef.current === seq) {
        if (err instanceof ApiClientError || err instanceof Error) {
          setError(err);
        } else {
          setError(new Error('An unexpected error occurred while fetching analytics.'));
        }
      }
    } finally {
      if (isMountedRef.current && requestSeqRef.current === seq) {
        setIsLoading(false);
      }
    }
  }, []);

  const handleRetry = useCallback(() => {
    if (tripId) {
      loadAnalytics(tripId);
    }
  }, [tripId, loadAnalytics]);

  // Load analytics whenever modal opens or tripId changes
  useEffect(() => {
    isMountedRef.current = true;

    if (!isOpen || !tripId) {
      // Invalidate any in-flight requests if closed
      requestSeqRef.current++;
      setAnalytics(null);
      setError(null);
      setIsLoading(false);
      return;
    }

    loadAnalytics(tripId);

    return () => {
      // Invalidate in-flight requests on dependency change or close
      requestSeqRef.current++;
    };
  }, [isOpen, tripId, loadAnalytics]);

  // Track unmount lifecycle
  useEffect(() => {
    return () => {
      isMountedRef.current = false;
      requestSeqRef.current++;
    };
  }, []);

  // Keyboard accessibility: Focus trap, initial focus, escape dismissal, and focus restoration
  useEffect(() => {
    if (!isOpen) return;

    // 1. Capture previously focused element to restore when modal closes
    previouslyFocusedElementRef.current = document.activeElement as HTMLElement | null;

    // 2. Lock body scroll
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    // 3. Move initial focus into the dialog
    const focusTimer = setTimeout(() => {
      if (!modalRef.current) return;
      if (closeBtnRef.current) {
        closeBtnRef.current.focus();
      } else {
        const focusableSelectors =
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
        const firstFocusable = modalRef.current.querySelector<HTMLElement>(focusableSelectors);
        if (firstFocusable) {
          firstFocusable.focus();
        } else {
          modalRef.current.focus();
        }
      }
    }, 20);

    // 4. Focus Trap & Escape key listener
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
        return;
      }

      if (e.key === 'Tab') {
        if (!modalRef.current) return;

        const focusableSelectors =
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
        const focusables = Array.from(
          modalRef.current.querySelectorAll<HTMLElement>(focusableSelectors)
        ).filter((el) => el.offsetParent !== null || el.getClientRects().length > 0);

        if (focusables.length === 0) {
          e.preventDefault();
          modalRef.current.focus();
          return;
        }

        const firstElement = focusables[0];
        const lastElement = focusables[focusables.length - 1];

        if (e.shiftKey) {
          // Shift + Tab: wrap from first to last
          if (
            document.activeElement === firstElement ||
            !modalRef.current.contains(document.activeElement)
          ) {
            e.preventDefault();
            lastElement.focus();
          }
        } else {
          // Tab: wrap from last to first
          if (
            document.activeElement === lastElement ||
            !modalRef.current.contains(document.activeElement)
          ) {
            e.preventDefault();
            firstElement.focus();
          }
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);

    return () => {
      clearTimeout(focusTimer);
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = originalOverflow;

      // 5. Restore focus to previously focused element
      if (
        previouslyFocusedElementRef.current &&
        typeof previouslyFocusedElementRef.current.focus === 'function'
      ) {
        previouslyFocusedElementRef.current.focus();
      }
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  // Determine user-friendly error details based on normalized HTTP status
  const getErrorContent = (err: ApiClientError | Error) => {
    if (err instanceof ApiClientError) {
      switch (err.status) {
        case 401:
          return {
            title: 'Authentication Required',
            description:
              'Your session has expired or is unauthorized. Please sign in again to access trip analytics.',
            severity: 'amber',
            icon: <AlertTriangle className="h-6 w-6 text-amber-400" />,
            allowRetry: false,
          };
        case 403:
          return {
            title: 'Permission Denied',
            description:
              'You do not have permission to view analytics for this trip room. Only authorized room members can inspect financial and reconciliation records.',
            severity: 'amber',
            icon: <Lock className="h-6 w-6 text-amber-400" />,
            allowRetry: false,
          };
        case 404:
          return {
            title: 'Trip Analytics Not Found',
            description:
              'The requested trip or its analytics record could not be found. The room may have been deleted or archived.',
            severity: 'rose',
            icon: <AlertCircle className="h-6 w-6 text-rose-400" />,
            allowRetry: false,
          };
        default:
          return {
            title: 'Failed to Load Trip Analytics',
            description:
              err.message || 'Unable to retrieve authoritative trip analytics from the server.',
            severity: 'rose',
            icon: <AlertCircle className="h-6 w-6 text-rose-400" />,
            allowRetry: true,
          };
      }
    }

    return {
      title: 'Unexpected Analytics Error',
      description: err.message || 'An unexpected failure occurred while loading trip analytics.',
      severity: 'rose',
      icon: <AlertCircle className="h-6 w-6 text-rose-400" />,
      allowRetry: true,
    };
  };

  const errorInfo = error ? getErrorContent(error) : null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="analytics-modal-title"
      aria-describedby="analytics-modal-description"
      data-testid="analytics-modal-backdrop"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3 sm:p-6 backdrop-blur-md overflow-hidden animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        ref={modalRef}
        tabIndex={-1}
        data-testid="analytics-modal-dialog"
        className="w-full max-w-6xl rounded-3xl border border-slate-800 bg-slate-950 p-4 sm:p-6 shadow-2xl transition max-h-[92vh] flex flex-col overflow-hidden text-slate-100 focus:outline-none"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Sticky Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4 shrink-0">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-500/10 border border-brand-500/30 text-brand-400">
                <BarChart3 className="h-4 w-4" />
              </div>
              <h2
                id="analytics-modal-title"
                data-testid="analytics-modal-title"
                className="text-lg sm:text-xl font-bold tracking-tight text-white flex items-center gap-2"
              >
                Trip Analytics &amp; Decimal Audit
              </h2>
            </div>
            <p
              id="analytics-modal-description"
              className="text-xs text-slate-400 max-w-2xl"
            >
              Authoritative multi-factor engagement timeline, AI concierge performance, and
              verifiable 100% exact Decimal reconciliation audit.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {/* Quick Metadata Badge Pills (when loaded) */}
            {analytics && (
              <div className="hidden sm:flex items-center gap-1.5 text-xs">
                <span
                  data-testid="analytics-trip-name"
                  className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-slate-200"
                >
                  {analytics.tripName}
                </span>
                <span
                  data-testid="analytics-destination"
                  className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-400 flex items-center gap-1"
                >
                  <MapPin className="h-3 w-3 text-slate-500" />
                  {analytics.destination}
                </span>
                <span
                  data-testid="analytics-status"
                  className="rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-[11px] font-mono uppercase text-brand-400"
                >
                  {analytics.status}
                </span>
                <span
                  data-testid="analytics-currency"
                  className="rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-[11px] font-mono text-emerald-400"
                >
                  {analytics.currency}
                </span>
              </div>
            )}

            {/* Accessible Dismiss Control */}
            <button
              ref={closeBtnRef}
              type="button"
              onClick={onClose}
              data-testid="analytics-modal-close-btn"
              aria-label="Close analytics dialog"
              className="rounded-xl border border-slate-800 bg-slate-900 p-2 text-slate-400 hover:border-slate-700 hover:bg-slate-800 hover:text-white transition focus:outline-none focus:ring-2 focus:ring-brand-500"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Modal Scrollable Body */}
        <div className="flex-1 overflow-y-auto py-5 pr-1 space-y-6">
          {/* Loading State */}
          {isLoading && (
            <div
              data-testid="analytics-loading-indicator"
              className="flex flex-col items-center justify-center py-20 space-y-4"
            >
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-500/10 border border-brand-500/30 text-brand-400">
                <Loader2 className="h-7 w-7 animate-spin" />
              </div>
              <div className="text-center space-y-1">
                <h3 className="text-sm font-semibold text-white">
                  Loading Authoritative Trip Analytics...
                </h3>
                <p className="text-xs text-slate-400 font-mono">
                  GET /api/v1/trips/{tripId}/analytics
                </p>
              </div>
            </div>
          )}

          {/* Error State */}
          {!isLoading && errorInfo && (
            <div
              data-testid="analytics-error-container"
              className={`rounded-2xl border p-8 text-center space-y-4 max-w-lg mx-auto ${
                errorInfo.severity === 'amber'
                  ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
                  : 'border-rose-500/30 bg-rose-500/10 text-rose-200'
              }`}
            >
              <div
                className={`mx-auto flex h-12 w-12 items-center justify-center rounded-2xl ${
                  errorInfo.severity === 'amber'
                    ? 'bg-amber-500/20 text-amber-400'
                    : 'bg-rose-500/20 text-rose-400'
                }`}
              >
                {errorInfo.icon}
              </div>
              <div className="space-y-1.5">
                <h3 className="text-base font-bold text-white">{errorInfo.title}</h3>
                <p
                  data-testid="analytics-error-message"
                  className="text-xs text-slate-300 leading-relaxed"
                >
                  {errorInfo.description}
                </p>
              </div>

              {errorInfo.allowRetry && (
                <div className="pt-2">
                  <button
                    type="button"
                    onClick={handleRetry}
                    data-testid="analytics-retry-btn"
                    className="inline-flex items-center gap-2 rounded-xl bg-slate-800 border border-slate-700 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-700 transition"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>Retry Analytics Query</span>
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Success Content: Five Approved Metric Subcomponents */}
          {!isLoading && !error && analytics && (
            <div data-testid="analytics-content-container" className="space-y-6">
              {/* Row 1: Session Duration (Timeline) & AI Concierge Usage (Latency) */}
              <div className="grid gap-6 lg:grid-cols-2">
                <SessionDurationCard metrics={analytics.sessionMetrics} />
                <AIConciergeUsageCard usage={analytics.aiUsage} />
              </div>

              {/* Row 2: Conflict Detection & Resolution Lifecycle */}
              <ConflictLifecycleCard conflictMetrics={analytics.conflictMetrics} />

              {/* Row 3: Comprehensive Budget Accounting & Participant Headroom */}
              <BudgetAccountingCard
                budget={analytics.budgetAccounting}
                currency={analytics.currency}
              />

              {/* Row 4: Verifiable 100% Decimal Reconciliation Audit Receipt */}
              <LedgerReconciliationCard
                audit={analytics.ledgerAudit}
                currency={analytics.currency}
              />
            </div>
          )}
        </div>

        {/* Modal Sticky Footer */}
        <div className="flex items-center justify-between border-t border-slate-800/80 pt-4 shrink-0 text-xs text-slate-500">
          <div className="flex items-center gap-1.5 font-mono text-[11px]">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
            <span>Authoritative Trip War Room Analytics Engine</span>
          </div>

          <button
            type="button"
            onClick={onClose}
            data-testid="analytics-modal-footer-close"
            className="rounded-xl border border-slate-800 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:bg-slate-800 hover:text-white transition focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
