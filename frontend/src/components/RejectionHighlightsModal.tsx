import React from 'react';
import { AlertCircle, Lock, ShieldAlert, X } from 'lucide-react';
import type { ConstraintReasonCode, RejectionHighlight } from '../types';

export interface RejectionHighlightsModalProps {
  isOpen: boolean;
  onClose: () => void;
  highlights: RejectionHighlight[];
  destination?: string;
}

const REASON_CODE_DESCRIPTIONS: Record<string, { label: string; description: string }> = {
  CATEGORY_MISMATCH: {
    label: 'Category Mismatch',
    description: 'Venue does not match the active category filter.',
  },
  BUDGET_EXCEEDED: {
    label: 'Budget Ceiling Exceeded',
    description: 'Price per person exceeds the binding group or member budget ceiling.',
  },
  BUDGET_CEILING_EXCEEDED: {
    label: 'Budget Ceiling Exceeded',
    description: 'Price per person exceeds the binding group or member budget ceiling.',
  },
  MISSING_VENUE_PRICE: {
    label: 'Missing Price Data',
    description: 'Venue metadata lacks price per person.',
  },
  DIETARY_RESTRICTION_CONFLICT: {
    label: 'Dietary Restriction Conflict',
    description: 'Venue lacks dietary tags required by one or more room participants.',
  },
  DIETARY_CONFLICT: {
    label: 'Dietary Restriction Conflict',
    description: 'Venue lacks dietary tags required by one or more room participants.',
  },
  MISSING_DIETARY_TAGS: {
    label: 'Dietary Restriction Conflict',
    description: 'Venue lacks dietary tags required by one or more room participants.',
  },
  DISTANCE_EXCEEDED: {
    label: 'Outside Proximity Radius',
    description: 'Venue is farther than 2.0 km from the itinerary geographic anchor.',
  },
  OUTSIDE_PROXIMITY_RADIUS: {
    label: 'Outside Proximity Radius',
    description: 'Venue is farther than 2.0 km from the itinerary geographic anchor.',
  },
  MISSING_ANCHOR_COORDINATES: {
    label: 'Missing Anchor Coordinates',
    description: 'Proximity constraint active but anchor coordinates are unavailable.',
  },
  MISSING_VENUE_COORDINATES: {
    label: 'Missing Venue Coordinates',
    description: 'Venue metadata lacks latitude/longitude coordinates.',
  },
  OPERATING_HOURS_MISMATCH: {
    label: 'Outside Operating Hours',
    description: 'Venue is closed during the required itinerary time window.',
  },
  OPERATING_HOURS_CONFLICT: {
    label: 'Outside Operating Hours',
    description: 'Venue is closed during the required itinerary time window.',
  },
  OUTSIDE_OPERATING_HOURS: {
    label: 'Outside Operating Hours',
    description: 'Venue is closed during the required itinerary time window.',
  },
  MISSING_OPERATING_HOURS: {
    label: 'Missing Operating Hours',
    description: 'Venue metadata lacks operating hours.',
  },
  GENERIC_CONSTRAINT_VIOLATION: {
    label: 'Constraint Violation',
    description: 'Venue violates one or more active trip planning constraints.',
  },
};

export const RejectionHighlightsModal: React.FC<RejectionHighlightsModalProps> = ({
  isOpen,
  onClose,
  highlights,
  destination,
}) => {
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="rejection-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl transition max-h-[90vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-amber-400" />
            <h2 id="rejection-modal-title" className="text-lg font-bold text-white">
              Excluded Venues (Hard Constraints)
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white transition"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="my-4 rounded-xl border border-amber-500/20 bg-amber-500/10 p-3 text-xs text-amber-300">
          <div className="flex items-center gap-1.5 font-semibold">
            <Lock className="h-3.5 w-3.5" />
            <span>Authoritative Server-Enforced Invariant</span>
          </div>
          <p className="mt-1 text-[11px] text-amber-200/90 leading-relaxed">
            Per the TravelMate AI specification, hard constraints (budget ceilings, dietary restrictions, operating hours, and 2km proximity) filter candidate venues before scoring. These protections are enforced by the server across all participating room members and cannot be overridden by individual client controls.
          </p>
        </div>

        <div className="flex-1 overflow-y-auto space-y-3 pr-1">
          {highlights.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              <AlertCircle className="mx-auto h-6 w-6 text-slate-500 mb-2" />
              <span>No venues are currently excluded by hard constraints.</span>
            </div>
          ) : (
            highlights.map((rej) => (
              <div
                key={rej.venueId}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-white">{rej.venueName}</h3>
                    <p className="text-[10px] font-mono text-slate-500">ID: {rej.venueId}</p>
                  </div>
                  {destination && (
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                      {destination}
                    </span>
                  )}
                </div>

                <div className="flex flex-col gap-2 pt-1">
                  {rej.reasonCodes.map((code: ConstraintReasonCode, idx: number) => {
                    const desc = REASON_CODE_DESCRIPTIONS[code] || {
                      label: code,
                      description: 'Hard constraint violation.',
                    };
                    return (
                      <div
                        key={`${code}-${idx}`}
                        className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-300 space-y-1"
                        title={desc.description}
                      >
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <code className="rounded bg-slate-900 border border-amber-500/30 px-1.5 py-0.5 text-[10px] font-mono font-bold text-amber-200">
                            {code}
                          </code>
                          <span className="font-semibold text-white text-xs">{desc.label}</span>
                        </div>
                        <p className="text-[11px] text-amber-200/90 leading-relaxed pl-0.5">
                          {desc.description}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="mt-4 pt-3 border-t border-slate-800 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-700 transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
