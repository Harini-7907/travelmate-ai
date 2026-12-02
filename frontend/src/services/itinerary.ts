/**
 * TRAVELMATE AI — Itinerary Domain & Calculation Utilities
 *
 * Encapsulates pure business logic for:
 * - Inclusive calendar day math
 * - Calendar date label projection
 * - Chronological activity sorting with stable tie-breaking
 * - Form input validation
 * - RBAC permission evaluation
 */

import type { ItineraryItemResponse } from '../types';

export interface ItineraryItemValidationInput {
  venueId?: string;
  dayIndex: number;
  totalDays: number;
  startTime: string;
  endTime: string;
  customCostOverride?: string;
}

/**
 * Calculates total calendar days inclusively.
 * Start: 2026-07-01, End: 2026-07-03 -> 3 days.
 * Start: 2026-07-01, End: 2026-07-01 -> 1 day.
 */
export function calculateTripDays(
  startDateStr?: string | null,
  endDateStr?: string | null
): number {
  if (!startDateStr || !endDateStr) return 1;
  const start = new Date(startDateStr);
  const end = new Date(endDateStr);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end < start) {
    return 1;
  }
  const diffMs = end.getTime() - start.getTime();
  const diffDays = Math.round(diffMs / (1000 * 60 * 60 * 24));
  return Math.max(1, diffDays + 1);
}

/**
 * Formats a calendar date for a specific dayIndex (Day 1 = dayIndex 0).
 */
export function formatDayCalendarDate(
  startDateStr?: string | null,
  dayIndex: number = 0
): string {
  if (!startDateStr) return `Day ${dayIndex + 1}`;
  const start = new Date(startDateStr);
  if (Number.isNaN(start.getTime())) return `Day ${dayIndex + 1}`;
  const targetDate = new Date(start);
  targetDate.setDate(targetDate.getDate() + dayIndex);
  return targetDate.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });
}

/**
 * Chronologically sorts itinerary items by startTime ascending,
 * with stable fallback to item ID.
 */
export function sortItineraryItemsChronologically(
  items: ItineraryItemResponse[]
): ItineraryItemResponse[] {
  return [...items].sort((a, b) => {
    const timeCompare = a.startTime.localeCompare(b.startTime);
    if (timeCompare !== 0) return timeCompare;
    return a.id.localeCompare(b.id);
  });
}

/**
 * Validates itinerary item creation and mutation parameters.
 */
export function validateItineraryItemInput(
  input: ItineraryItemValidationInput
): Record<string, string> {
  const errors: Record<string, string> = {};

  if (!input.venueId?.trim()) {
    errors.venue = 'Please select a catalog venue.';
  }

  if (!input.startTime) {
    errors.startTime = 'Start time is required.';
  }
  if (!input.endTime) {
    errors.endTime = 'End time is required.';
  }
  if (input.startTime && input.endTime && input.endTime <= input.startTime) {
    errors.endTime = 'End time must be after start time.';
  }

  if (input.dayIndex < 0 || input.dayIndex >= input.totalDays) {
    errors.dayIndex = `Day index must be between 0 and ${input.totalDays - 1}.`;
  }

  if (input.customCostOverride?.trim()) {
    const parsedCost = parseFloat(input.customCostOverride);
    if (Number.isNaN(parsedCost) || parsedCost < 0) {
      errors.customCost = 'Custom cost must be a non-negative number.';
    }
  }

  return errors;
}

/**
 * Determines War Room itinerary action permissions based on user role and leader status.
 */
export function checkItineraryPermissions(
  role?: string | null,
  isLeader?: boolean
) {
  const normalized = role?.toLowerCase();
  const isViewer = normalized === 'viewer' || !normalized;
  const canAddActivity = !isViewer;
  const canEditItem = !isViewer;
  const canLockItem = isLeader || normalized === 'leader' || normalized === 'admin';
  const canDeleteItem = !isViewer;

  return {
    isViewer,
    canAddActivity,
    canEditItem,
    canLockItem,
    canDeleteItem,
  };
}

export interface CatalogStatusEvaluation {
  status: 'loading' | 'error' | 'empty' | 'ready';
  canSchedule: boolean;
  message: string;
}

/**
 * Evaluates destination venue catalog state and produces descriptive guidance.
 */
export function evaluateCatalogStatus(params: {
  isLoading: boolean;
  error?: string | null;
  venueCount: number;
  destination: string;
}): CatalogStatusEvaluation {
  if (params.isLoading) {
    return {
      status: 'loading',
      canSchedule: false,
      message: `Querying destination catalog for ${params.destination}...`,
    };
  }
  if (params.error) {
    return {
      status: 'error',
      canSchedule: false,
      message: params.error,
    };
  }
  if (params.venueCount <= 0) {
    return {
      status: 'empty',
      canSchedule: false,
      message: `There are currently no verified venues or points of interest registered for ${params.destination} in the platform database. Administrator action required via /api/v1/admin/destinations/upload or /seed.`,
    };
  }
  return {
    status: 'ready',
    canSchedule: true,
    message: `${params.venueCount} verified venues available.`,
  };
}

/**
 * Guard indicating whether activity scheduling is blocked due to unpopulated venue catalog.
 */
export function isSchedulingBlocked(venueCount: number): boolean {
  return venueCount <= 0;
}

