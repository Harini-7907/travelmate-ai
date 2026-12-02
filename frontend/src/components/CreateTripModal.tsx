/**
 * TRAVELMATE AI — Interactive Trip Creation Modal (Milestone 8.1)
 *
 * Provides an interactive, validated form allowing authenticated users
 * to create a new Trip Room and immediately enter its live War Room.
 *
 * Currency Architecture Note:
 * Trip currency is determined authoritatively by the destination catalog
 * (or standard EUR fallback) on the backend. Currency is NOT user-selectable
 * or user-editable, preventing misleading financial configuration.
 */

import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Compass,
  DollarSign,
  Info,
  Loader2,
  Lock,
  MapPin,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../services/api';
import {
  type DestinationCurrencyInfo,
  KNOWN_DATASET_DESTINATIONS,
  POPULAR_DESTINATIONS,
  resolveDestinationCurrency,
} from '../services/currency';
import type { TripCreateRequest, TripResponse } from '../types';

export type { DestinationCurrencyInfo };
export { KNOWN_DATASET_DESTINATIONS, POPULAR_DESTINATIONS, resolveDestinationCurrency };

export interface CreateTripModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTripCreated: (trip: TripResponse) => void;
}

interface FormErrors {
  name?: string;
  destination?: string;
  startDate?: string;
  endDate?: string;
  totalBudget?: string;
  maxParticipants?: string;
}

export const CreateTripModal: React.FC<CreateTripModalProps> = ({
  isOpen,
  onClose,
  onTripCreated,
}) => {
  const [name, setName] = useState('');
  const [destination, setDestination] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [totalBudget, setTotalBudget] = useState('');
  const [maxParticipants, setMaxParticipants] = useState('8');

  const [formErrors, setFormErrors] = useState<FormErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);

  // Derived currency based on current destination input
  const currencyInfo = resolveDestinationCurrency(destination);

  // Reset form on open
  useEffect(() => {
    if (isOpen) {
      setName('');
      setDestination('');
      setStartDate('');
      setEndDate('');
      setTotalBudget('');
      setMaxParticipants('8');
      setFormErrors({});
      setServerError(null);
      setIsSubmitting(false);
      setIsSuccess(false);
    }
  }, [isOpen]);

  // Handle escape key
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

  const handleSelectQuickDestination = (destName: string) => {
    setDestination(destName);
    if (formErrors.destination) {
      setFormErrors((prev) => ({ ...prev, destination: undefined }));
    }
  };

  const validateForm = (): boolean => {
    const errors: FormErrors = {};

    // Destination validation
    const trimmedDest = destination.trim();
    if (!trimmedDest) {
      errors.destination = 'Destination is required.';
    } else if (trimmedDest.length < 2) {
      errors.destination = 'Destination must be at least 2 characters.';
    }

    // Name validation (optional, but if provided must be >= 2 chars)
    if (name.trim() && name.trim().length < 2) {
      errors.name = 'Trip name must be at least 2 characters.';
    }

    // Date validation
    if (!startDate) {
      errors.startDate = 'Start date is required.';
    }
    if (!endDate) {
      errors.endDate = 'End date is required.';
    }
    if (startDate && endDate && endDate < startDate) {
      errors.endDate = 'End date cannot precede start date.';
    }

    // Budget validation
    const parsedBudget = parseFloat(totalBudget);
    if (!totalBudget.trim()) {
      errors.totalBudget = 'Total group budget is required.';
    } else if (Number.isNaN(parsedBudget) || parsedBudget <= 0) {
      errors.totalBudget = 'Budget must be a positive amount.';
    }

    // Max participants validation
    const parsedParticipants = parseInt(maxParticipants, 10);
    if (Number.isNaN(parsedParticipants) || parsedParticipants < 1 || parsedParticipants > 50) {
      errors.maxParticipants = 'Participants must be between 1 and 50.';
    }

    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setServerError(null);

    // Prevent duplicate submission if already in-flight
    if (isSubmitting) return;

    if (!validateForm()) return;

    setIsSubmitting(true);

    try {
      // NOTE: Currency is NOT sent as a request field because backend derives currency
      // authoritatively from the destination catalog record or standard fallback.
      const payload: TripCreateRequest = {
        destination: destination.trim(),
        startDate,
        endDate,
        totalBudget: parseFloat(parseFloat(totalBudget).toFixed(2)),
        maxParticipants: parseInt(maxParticipants, 10),
      };

      if (name.trim()) {
        payload.name = name.trim();
      }

      const createdTrip = await apiClient.createTrip(payload);
      setIsSuccess(true);

      // Transition smoothly
      setTimeout(() => {
        onTripCreated(createdTrip);
        onClose();
      }, 400);
    } catch (err) {
      setIsSubmitting(false);
      if (err instanceof ApiClientError) {
        setServerError(err.message || 'Failed to create trip.');
      } else if (err instanceof Error) {
        setServerError(err.message);
      } else {
        setServerError('An unexpected error occurred while creating the trip.');
      }
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-trip-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm animate-fadeIn"
      onClick={!isSubmitting ? onClose : undefined}
    >
      <div
        className="relative w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4 bg-slate-900/80">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-400 border border-brand-500/30">
              <Compass className="h-5 w-5" />
            </div>
            <div>
              <h2 id="create-trip-modal-title" className="text-lg font-bold text-white">
                Create Trip War Room
              </h2>
              <p className="text-xs text-slate-400">
                Launch a collaborative itinerary canvas for your group.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close modal"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white transition disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Server Error Alert */}
        {serverError && (
          <div className="mx-6 mt-4 flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
            <div className="flex-1">
              <span className="font-semibold text-rose-200">Error: </span>
              {serverError}
            </div>
          </div>
        )}

        {/* Modal Form */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4 max-h-[75vh] overflow-y-auto">
          {/* Destination */}
          <div className="space-y-1.5">
            <label
              htmlFor="trip-destination"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Destination <span className="text-rose-400">*</span>
            </label>
            <div className="relative">
              <MapPin className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                id="trip-destination"
                type="text"
                required
                value={destination}
                onChange={(e) => {
                  setDestination(e.target.value);
                  if (formErrors.destination) {
                    setFormErrors((prev) => ({ ...prev, destination: undefined }));
                  }
                }}
                placeholder="e.g. Lisbon, Portugal"
                className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 transition ${
                  formErrors.destination
                    ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                    : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                }`}
              />
            </div>
            {formErrors.destination && (
              <p className="text-xs text-rose-400 font-medium">{formErrors.destination}</p>
            )}

            {/* Quick Destination Pills */}
            <div className="flex flex-wrap gap-1.5 pt-1">
              <span className="text-[11px] text-slate-500 self-center mr-1">Suggestions:</span>
              {POPULAR_DESTINATIONS.map((dest) => (
                <button
                  key={dest.name}
                  type="button"
                  onClick={() => handleSelectQuickDestination(dest.name)}
                  className={`rounded-lg border px-2 py-0.5 text-[11px] font-medium transition ${
                    destination === dest.name
                      ? 'border-brand-500/50 bg-brand-500/20 text-brand-300'
                      : 'border-slate-800 bg-slate-950/40 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                  }`}
                >
                  {dest.name} ({dest.code})
                </button>
              ))}
            </div>
          </div>

          {/* Trip Name / Title */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor="trip-name"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Trip Name
              </label>
              <span className="text-[11px] text-slate-500">Optional</span>
            </div>
            <div className="relative">
              <Compass className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                id="trip-name"
                type="text"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (formErrors.name) {
                    setFormErrors((prev) => ({ ...prev, name: undefined }));
                  }
                }}
                placeholder={destination ? `${destination} Trip` : 'e.g. Lisbon Autumn War Room'}
                className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 transition ${
                  formErrors.name
                    ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                    : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                }`}
              />
            </div>
            {formErrors.name && (
              <p className="text-xs text-rose-400 font-medium">{formErrors.name}</p>
            )}
          </div>

          {/* Dates: Start Date & End Date */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor="trip-start-date"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Start Date <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <Calendar className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="trip-start-date"
                  type="date"
                  required
                  value={startDate}
                  onChange={(e) => {
                    setStartDate(e.target.value);
                    if (formErrors.startDate) {
                      setFormErrors((prev) => ({ ...prev, startDate: undefined }));
                    }
                    if (formErrors.endDate && endDate && e.target.value <= endDate) {
                      setFormErrors((prev) => ({ ...prev, endDate: undefined }));
                    }
                  }}
                  className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:outline-none focus:ring-1 transition ${
                    formErrors.startDate
                      ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                      : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                  }`}
                />
              </div>
              {formErrors.startDate && (
                <p className="text-xs text-rose-400 font-medium">{formErrors.startDate}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="trip-end-date"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                End Date <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <Calendar className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="trip-end-date"
                  type="date"
                  required
                  value={endDate}
                  min={startDate || undefined}
                  onChange={(e) => {
                    setEndDate(e.target.value);
                    if (formErrors.endDate) {
                      setFormErrors((prev) => ({ ...prev, endDate: undefined }));
                    }
                  }}
                  className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:outline-none focus:ring-1 transition ${
                    formErrors.endDate
                      ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                      : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                  }`}
                />
              </div>
              {formErrors.endDate && (
                <p className="text-xs text-rose-400 font-medium">{formErrors.endDate}</p>
              )}
            </div>
          </div>

          {/* Budget & Non-Editable Destination-Derived Currency */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
            <div className="space-y-1.5 sm:col-span-2">
              <label
                htmlFor="trip-budget"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Total Group Budget <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <DollarSign className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="trip-budget"
                  type="number"
                  step="0.01"
                  min="1"
                  required
                  value={totalBudget}
                  onChange={(e) => {
                    setTotalBudget(e.target.value);
                    if (formErrors.totalBudget) {
                      setFormErrors((prev) => ({ ...prev, totalBudget: undefined }));
                    }
                  }}
                  placeholder="1500.00"
                  className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 transition ${
                    formErrors.totalBudget
                      ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                      : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                  }`}
                />
              </div>
              {formErrors.totalBudget && (
                <p className="text-xs text-rose-400 font-medium">{formErrors.totalBudget}</p>
              )}
            </div>

            {/* Read-Only Platform Currency Display */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Currency
                </label>
                <span className="text-[10px] text-slate-500">Non-editable</span>
              </div>
              <div
                data-testid="destination-derived-currency"
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/40 px-3 py-2 text-sm font-medium text-slate-300"
                title="EUR is the standard platform currency across all trips, budgets, and AI concierge planning."
              >
                <span className="font-bold text-brand-400 font-mono">
                  {currencyInfo.code} ({currencyInfo.symbol})
                </span>
                <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
                  <Lock className="h-3 w-3 text-slate-500" />
                  <span>Fixed</span>
                </span>
              </div>
            </div>
          </div>

          {/* Platform Currency Note */}
          <div className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/30 p-2.5 text-xs text-slate-400">
            <Info className="h-3.5 w-3.5 shrink-0 text-brand-400 mt-0.5" />
            <p className="leading-relaxed text-[11px]">
              <span className="text-slate-200 font-semibold font-mono">{currencyInfo.code} ({currencyInfo.symbol})</span> is the platform currency across all trips, budgets, and AI concierge planning. The backend does not store custom trip currencies.
            </p>
          </div>

          {/* Max Participants */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor="trip-max-participants"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Max Participants
              </label>
              <span className="text-[11px] text-slate-500">1 to 50 co-travelers</span>
            </div>
            <div className="relative">
              <Users className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                id="trip-max-participants"
                type="number"
                min="1"
                max="50"
                value={maxParticipants}
                onChange={(e) => {
                  setMaxParticipants(e.target.value);
                  if (formErrors.maxParticipants) {
                    setFormErrors((prev) => ({ ...prev, maxParticipants: undefined }));
                  }
                }}
                className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:outline-none focus:ring-1 transition ${
                  formErrors.maxParticipants
                    ? 'border-rose-500/80 focus:border-rose-500 focus:ring-rose-500'
                    : 'border-slate-800 focus:border-brand-500 focus:ring-brand-500'
                }`}
              />
            </div>
            {formErrors.maxParticipants && (
              <p className="text-xs text-rose-400 font-medium">{formErrors.maxParticipants}</p>
            )}
          </div>

          {/* Submit & Cancel Buttons */}
          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800/80">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="rounded-xl border border-slate-800 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800 hover:text-white transition disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting || isSuccess}
              data-testid="create-trip-submit-btn"
              className="flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2 text-xs font-semibold text-white shadow-lg shadow-brand-600/25 hover:bg-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 focus:ring-offset-slate-900 disabled:opacity-50 transition"
            >
              {isSuccess ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  <span>War Room Created!</span>
                </>
              ) : isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Creating War Room...</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  <span>Create &amp; Enter War Room</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
