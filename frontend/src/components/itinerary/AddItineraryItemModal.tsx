/**
 * TRAVELMATE AI — Add Itinerary Item Modal
 *
 * Allows planners and leaders to pin catalog venues to a specific trip day
 * with validated time slot windows, split calculation types, and deduplication.
 *
 * If destination venues are unseeded, surfaces a clear message without
 * fabricating synthetic venues.
 */

import React, { useEffect, useState, useCallback } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Clock,
  DollarSign,
  Info,
  Loader2,
  RefreshCw,
  Sparkles,
  Tag,
  X,
} from 'lucide-react';
import { apiClient, ApiClientError } from '../../services/api';
import type {
  ItineraryItemCreateRequest,
  ItineraryItemResponse,
  SplitType,
  VenueResponse,
} from '../../types';

import {
  validateItineraryItemInput,
  type ItineraryItemValidationInput,
} from '../../services/itinerary';

export {
  validateItineraryItemInput,
  type ItineraryItemValidationInput,
};

export interface AddItineraryItemModalProps {
  isOpen: boolean;
  onClose: () => void;
  tripId: string;
  destination: string;
  totalDays: number;
  initialDayIndex?: number;
  startDateStr?: string | null;
  onItemCreated: (item: ItineraryItemResponse) => void;
}

export const AddItineraryItemModal: React.FC<AddItineraryItemModalProps> = ({
  isOpen,
  onClose,
  tripId,
  destination,
  totalDays,
  initialDayIndex = 0,
  startDateStr,
  onItemCreated,
}) => {
  const [venues, setVenues] = useState<VenueResponse[]>([]);
  const [isLoadingVenues, setIsLoadingVenues] = useState(false);
  const [venueError, setVenueError] = useState<string | null>(null);

  const [selectedVenueId, setSelectedVenueId] = useState('');
  const [selectedDayIndex, setSelectedDayIndex] = useState(initialDayIndex);
  const [startTime, setStartTime] = useState('10:00');
  const [endTime, setEndTime] = useState('12:00');
  const [splitType, setSplitType] = useState<SplitType>('even');
  const [customCostOverride, setCustomCostOverride] = useState('');
  const [notes, setNotes] = useState('');

  const [formErrors, setFormErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);

  // Fetch venues from backend catalog with explicit error and empty handling
  const fetchVenues = useCallback(async () => {
    if (!destination) return;
    setIsLoadingVenues(true);
    setVenueError(null);
    try {
      const res = await apiClient.getDestinationVenues(destination);
      const fetchedVenues = res.venues || [];
      setVenues(fetchedVenues);
      if (fetchedVenues.length > 0) {
        setSelectedVenueId(fetchedVenues[0].venueId || fetchedVenues[0].id);
      } else {
        setSelectedVenueId('');
      }
    } catch (err) {
      setVenueError(
        err instanceof Error ? err.message : 'Failed to query destination venue catalog'
      );
      setVenues([]);
      setSelectedVenueId('');
    } finally {
      setIsLoadingVenues(false);
    }
  }, [destination]);

  // Fetch venues whenever modal opens or destination changes
  useEffect(() => {
    if (isOpen && destination) {
      setSelectedDayIndex(initialDayIndex);
      setStartTime('10:00');
      setEndTime('12:00');
      setSplitType('even');
      setCustomCostOverride('');
      setNotes('');
      setFormErrors({});
      setServerError(null);
      setIsSuccess(false);

      fetchVenues();
    }
  }, [isOpen, destination, initialDayIndex, fetchVenues]);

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

  const validateForm = (): boolean => {
    const errors = validateItineraryItemInput({
      venueId: selectedVenueId,
      dayIndex: selectedDayIndex,
      totalDays,
      startTime,
      endTime,
      customCostOverride,
    });
    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setServerError(null);

    if (isSubmitting) return;
    if (!validateForm()) return;

    setIsSubmitting(true);

    try {
      const clientRequestId = `client_req_${Date.now()}_${Math.random().toString(36).substring(2, 8)}`;
      const payload: ItineraryItemCreateRequest = {
        venueId: selectedVenueId.trim(),
        dayIndex: selectedDayIndex,
        startTime,
        endTime,
        splitType,
        clientRequestId,
      };

      if (customCostOverride.trim()) {
        payload.customCostOverride = parseFloat(parseFloat(customCostOverride).toFixed(2));
      }

      if (notes.trim()) {
        payload.notes = notes.trim();
      }

      const created = await apiClient.createBoardItem(tripId, payload);
      setIsSuccess(true);

      setTimeout(() => {
        onItemCreated(created);
        onClose();
      }, 350);
    } catch (err) {
      setIsSubmitting(false);
      if (err instanceof ApiClientError) {
        setServerError(err.message || 'Failed to add activity.');
      } else if (err instanceof Error) {
        setServerError(err.message);
      } else {
        setServerError('An unexpected error occurred while creating the itinerary item.');
      }
    }
  };

  const getDayLabel = (idx: number) => {
    if (!startDateStr) return `Day ${idx + 1}`;
    const start = new Date(startDateStr);
    if (Number.isNaN(start.getTime())) return `Day ${idx + 1}`;
    const d = new Date(start);
    d.setDate(d.getDate() + idx);
    const dateFormatted = d.toLocaleDateString('en-US', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
    });
    return `Day ${idx + 1} (${dateFormatted})`;
  };

  const selectedVenue = venues.find((v) => v.venueId === selectedVenueId || v.id === selectedVenueId);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-item-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm animate-fadeIn"
      onClick={!isSubmitting ? onClose : undefined}
    >
      <div
        className="relative w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4 bg-slate-900/80">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-400 border border-brand-500/30">
              <Calendar className="h-5 w-5" />
            </div>
            <div>
              <h2 id="add-item-modal-title" className="text-lg font-bold text-white">
                Add Canvas Activity
              </h2>
              <p className="text-xs text-slate-400">
                Pin a catalog venue to your group itinerary canvas.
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

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4 max-h-[75vh] overflow-y-auto">
          {/* Venue Selection */}
          <div className="space-y-1.5">
            <label
              htmlFor="itinerary-venue-select"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Destination Venue <span className="text-rose-400">*</span>
            </label>

            {isLoadingVenues ? (
              <div
                data-testid="catalog-loading-indicator"
                className="flex items-center gap-2 p-3.5 rounded-xl border border-slate-800 bg-slate-950/60 text-xs text-slate-400"
              >
                <Loader2 className="h-4 w-4 animate-spin text-brand-400 shrink-0" />
                <span>Querying destination catalog for {destination}...</span>
              </div>
            ) : venueError ? (
              /* Network or Service Error */
              <div
                data-testid="catalog-error-state"
                className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300 space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-rose-200">
                    <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
                    <span>Failed to Connect to Destination Catalog</span>
                  </div>
                  <button
                    type="button"
                    data-testid="retry-venues-btn"
                    onClick={fetchVenues}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/20 px-2.5 py-1 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/30 transition"
                  >
                    <RefreshCw className="h-3 w-3" />
                    <span>Retry Connection</span>
                  </button>
                </div>
                <p className="text-[11px] text-rose-300/90 leading-relaxed">
                  {venueError}. Please check your network connection or verify that the backend service is running.
                </p>
              </div>
            ) : venues.length === 0 ? (
              /* Empty Catalog State (Informative, Educational, Role-Aware) */
              <div
                data-testid="unseeded-catalog-warning"
                className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-300 space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-amber-200">
                    <Info className="h-4 w-4 text-amber-400 shrink-0" />
                    <span>Destination Venue Catalog Unpopulated</span>
                  </div>
                  <button
                    type="button"
                    data-testid="retry-venues-btn"
                    onClick={fetchVenues}
                    className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/20 px-2.5 py-1 text-[11px] font-semibold text-amber-200 hover:bg-amber-500/30 transition"
                  >
                    <RefreshCw className="h-3 w-3" />
                    <span>Check Again</span>
                  </button>
                </div>
                <p className="text-[11px] text-amber-300/90 leading-relaxed">
                  There are currently no verified venues or points of interest registered for <span className="font-semibold text-white">{destination}</span> in the platform database.
                </p>
                <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-2.5 text-[11px] text-amber-200/90 leading-relaxed">
                  <span className="font-semibold text-amber-100">Administrator Action Required: </span>
                  Destination datasets must be uploaded and provisioned by an authorized System Administrator (<code className="font-mono text-amber-300">/api/v1/admin/destinations/upload</code> or <code className="font-mono text-amber-300">/seed</code>). Standard planners cannot manually insert unverified venue records.
                </div>
              </div>
            ) : (
              <select
                id="itinerary-venue-select"
                data-testid="itinerary-venue-select"
                value={selectedVenueId}
                onChange={(e) => setSelectedVenueId(e.target.value)}
                className={`w-full rounded-xl border bg-slate-950/80 px-3 py-2 text-sm text-white focus:outline-none focus:ring-1 transition ${
                  formErrors.venue
                    ? 'border-rose-500/80 focus:border-rose-500'
                    : 'border-slate-800 focus:border-brand-500'
                }`}
              >
                {venues.map((v) => (
                  <option key={v.id || v.venueId} value={v.venueId || v.id}>
                    {v.name} ({v.category} — €{v.pricePerPerson.toFixed(2)}/person)
                  </option>
                ))}
              </select>
            )}

            {formErrors.venue && <p className="text-xs text-rose-400">{formErrors.venue}</p>}

            {/* Selected Venue Highlights */}
            {selectedVenue && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-400 bg-slate-950/40 p-2 rounded-lg border border-slate-800/80">
                <span className="capitalize text-slate-300 font-medium">
                  <Tag className="mr-1 inline h-3 w-3 text-brand-400" />
                  {selectedVenue.category}
                </span>
                <span>•</span>
                <span>
                  Hours: {selectedVenue.hours.open} – {selectedVenue.hours.close}
                </span>
                <span>•</span>
                <span>Rating: ★ {selectedVenue.rating}</span>
              </div>
            )}
          </div>

          {/* Empty Catalog Guidance Banner */}
          {venues.length === 0 && !isLoadingVenues && (
            <div
              data-testid="catalog-empty-guidance"
              className="rounded-xl border border-slate-800 bg-slate-950/40 p-3.5 text-xs text-slate-400 space-y-1"
            >
              <p className="font-semibold text-slate-300">Scheduling Blocked</p>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                A verified destination venue is required before scheduling times and budget allocation splits can be configured. Once catalog records are provisioned by an administrator, full scheduling controls will activate automatically.
              </p>
            </div>
          )}

          {/* Day Selection */}
          <div className="space-y-1.5">
            <label
              htmlFor="itinerary-day-select"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Trip Day <span className="text-rose-400">*</span>
            </label>
            <select
              id="itinerary-day-select"
              data-testid="itinerary-day-select"
              disabled={venues.length === 0}
              value={selectedDayIndex}
              onChange={(e) => setSelectedDayIndex(parseInt(e.target.value, 10))}
              className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3 py-2 text-sm text-white focus:border-brand-500 focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {Array.from({ length: totalDays }, (_, idx) => (
                <option key={idx} value={idx}>
                  {getDayLabel(idx)}
                </option>
              ))}
            </select>
            {formErrors.dayIndex && <p className="text-xs text-rose-400">{formErrors.dayIndex}</p>}
          </div>

          {/* Time Slot (Start Time & End Time) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor="itinerary-start-time"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Start Time <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <Clock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="itinerary-start-time"
                  data-testid="itinerary-start-time"
                  type="time"
                  required
                  disabled={venues.length === 0}
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                  className="w-full rounded-xl border border-slate-800 bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:border-brand-500 focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed"
                />
              </div>
              {formErrors.startTime && <p className="text-xs text-rose-400">{formErrors.startTime}</p>}
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="itinerary-end-time"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                End Time <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <Clock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="itinerary-end-time"
                  data-testid="itinerary-end-time"
                  type="time"
                  required
                  disabled={venues.length === 0}
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                  className={`w-full rounded-xl border bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:outline-none transition disabled:opacity-40 disabled:cursor-not-allowed ${
                    formErrors.endTime
                      ? 'border-rose-500 focus:border-rose-500'
                      : 'border-slate-800 focus:border-brand-500'
                  }`}
                />
              </div>
              {formErrors.endTime && <p className="text-xs text-rose-400">{formErrors.endTime}</p>}
            </div>
          </div>

          {/* Split Type & Optional Cost Override */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor="itinerary-split-type"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Budget Split
              </label>
              <select
                id="itinerary-split-type"
                data-testid="itinerary-split-type"
                disabled={venues.length === 0}
                value={splitType}
                onChange={(e) => setSplitType(e.target.value as SplitType)}
                className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3 py-2 text-sm text-white focus:border-brand-500 focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <option value="even">Even Split</option>
                <option value="weighted">Weighted (Headroom)</option>
                <option value="custom">Custom Allocation</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="itinerary-cost-override"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Custom Cost Override
              </label>
              <div className="relative">
                <DollarSign className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="itinerary-cost-override"
                  data-testid="itinerary-cost-override"
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="Optional cost"
                  disabled={venues.length === 0}
                  value={customCostOverride}
                  onChange={(e) => setCustomCostOverride(e.target.value)}
                  className="w-full rounded-xl border border-slate-800 bg-slate-950/80 pl-9 pr-3 py-2 text-sm text-white focus:border-brand-500 focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed"
                />
              </div>
              {formErrors.customCost && <p className="text-xs text-rose-400">{formErrors.customCost}</p>}
            </div>
          </div>

          {/* Notes */}
          <div className="space-y-1.5">
            <label
              htmlFor="itinerary-notes"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Activity Notes
            </label>
            <textarea
              id="itinerary-notes"
              data-testid="itinerary-notes"
              rows={2}
              disabled={venues.length === 0}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g. Booking confirmation, dress code, or transit notes..."
              className="w-full rounded-xl border border-slate-800 bg-slate-950/80 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none disabled:opacity-40 disabled:cursor-not-allowed"
            />
          </div>

          {/* Action Buttons */}
          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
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
              disabled={isSubmitting || isSuccess || venues.length === 0}
              data-testid="itinerary-submit-btn"
              className={`flex items-center justify-center gap-2 rounded-xl px-5 py-2 text-xs font-semibold text-white shadow-lg transition min-h-[40px] ${
                venues.length === 0
                  ? 'bg-slate-800/80 text-slate-500 border border-slate-700/50 cursor-not-allowed shadow-none'
                  : 'bg-brand-600 shadow-brand-600/25 hover:bg-brand-500 focus:outline-none disabled:opacity-50'
              }`}
            >
              {isSuccess ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  <span>Activity Added!</span>
                </>
              ) : isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Pinning Activity...</span>
                </>
              ) : venues.length === 0 ? (
                <span>Catalog Unpopulated — Cannot Schedule</span>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  <span>Pin Activity to Canvas</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
