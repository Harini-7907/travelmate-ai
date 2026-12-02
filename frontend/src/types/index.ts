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
  sequence?: number;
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
  tripId?: string;
  userId: string;
  email?: string;
  displayName: string;
  roomRole: UserRole;
  role?: UserRole;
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

export type InvitationStatus =
  | 'pending'
  | 'accepted'
  | 'declined'
  | 'expired'
  | 'revoked';

export type InvitableRole = 'planner' | 'viewer';

export interface InvitationCreateRequest {
  assignedRole?: InvitableRole;
  inviteeEmail?: string | null;
  expiresInHours?: number;
  expiresAt?: string;
  regenerate?: boolean;
}

export interface InvitationJoinRequest {
  inviteCode: string;
}

export interface InvitationResponse {
  id: string;
  tripId: string;
  code?: string | null;
  assignedRole: UserRole;
  status: InvitationStatus;
  inviteeEmail?: string | null;
  invitedByUserId?: string;
  expiresAt?: string | null;
  createdAt?: string;
}

export interface InvitationListResponse {
  tripId: string;
  activeInviteCode?: string | null;
  invitations: InvitationResponse[];
}

export interface JoinTripResponse {
  tripId: string;
  membership: TripMemberResponse;
  trip: TripResponse;
}

export interface MemberListResponse {
  tripId: string;
  leaderUserId: string;
  participantCount: number;
  maxParticipants: number;
  members: TripMemberResponse[];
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
  amount?: number | string | null,
  currency?: string | null
): FormattedPriceResult {
  const numericAmount =
    typeof amount === 'string' && amount.trim() !== ''
      ? Number(amount)
      : amount;

  if (typeof numericAmount !== 'number' || !Number.isFinite(numericAmount)) {
    return {
      formattedPrice: 'N/A',
      isCurrencyAvailable: isValidIsoCurrencyCode(currency),
      isAmountAvailable: false,
    };
  }

  const normalizedAmount = Object.is(numericAmount, -0) ? 0 : numericAmount;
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

// ============================================================================
// Collaborative Itinerary Board Types (backend/app/schemas/collaboration.py)
// ============================================================================

export type SplitType = 'even' | 'weighted' | 'custom';

export interface VenueOperatingHours {
  open: string;
  close: string;
}

export interface VenueResponse {
  id: string;
  venueId: string;
  destination: string;
  name: string;
  category: string;
  pricePerPerson: number;
  dietaryTags: string[];
  hours: VenueOperatingHours;
  coordinates: Coordinates;
  rating: number;
  description: string;
}

export interface DestinationVenuesResponse {
  destination: string;
  venues: VenueResponse[];
}

export interface ItineraryItemResponse {
  id: string;
  itemId: string;
  tripId: string;
  venueId: string;
  venueName: string;
  venueCategory: string;
  pricePerPerson: number;
  dayIndex: number;
  startTime: string; // "HH:MM"
  endTime: string; // "HH:MM"
  lifecycleStage: LifecycleStage;
  positionVersion: number;
  splitType: SplitType;
  customCostOverride?: number | null;
  pinnedByUserId?: string | null;
  voteClosesAt?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface BoardListResponse {
  tripId: string;
  items: ItineraryItemResponse[];
  total: number;
}

export interface ItineraryItemCreateRequest {
  venueId: string;
  dayIndex: number;
  startTime: string; // "HH:MM"
  endTime: string; // "HH:MM"
  splitType?: SplitType;
  customCostOverride?: number | null;
  notes?: string | null;
  clientRequestId?: string | null;
}

export interface ItineraryItemUpdateRequest {
  expectedVersion: number;
  venueId?: string;
  dayIndex?: number;
  startTime?: string;
  endTime?: string;
  splitType?: SplitType;
  customCostOverride?: number | null;
  overrideLock?: boolean;
  clientRequestId?: string | null;
}

export interface ItineraryItemMoveRequest {
  expectedVersion: number;
  dayIndex: number;
  startTime: string;
  endTime: string;
  overrideLock?: boolean;
  clientRequestId?: string | null;
}

export interface ItineraryItemLockRequest {
  locked: boolean;
  expectedVersion?: number | null;
}

export interface ItineraryConflictDetails {
  itemId?: string;
  expectedVersion?: number;
  currentVersion?: number;
  currentItem?: ItineraryItemResponse;
}

export interface PresenceParticipant {
  userId: string;
  displayName: string;
  roomRole: UserRole;
  isOnline: boolean;
  connectionCount: number;
}

export interface RoomSyncResponse {
  tripId: string;
  board: BoardListResponse | ItineraryItemResponse[];
  recentChat?: ChatMessageResponse[];
  chat?: unknown;
  presence?: {
    tripId: string;
    participantCount: number;
    leaderOnline: boolean;
    activeParticipants: PresenceParticipant[];
  };
  missedEvents?: Array<{ sequence: number; event: string; payload: unknown; timestamp: string }>;
  currentSequence: number;
  syncedAt?: string;
}

// ============================================================================
// Real-time Deterministic Budget Summary & Splits (backend/app/services/budget_service.py)
// ============================================================================

export interface ParticipantBudgetSchema {
  userId: string;
  displayName: string;
  roomRole: UserRole;
  weightShare: number | string;
  allocatedAmount: number | string;
  personalBudgetCeiling: number | string;
  remainingPersonalHeadroom: number | string;
  overBudgetAmount: number | string;
  isPersonalBudgetBreached: boolean;
}

export interface ItemBudgetBreakdownSchema {
  itemId: string;
  venueId: string;
  venueName: string;
  dayIndex: number;
  splitType: SplitType;
  totalItemCost: number | string;
  allocations: Record<string, number | string>;
}

export interface TripBudgetSummaryResponse {
  tripId: string;
  currency: string;
  totalBudget: number | string;
  totalScheduledExpenditure: number | string;
  remainingGroupBudget: number | string;
  groupOverBudgetAmount: number | string;
  isGroupBudgetBreached: boolean;
  allocationMethod: string;
  participantCount: number;
  participants: ParticipantBudgetSchema[];
  itemBreakdowns: ItemBudgetBreakdownSchema[];
}

// ============================================================================
// Proactive Conflict Detection Types (backend/app/ai_engine/conflict_detection/detector.py)
// ============================================================================

export type ConflictType = 'overlap' | 'budgetBreach' | (string & {});

export interface ConflictRecordResponse {
  conflictId: string;
  fingerprint: string;
  conflictType: ConflictType;
  status: 'active' | 'resolved' | (string & {});
  itemIds: string[];
  participantIds: string[];
  dayIndex?: number | null;
  message: string;
  details: Record<string, unknown>;
  detectedAt: string;
  resolvedAt?: string | null;
}

export interface TripConflictsResponse {
  tripId: string;
  activeConflictCount: number;
  resolvedConflictCount: number;
  activeConflicts: ConflictRecordResponse[];
  resolvedConflicts: ConflictRecordResponse[];
  detectionLatencyMs: number;
}

// ============================================================================
// Real-Time Group Chat Types (backend/app/schemas/collaboration.py)
// ============================================================================

export type ChatMessageType = 'chat' | 'ai_answer' | 'system' | 'conflict' | (string & {});

export interface ChatMessageCreateRequest {
  body: string;
  clientMessageId?: string | null;
  reactions?: Record<string, number>;
}

export interface ChatMessageResponse {
  id: string;
  messageId: string;
  tripId: string;
  userId?: string | null;
  senderName: string;
  msgType: ChatMessageType;
  body: string;
  metadata: Record<string, unknown>;
  ts: number;
  tsSeconds: number;
  timestamp: string;
  createdAt: string;
}

export interface ChatHistoryResponse {
  tripId: string;
  messages: ChatMessageResponse[];
  total: number;
  limit: number;
  offset: number;
}

// ============================================================================
// Grounded AI Concierge Q&A Types (backend/app/schemas/concierge.py)
// ============================================================================

export type ConciergeCategory =
  | 'dinner'
  | 'lunch'
  | 'breakfast'
  | 'tour'
  | 'activity'
  | 'lodging'
  | 'transit';

export interface AIConciergeAskRequest {
  question: string;
  anchorItemId?: string | null;
  budgetCeilingOverride?: number | null;
  currency?: string | null;
  radiusKm?: number | null;
  requestedStartTime?: string | null;
  requestedEndTime?: string | null;
  category?: ConciergeCategory | string | null;
  dietaryTags?: string[] | null;
  maxRecommendations?: number;
}

export interface AIConciergeScoreBreakdown {
  proximity: number;
  rating: number;
  budgetHeadroom: number;
  final: number;
  lexicalRelevance: number;
}

export interface AIConciergeRecommendation {
  venueId: string;
  internalVenueId: string;
  venueName: string;
  category: string;
  pricePerPerson: number | string;
  currency: string;
  rating: number;
  dietaryTags: string[];
  openTime?: string | null;
  closeTime?: string | null;
  distanceKm?: number | null;
  scores: AIConciergeScoreBreakdown;
}

export interface AIConciergeSource {
  sourceId: string;
  venueId: string;
  venueName: string;
  destination: string;
  category: string;
  pricePerPerson: number | string;
  currency: string;
  rating: number;
  dietaryTags: string[];
  openTime?: string | null;
  closeTime?: string | null;
}

export interface AIConciergeParsedPreferences {
  explicitFields: string[];
  extractedCategory?: string | null;
  extractedBudgetCeiling?: number | string | null;
  extractedCurrency?: string | null;
  currencyExplicitlySpecified: boolean;
  unsupportedCurrencyDetected?: string | null;
  unsupportedCurrencyAmount?: number | string | null;
  extractedDietaryTags: string[];
  extractedStartTime?: string | null;
  extractedEndTime?: string | null;
  timeOfDayHint?: string | null;
  extractedRadiusKm?: number | null;
  anchorTimeHint?: string | null;
  anchorKeywordHint?: string | null;
  needsClarification: boolean;
  clarificationReason?: string | null;
}

export interface AIConciergeConstraintSummary {
  effectiveBudgetCeiling?: number | string | null;
  currency: string;
  requiredDietaryTags: string[];
  category?: string | null;
  requestedStartTime?: string | null;
  requestedEndTime?: string | null;
  anchorItemId?: string | null;
  anchorTitle?: string | null;
  radiusKm?: number | null;
  proximityApplied: boolean;
  transitBufferMinutes: number;
  transitBufferApplied: boolean;
}

export interface AIConciergeRejectionHighlight {
  venueId: string;
  venueName: string;
  reasonCodes: string[];
  messages: string[];
}

export interface AIConciergeAskResponse {
  answer: string;
  suggestedVenueId?: string | null;
  recommendedVenueIds: string[];
  sourceEvents: string[];
  recommendations: AIConciergeRecommendation[];
  sources: AIConciergeSource[];
  constraintsApplied: AIConciergeConstraintSummary;
  parsedPreferences: AIConciergeParsedPreferences;
  rejectedCount: number;
  rejectionHighlights: AIConciergeRejectionHighlight[];
  needsClarification: boolean;
  clarificationReason?: string | null;
  providerUsed: string;
  fallbackUsed: boolean;
  fallbackReason?: string | null;
  messageId?: string | null;
  generatedAt: string;
  latencyMs: number;
}

export interface AISuggestionWsPayload extends AIConciergeAskResponse {
  askedByUserId?: string;
  askedByDisplayName?: string;
  question?: string;
}


