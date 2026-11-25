/**
 * TRAVELMATE AI — Strict TypeScript Data Contracts
 * Matched 1:1 to backend FastAPI Pydantic schemas across Milestones 6.1–6.4.
 */

// ============================================================================
// Authentication & RBAC Types (backend/app/schemas/auth.py)
// ============================================================================

export type UserRole = 'viewer' | 'planner' | 'leader' | 'admin';

export type LifecycleStage = 'drafting' | 'voting' | 'locked';

export type TripStatus = 'drafting' | 'voting' | 'locked' | 'finalized' | 'archived';

export type DietaryTag =
  | 'vegetarian'
  | 'vegan'
  | 'halal'
  | 'gluten-free'
  | 'kosher'
  | 'nut-free'
  | 'dairy-free';

export const ALLOWED_DIETARY_TAGS: readonly DietaryTag[] = [
  'vegetarian',
  'vegan',
  'halal',
  'gluten-free',
  'kosher',
  'nut-free',
  'dairy-free',
] as const;

/**
 * Public user representation (matching backend UserResponse).
 */
export interface UserResponse {
  id: string;
  email: string;
  displayName: string;
  role: UserRole;
  budgetCeiling: number;
  dietaryTags: string[];
  isActive: boolean;
  createdAt: string;
}

/**
 * Alias for UserResponse for backward compatibility across the frontend.
 */
export type UserProfile = UserResponse;

/**
 * JWT token response (POST /api/v1/auth/register, POST /api/v1/auth/login, POST /api/v1/auth/refresh).
 */
export interface AuthTokenResponse {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
  expiresIn: number;
  user: UserResponse;
}

/**
 * Credentials payload for user login (POST /api/v1/auth/login).
 */
export interface LoginRequest {
  email: string;
  password: string;
}

/**
 * Payload for public registration (POST /api/v1/auth/register).
 * NOTE: Privileged roles ('admin', 'leader') cannot be self-assigned.
 * The schema strictly omits the 'role' field so clients cannot supply it.
 */
export interface RegisterRequest {
  email: string;
  password: string;
  displayName: string;
  budgetCeiling?: number;
  dietaryTags?: string[];
}

/**
 * Request payload for refreshing an access token (POST /api/v1/auth/refresh).
 */
export interface TokenRefreshRequest {
  refreshToken: string;
}

/**
 * Response detailing active RBAC role and server-enforced permission matrix.
 */
export interface RolePermissionsResponse {
  userId: string;
  email: string;
  role: UserRole;
  permissions: Record<string, boolean>;
}

// ============================================================================
// Standard Error Handling Types (backend/app/core/exceptions.py)
// ============================================================================

export interface ApiErrorDetail {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
  [key: string]: unknown;
}

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown> | ApiErrorDetail[] | unknown;
  path?: string;
  timestamp?: string;
}

export interface ApiErrorEnvelope {
  error: ApiError;
}

// ============================================================================
// System Health & WebSocket Types
// ============================================================================

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  components: Record<string, string>;
  timestamp: string;
}

export interface WebSocketEnvelope<TPayload = Record<string, unknown>> {
  event: string;
  tripId: string;
  payload: TPayload;
  ts: number;
}

export interface WsTicketResponse {
  ticket: string;
  tripId: string;
  expiresIn: number;
  wsUrl: string;
}

// ============================================================================
// Trip & Room Types (backend/app/schemas/trip.py)
// ============================================================================

export interface TripResponse {
  id: string;
  tripId: string;
  name: string;
  destination: string;
  startDate: string;
  endDate: string;
  totalBudget: number;
  maxParticipants: number;
  participantCount: number;
  inviteCode?: string | null;
  status: TripStatus;
  isLocked: boolean;
  leaderUserId: string;
  myRoomRole?: UserRole | null;
  finalizedAt?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface TripListResponse {
  trips: TripResponse[];
  total: number;
}

export interface TripMemberResponse {
  userId: string;
  displayName: string;
  role: UserRole;
  personalBudgetCeiling?: number | null;
  weightShare: number;
  isMuted: boolean;
  isLeader: boolean;
  joinedAt: string;
}

export interface TripCreateRequest {
  name?: string;
  destination: string;
  startDate: string;
  endDate: string;
  totalBudget: number;
  maxParticipants?: number;
}

export interface InvitationResponse {
  id: string;
  tripId: string;
  code?: string | null;
  assignedRole: UserRole;
  status: string;
}

// ============================================================================
// Dashboard & User Preference Types (backend/app/schemas/dashboard.py)
// ============================================================================

export interface CategoryAffinity {
  category: string;
  positiveCount: number;
  negativeCount: number;
  netScore: number;
}

export interface TravelPreferenceProfile {
  userId: string;
  displayName: string;
  email: string;
  role: string;
  budgetCeiling: number;
  currency: string;
  dietaryTags: string[];
  favoredCategories: string[];
  dislikedCategories: string[];
  categoryAffinities: CategoryAffinity[];
  totalInteractions: number;
  positiveInteractions: number;
  negativeInteractions: number;
}

export interface DashboardTrip {
  tripId: string;
  name: string;
  destination: string;
  startDate?: string | null;
  endDate?: string | null;
  status: string;
  myRoomRole: string;
  isLeader: boolean;
  participantCount: number;
  totalBudget: number;
  currency: string;
  canRejoin: boolean;
  rejoinWsUrl?: string | null;
  inviteCode?: string | null;
  createdAt: string;
}

export interface DashboardSummary {
  totalTrips: number;
  activeTripCount: number;
  pastTripCount: number;
  finalizedTripCount: number;
}

export interface UserDashboardResponse {
  user: TravelPreferenceProfile;
  activeTrips: DashboardTrip[];
  pastTrips: DashboardTrip[];
  finalizedTrips: DashboardTrip[];
  quickRejoinTrips: DashboardTrip[];
  summary: DashboardSummary;
}

export interface InteractionCreateRequest {
  venueId?: string;
  destination?: string;
  category?: string;
  liked: boolean;
  tripId?: string;
  coTraveledWith?: string[];
  userId?: string;
}

export interface InteractionResponse {
  id: string;
  userId: string;
  tripId?: string | null;
  venueId?: string | null;
  destination: string;
  category: string;
  liked: boolean;
  coTraveledWith: string[];
  createdAt: string;
}

export type VenueAffinity = 'liked' | 'disliked' | null;

// ============================================================================
// Recommendation Rail Types (backend/app/schemas/recommendation.py)
// ============================================================================

export type KnownConstraintReasonCode =
  | 'CATEGORY_MISMATCH'
  | 'BUDGET_EXCEEDED'
  | 'BUDGET_CEILING_EXCEEDED'
  | 'MISSING_VENUE_PRICE'
  | 'DIETARY_RESTRICTION_CONFLICT'
  | 'DIETARY_CONFLICT'
  | 'MISSING_DIETARY_TAGS'
  | 'DISTANCE_EXCEEDED'
  | 'OUTSIDE_PROXIMITY_RADIUS'
  | 'MISSING_ANCHOR_COORDINATES'
  | 'MISSING_VENUE_COORDINATES'
  | 'OPERATING_HOURS_MISMATCH'
  | 'OPERATING_HOURS_CONFLICT'
  | 'OUTSIDE_OPERATING_HOURS'
  | 'MISSING_OPERATING_HOURS'
  | 'GENERIC_CONSTRAINT_VIOLATION';

export type ConstraintReasonCode =
  KnownConstraintReasonCode | (string & {});

/**
 * Validates that a string is a supported ISO 4217 3-letter currency code recognized by Intl.NumberFormat.
 */
export function isValidIsoCurrencyCode(currency?: string | null): boolean {
  if (!currency || typeof currency !== 'string') return false;
  const upper = currency.trim().toUpperCase();
  if (!/^[A-Z]{3}$/.test(upper)) return false;

  try {
    const intlAny = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
    if (typeof intlAny.supportedValuesOf === 'function') {
      return intlAny.supportedValuesOf('currency').includes(upper);
    }
    new Intl.NumberFormat(undefined, { style: 'currency', currency: upper });
    return true;
  } catch {
    return false;
  }
}

export interface FormattedPriceResult {
  formattedPrice: string;
  isCurrencyAvailable: boolean;
  isAmountAvailable: boolean;
}

/**
 * Formats a price per person using Intl.NumberFormat with the supplied currency.
 * If currency is missing or invalid, displays the numeric amount without a currency symbol
 * and sets isCurrencyAvailable to false so the UI can indicate unavailable currency.
 * Returns null if price is null, undefined, NaN, or non-finite.
 */
export function formatPricePerPerson(
  price?: number | null,
  currency?: string | null
): FormattedPriceResult | null {
  if (typeof price !== 'number' || !Number.isFinite(price)) return null;

  const normalizedPrice = Object.is(price, -0) ? 0 : price;

  if (isValidIsoCurrencyCode(currency)) {
    const validCurrency = (currency as string).trim().toUpperCase();
    try {
      const formatted = new Intl.NumberFormat(undefined, {
        style: 'currency',
        currency: validCurrency,
      }).format(normalizedPrice);
      return {
        formattedPrice: formatted,
        isCurrencyAvailable: true,
        isAmountAvailable: true,
      };
    } catch {
      // Fall through to unavailable indicator
    }
  }

  return {
    formattedPrice: normalizedPrice.toFixed(2),
    isCurrencyAvailable: false,
    isAmountAvailable: true,
  };
}

/**
 * Formats a monetary amount using the supplied trip currency.
 * Validates ISO 4217 code, never assumes EUR, and flags unavailable currency.
 * Preserves genuine numeric zero as '0.00' (or formatted with currency).
 * For undefined, null, NaN, or non-finite amounts, returns formattedPrice 'N/A'
 * and isAmountAvailable false, clearly representing missing financial information.
 */
export function formatCurrencyAmount(
  amount?: number | null,
  currency?: string | null
): FormattedPriceResult {
  if (typeof amount !== 'number' || !Number.isFinite(amount)) {
    return {
      formattedPrice: 'N/A',
      isCurrencyAvailable: isValidIsoCurrencyCode(currency),
      isAmountAvailable: false,
    };
  }

  const normalizedAmount = Object.is(amount, -0) ? 0 : amount;
  const result = formatPricePerPerson(normalizedAmount, currency);
  return result ?? {
    formattedPrice: normalizedAmount.toFixed(2),
    isCurrencyAvailable: false,
    isAmountAvailable: true,
  };
}

export interface RejectionReasonDetail {
  code: ConstraintReasonCode;
  constraint: string;
  message: string;
  actual?: unknown;
  required?: unknown;
}

export interface RecommendationQueryOptions {
  limit?: number;
  category?: string;
  alpha?: number;
}

export interface Coordinates {
  lat: number;
  lng: number;
}

export interface OperatingHours {
  open: string;
  close: string;
}

export interface RecommendationItem {
  venueId: string;
  name: string;
  category: string;
  pricePerPerson: number;
  rating: number;
  dietaryTags: string[];
  contentScore: number;
  collaborativeScore: number;
  hybridScore: number;
  recommendationReason: string;
  hours?: OperatingHours | null;
  coordinates?: Coordinates | null;
}

export interface RejectionHighlight {
  venueId: string;
  venueName: string;
  reasonCodes: ConstraintReasonCode[];
}

export interface RecommendationRailResponse {
  tripId: string;
  destination: string;
  totalEligibleCount: number;
  rejectedCount: number;
  alpha: number;
  userHasInteractions: boolean;
  items: RecommendationItem[];
  recommendations: RecommendationItem[];
  rejectionHighlights: RejectionHighlight[];
}

// ============================================================================
// Trip Analytics & Decimal Reconciliation Types (backend/app/schemas/analytics.py)
// ============================================================================

export interface SessionMetrics {
  planningStartedAt: string;
  finalizedAt?: string | null;
  planningDurationSeconds: number;
  planningDurationFormatted: string;
  isSessionActive: boolean;
  historicalPeakConcurrentPlanners: number;
  concurrencyEstimateMethod: string;
  liveActivePlanners: number;
  totalParticipants: number;
  totalItineraryItems: number;
  totalChatMessages: number;
}

export interface AIConciergeUsageMetrics {
  totalUserQuestions: number;
  uniqueQuestionAskers: number;
  avgResponseLatencyMs: number;
  deduplicationMethod: string;
  categoriesQueried: Record<string, number>;
}

export interface ConflictTypeCounts {
  flagged: number;
  resolved: number;
  active: number;
}

export interface ConflictAnalytics {
  totalConflictsFlagged: number;
  totalConflictsResolved: number;
  activeConflictsCount: number;
  unknownLifecycleCount: number;
  lifecycleCompleteness: string;
  resolutionRatePct: number;
  avgResolutionTimeSeconds?: number | null;
  byType: Record<string, ConflictTypeCounts>;
}

export interface ParticipantBudgetBreakdown {
  userId: string;
  displayName: string;
  roomRole: UserRole;
  weightShare: number;
  allocatedAmount: number;
  personalBudgetCeiling: number;
  remainingPersonalHeadroom: number;
  overBudgetAmount: number;
  isPersonalBudgetBreached: boolean;
}

export interface BudgetAccounting {
  totalTripBudget: number;
  plannedExpenditure: number;
  recordedExpenditure: number;
  allocatedExpenditure: number;
  plannedVsRecordedVariance: number;
  remainingGroupBudget: number;
  groupOverBudgetAmount: number;
  isGroupBudgetBreached: boolean;
  allocationMethod: string;
  participantCount: number;
  participants: ParticipantBudgetBreakdown[];
}

export type KnownReconciliationStatus =
  | 'RECONCILED'
  | 'VARIANCE_DETECTED'
  | 'INCOMPLETE_RECORDS';

export type ReconciliationStatus = KnownReconciliationStatus | (string & {});

export interface LedgerAuditReceipt {
  recordedExpenditure: number;
  allocatedExpenditure: number;
  participantAllocationsTotal: number;
  recordedAllocatedVariance: number;
  allocatedParticipantVariance: number;
  isReconciled: boolean;
  reconciliationAccuracyPct: number;
  reconciliationStatus: ReconciliationStatus;
  unrecordedItemIds: string[];
  unpricedItemIds: string[];
  unallocatedRecordIds: string[];
  inconsistentRecordIds: string[];
  orphanedSplitIds: string[];
  auditTimestamp: string;
}

export interface TripAnalyticsResponse {
  tripId: string;
  tripName: string;
  destination: string;
  status: string;
  isLocked: boolean;
  currency: string;
  sessionMetrics: SessionMetrics;
  aiUsage: AIConciergeUsageMetrics;
  conflictMetrics: ConflictAnalytics;
  budgetAccounting: BudgetAccounting;
  ledgerAudit: LedgerAuditReceipt;
}
