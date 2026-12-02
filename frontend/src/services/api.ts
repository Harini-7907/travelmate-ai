/**
 * TRAVELMATE AI — Centralized API Client
 *
 * Architecture & Security Model:
 * - Session Persistence: Tokens and user metadata are persisted in sessionStorage
 *   (keys: 'tm_access_token', 'tm_refresh_token', 'tm_user').
 * - Tab-Scoped Isolation: sessionStorage isolates session state to the current browser tab
 *   and clears automatically on tab close.
 * - XSS Limitation & Mitigation: Like all client-accessible storage, sessionStorage can be
 *   inspected by JavaScript running in the same origin if an XSS vulnerability exists.
 *   This risk is mitigated through:
 *   1. 60-minute access token lifespan.
 *   2. Refresh token rotation on every /api/v1/auth/refresh exchange.
 *   3. Authoritative backend RBAC enforcement on every request.
 *   4. Transmission of credentials solely over HTTPS/TLS without client-side hashing,
 *      preserving authoritative PBKDF2-HMAC-SHA256 hashing on the server.
 * - Safe 401 Refresh Queue: In-flight requests encountering a 401 wait on a single shared
 *   refresh call, preventing thundering herds and infinite refresh loops.
 */

import type {
  AIConciergeAskRequest,
  AIConciergeAskResponse,
  ApiErrorDetail,
  ApiErrorEnvelope,
  AuthTokenResponse,
  BoardListResponse,
  ChatHistoryResponse,
  ChatMessageCreateRequest,
  ChatMessageResponse,
  DestinationVenuesResponse,
  HealthResponse,
  InteractionCreateRequest,
  InteractionResponse,
  InvitationCreateRequest,
  InvitationJoinRequest,
  InvitationListResponse,
  InvitationResponse,
  ItineraryItemCreateRequest,
  ItineraryItemLockRequest,
  ItineraryItemMoveRequest,
  ItineraryItemResponse,
  ItineraryItemUpdateRequest,
  JoinTripResponse,
  LoginRequest,
  MemberListResponse,
  RecommendationQueryOptions,
  RecommendationRailResponse,
  RegisterRequest,
  RoomSyncResponse,
  TokenRefreshRequest,
  TripAnalyticsResponse,
  TripBudgetSummaryResponse,
  TripConflictsResponse,
  TripCreateRequest,
  TripResponse,
  UserDashboardResponse,
  UserResponse,
  WsTicketResponse,
} from '../types';

export const SESSION_ACCESS_TOKEN_KEY = 'tm_access_token';
export const SESSION_REFRESH_TOKEN_KEY = 'tm_refresh_token';
export const SESSION_USER_KEY = 'tm_user';

const API_BASE_URL = (typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_BASE_URL) || '/api/v1';

export interface RequestOptions extends RequestInit {
  _retry?: boolean;
  skipAuth?: boolean;
}

/**
 * Normalized API Client Error with structured backend error codes and details.
 */
export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly details?: unknown;
  public readonly path?: string;
  public readonly timestamp?: string;

  constructor(
    message: string,
    status: number,
    code: string = 'API_ERROR',
    details?: unknown,
    path?: string,
    timestamp?: string
  ) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.path = path;
    this.timestamp = timestamp;
  }
}

interface QueuedSubscriber {
  resolve: (token: string) => void;
  reject: (error: Error) => void;
}

class ApiClient {
  private accessToken: string | null = null;
  private refreshTokenValue: string | null = null;
  private isRefreshing: boolean = false;
  private refreshSubscribers: QueuedSubscriber[] = [];
  private onAuthErrorCallback: (() => void) | null = null;

  constructor() {
    this.hydrateFromStorage();
  }

  /**
   * Hydrates tokens and user profile from tab sessionStorage.
   */
  public hydrateFromStorage(): void {
    if (typeof window === 'undefined' || !window.sessionStorage) {
      return;
    }
    try {
      this.accessToken = window.sessionStorage.getItem(SESSION_ACCESS_TOKEN_KEY);
      this.refreshTokenValue = window.sessionStorage.getItem(SESSION_REFRESH_TOKEN_KEY);
    } catch {
      // Ignore storage access restrictions (e.g. private mode or sandboxed iframes)
    }
  }

  /**
   * Set callback invoked when authentication is irrecoverably revoked (e.g. refresh failure).
   */
  public setOnAuthError(cb: (() => void) | null): void {
    this.onAuthErrorCallback = cb;
  }

  public getAccessToken(): string | null {
    return this.accessToken;
  }

  public getRefreshToken(): string | null {
    return this.refreshTokenValue;
  }

  public getStoredUser(): UserResponse | null {
    if (typeof window === 'undefined' || !window.sessionStorage) {
      return null;
    }
    try {
      const raw = window.sessionStorage.getItem(SESSION_USER_KEY);
      if (!raw) return null;
      return JSON.parse(raw) as UserResponse;
    } catch {
      return null;
    }
  }

  /**
   * Commits authenticated session tokens and profile to memory and sessionStorage.
   */
  public setSession(accessToken: string, refreshToken: string, user?: UserResponse): void {
    this.accessToken = accessToken;
    this.refreshTokenValue = refreshToken;

    if (typeof window !== 'undefined' && window.sessionStorage) {
      try {
        window.sessionStorage.setItem(SESSION_ACCESS_TOKEN_KEY, accessToken);
        window.sessionStorage.setItem(SESSION_REFRESH_TOKEN_KEY, refreshToken);
        if (user) {
          window.sessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(user));
        }
      } catch {
        // Storage unavailable or full
      }
    }
  }

  /**
   * Clears session tokens from memory and sessionStorage.
   */
  public clearSession(): void {
    this.accessToken = null;
    this.refreshTokenValue = null;

    if (typeof window !== 'undefined' && window.sessionStorage) {
      try {
        window.sessionStorage.removeItem(SESSION_ACCESS_TOKEN_KEY);
        window.sessionStorage.removeItem(SESSION_REFRESH_TOKEN_KEY);
        window.sessionStorage.removeItem(SESSION_USER_KEY);
      } catch {
        // Ignore storage access errors
      }
    }
  }

  /**
   * Legacy compatibility method for setting just the access token.
   */
  public setAccessToken(token: string | null): void {
    this.accessToken = token;
    if (typeof window !== 'undefined' && window.sessionStorage) {
      if (token) {
        window.sessionStorage.setItem(SESSION_ACCESS_TOKEN_KEY, token);
      } else {
        window.sessionStorage.removeItem(SESSION_ACCESS_TOKEN_KEY);
      }
    }
  }

  /**
   * Resolves all enqueued requests waiting for a new access token.
   */
  private processQueue(error: Error | null, token: string | null = null): void {
    this.refreshSubscribers.forEach((subscriber) => {
      if (error) {
        subscriber.reject(error);
      } else if (token) {
        subscriber.resolve(token);
      }
    });
    this.refreshSubscribers = [];
  }

  /**
   * Executes an HTTP request with automatic JWT authorization, 401 interception,
   * safe queueing, refresh token rotation, and error normalization.
   */
  public async request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
    const isAuthEndpoint =
      endpoint.startsWith('/auth/login') ||
      endpoint.startsWith('/auth/register') ||
      endpoint.startsWith('/auth/refresh');

    const headers = new Headers(options.headers);
    if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json');
    }

    // Attach Bearer token if not explicitly skipped and available
    if (!options.skipAuth && this.accessToken) {
      headers.set('Authorization', `Bearer ${this.accessToken}`);
    }

    const url = `${API_BASE_URL}${endpoint}`;
    let response: Response;

    try {
      response = await fetch(url, {
        ...options,
        headers,
      });
    } catch (networkError) {
      throw new ApiClientError(
        networkError instanceof Error ? networkError.message : 'Network request failed',
        0,
        'NETWORK_ERROR'
      );
    }

    // Intercept 401 Unauthorized for token refresh (excluding auth endpoints or already-retried calls)
    if (response.status === 401 && !options._retry && !isAuthEndpoint) {
      return this.handleUnauthorizedRetry<T>(endpoint, options);
    }

    // Handle non-OK response codes
    if (!response.ok) {
      const errorData = await this.parseErrorResponse(response);
      throw errorData;
    }

    // Handle 204 No Content
    if (response.status === 204) {
      return {} as T;
    }

    return (await response.json()) as T;
  }

  /**
   * Manages 401 retry queue and executes token refresh with rotation.
   */
  private async handleUnauthorizedRetry<T>(
    endpoint: string,
    options: RequestOptions
  ): Promise<T> {
    // If a refresh is already in flight, queue this request until refresh completes
    if (this.isRefreshing) {
      return new Promise<T>((resolve, reject) => {
        this.refreshSubscribers.push({
          resolve: (newToken: string) => {
            const retryHeaders = new Headers(options.headers);
            retryHeaders.set('Authorization', `Bearer ${newToken}`);
            this.request<T>(endpoint, {
              ...options,
              headers: retryHeaders,
              _retry: true,
            })
              .then(resolve)
              .catch(reject);
          },
          reject,
        });
      });
    }

    // If no refresh token is stored, session cannot be refreshed
    const currentRefreshToken = this.refreshTokenValue;
    if (!currentRefreshToken) {
      this.clearSession();
      this.onAuthErrorCallback?.();
      throw new ApiClientError(
        'Session expired. Please sign in again.',
        401,
        'AUTHENTICATION_EXPIRED'
      );
    }

    this.isRefreshing = true;

    try {
      const refreshPayload: TokenRefreshRequest = {
        refreshToken: currentRefreshToken,
      };

      // Direct fetch to /auth/refresh without going through this.request to prevent recursion
      const refreshResponse = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(refreshPayload),
      });

      if (!refreshResponse.ok) {
        const errJson = await refreshResponse.json().catch(() => ({}));
        const errCode = (errJson as ApiErrorEnvelope)?.error?.code || 'REFRESH_FAILED';
        const errMsg =
          (errJson as ApiErrorEnvelope)?.error?.message ||
          'Session refresh failed. Please log in again.';
        throw new ApiClientError(errMsg, refreshResponse.status, errCode);
      }

      const tokenData = (await refreshResponse.json()) as AuthTokenResponse;

      // Rotate tokens in memory and sessionStorage
      this.setSession(tokenData.accessToken, tokenData.refreshToken, tokenData.user);

      // Notify queued requests with new access token
      this.processQueue(null, tokenData.accessToken);

      // Retry original request with newly rotated token
      const retryHeaders = new Headers(options.headers);
      retryHeaders.set('Authorization', `Bearer ${tokenData.accessToken}`);

      return await this.request<T>(endpoint, {
        ...options,
        headers: retryHeaders,
        _retry: true,
      });
    } catch (refreshErr) {
      const normalizedError =
        refreshErr instanceof Error
          ? refreshErr
          : new Error('Token refresh failed');

      this.processQueue(normalizedError, null);
      this.clearSession();
      this.onAuthErrorCallback?.();
      throw normalizedError;
    } finally {
      this.isRefreshing = false;
    }
  }

  /**
   * Normalizes backend error responses into ApiClientError.
   */
  private async parseErrorResponse(response: Response): Promise<ApiClientError> {
    let rawBody: unknown;
    try {
      rawBody = await response.json();
    } catch {
      rawBody = null;
    }

    const envelope = rawBody as ApiErrorEnvelope | null;
    if (envelope?.error) {
      const { code, message, details, path, timestamp } = envelope.error;

      // Extract validation messages if details contains validation error array
      let formattedMessage = message;
      if (Array.isArray(details) && details.length > 0) {
        const validationItems = details as ApiErrorDetail[];
        const hints = validationItems
          .map((item) => {
            const loc = Array.isArray(item.loc) ? item.loc.join('.') : '';
            return loc ? `${loc}: ${item.msg}` : item.msg;
          })
          .filter(Boolean);
        if (hints.length > 0) {
          formattedMessage = `${message} (${hints.join('; ')})`;
        }
      }

      return new ApiClientError(
        formattedMessage,
        response.status,
        code || `HTTP_${response.status}`,
        details,
        path,
        timestamp
      );
    }

    return new ApiClientError(
      `HTTP Error ${response.status}: ${response.statusText}`,
      response.status,
      `HTTP_${response.status}`
    );
  }

  // ============================================================================
  // Strongly Typed API Endpoint Wrappers
  // ============================================================================

  /**
   * Authenticate user credentials and store session tokens.
   */
  public async login(credentials: LoginRequest): Promise<AuthTokenResponse> {
    const data = await this.request<AuthTokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
      skipAuth: true,
    });
    this.setSession(data.accessToken, data.refreshToken, data.user);
    return data;
  }

  /**
   * Register a new user with standard planner role.
   * NOTE: The RegisterRequest schema does not contain or permit a role field.
   */
  public async register(payload: RegisterRequest): Promise<AuthTokenResponse> {
    const data = await this.request<AuthTokenResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuth: true,
    });
    this.setSession(data.accessToken, data.refreshToken, data.user);
    return data;
  }

  /**
   * Refresh the access and refresh token pair explicitly.
   */
  public async refresh(refreshToken: string): Promise<AuthTokenResponse> {
    const data = await this.request<AuthTokenResponse>('/auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ refreshToken } as TokenRefreshRequest),
      skipAuth: true,
    });
    this.setSession(data.accessToken, data.refreshToken, data.user);
    return data;
  }

  /**
   * Retrieve current authenticated user profile.
   */
  public async getMe(): Promise<UserResponse> {
    return this.request<UserResponse>('/auth/me');
  }

  /**
   * Retrieve personal trip dashboard with travel preferences and categorized trips.
   */
  public async getDashboard(): Promise<UserDashboardResponse> {
    return this.request<UserDashboardResponse>('/users/me/dashboard');
  }

  /**
   * Create a new Trip Room.
   * Creator automatically becomes Trip Leader.
   * POST /api/v1/trips
   */
  public async createTrip(payload: TripCreateRequest): Promise<TripResponse> {
    return this.request<TripResponse>('/trips', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  /**
   * Request a short-lived single-use WebSocket authentication ticket for a Trip Room.
   */
  public async getWsTicket(tripId: string): Promise<WsTicketResponse> {
    return this.request<WsTicketResponse>(`/trips/${tripId}/ws-ticket`, {
      method: 'POST',
    });
  }

  /**
   * Retrieve personalized hybrid recommendations for a trip room.
   * Enforces backend hard constraints (budget, dietary, hours, proximity).
   */
  public async getRecommendations(
    tripId: string,
    options?: RecommendationQueryOptions
  ): Promise<RecommendationRailResponse> {
    const params = new URLSearchParams();
    params.set('tripId', tripId);
    if (options?.limit !== undefined) {
      params.set('limit', String(options.limit));
    }
    if (options?.category !== undefined && options.category.trim() !== '') {
      params.set('category', options.category.trim());
    }
    if (options?.alpha !== undefined) {
      params.set('alpha', String(options.alpha));
    }
    return this.request<RecommendationRailResponse>(`/recommendations?${params.toString()}`);
  }

  /**
   * Log user-venue affinity interaction (like/dislike) with anti-spoofing.
   * NOTE: Does not pass userId; backend authoritatively binds authenticated JWT user.
   */
  public async recordInteraction(payload: InteractionCreateRequest): Promise<InteractionResponse> {
    // Strip client-side userId if accidentally passed to guarantee anti-spoofing compliance
    const { userId: _, ...safePayload } = payload;
    return this.request<InteractionResponse>('/interactions', {
      method: 'POST',
      body: JSON.stringify(safePayload),
    });
  }

  /**
   * Retrieve authoritative planning session analytics, AI concierge performance,
   * conflict detection metrics, budget accounting, and verifiable 100% Decimal reconciliation audit.
   * Safely URL-encodes trip ID to prevent injection.
   * GET /api/v1/trips/{tripId}/analytics
   */
  public async getTripAnalytics(tripId: string): Promise<TripAnalyticsResponse> {
    return this.request<TripAnalyticsResponse>(`/trips/${encodeURIComponent(tripId)}/analytics`);
  }

  /**
   * Check system health and service status.
   */
  public async getHealth(): Promise<HealthResponse> {
    return this.request<HealthResponse>('/health', { skipAuth: true });
  }

  // ==========================================================================
  // Collaborative Day-by-Day Itinerary Board Operations
  // ==========================================================================

  /**
   * Retrieve details for a specific Trip Room (dates, leader, role, destination).
   * GET /api/v1/trips/{tripId}
   */
  public async getTrip(tripId: string): Promise<TripResponse> {
    return this.request<TripResponse>(`/trips/${encodeURIComponent(tripId)}`);
  }

  /**
   * List all itinerary items on a Trip Room's collaborative board.
   * GET /api/v1/trips/{tripId}/items
   */
  public async getBoardItems(tripId: string): Promise<BoardListResponse> {
    return this.request<BoardListResponse>(`/trips/${encodeURIComponent(tripId)}/items`);
  }

  /**
   * Add a new itinerary item pinned to a dayIndex and catalog venue.
   * POST /api/v1/trips/{tripId}/items
   */
  public async createBoardItem(
    tripId: string,
    payload: ItineraryItemCreateRequest
  ): Promise<ItineraryItemResponse> {
    return this.request<ItineraryItemResponse>(`/trips/${encodeURIComponent(tripId)}/items`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  /**
   * Edit an existing itinerary item with optimistic concurrency (expectedVersion).
   * PATCH /api/v1/trips/{tripId}/items/{itemId}
   */
  public async updateBoardItem(
    tripId: string,
    itemId: string,
    payload: ItineraryItemUpdateRequest
  ): Promise<ItineraryItemResponse> {
    return this.request<ItineraryItemResponse>(
      `/trips/${encodeURIComponent(tripId)}/items/${encodeURIComponent(itemId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Move an itinerary item to a new day or time slot with optimistic concurrency.
   * PATCH /api/v1/trips/{tripId}/items/{itemId}/move
   */
  public async moveBoardItem(
    tripId: string,
    itemId: string,
    payload: ItineraryItemMoveRequest
  ): Promise<ItineraryItemResponse> {
    return this.request<ItineraryItemResponse>(
      `/trips/${encodeURIComponent(tripId)}/items/${encodeURIComponent(itemId)}/move`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Delete an itinerary item from the collaborative board.
   * DELETE /api/v1/trips/{tripId}/items/{itemId}?overrideLock={overrideLock}
   */
  public async deleteBoardItem(
    tripId: string,
    itemId: string,
    overrideLock: boolean = false
  ): Promise<{ status: string; itemId: string; tripId?: string }> {
    const query = overrideLock ? '?overrideLock=true' : '';
    return this.request<{ status: string; itemId: string; tripId?: string }>(
      `/trips/${encodeURIComponent(tripId)}/items/${encodeURIComponent(itemId)}${query}`,
      {
        method: 'DELETE',
      }
    );
  }

  /**
   * Lock or unlock an itinerary item (Trip Leader or Admin only).
   * POST /api/v1/trips/{tripId}/items/{itemId}/lock
   */
  public async lockBoardItem(
    tripId: string,
    itemId: string,
    payload: ItineraryItemLockRequest
  ): Promise<ItineraryItemResponse> {
    return this.request<ItineraryItemResponse>(
      `/trips/${encodeURIComponent(tripId)}/items/${encodeURIComponent(itemId)}/lock`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * List catalog venues for a destination to populate activity options.
   * GET /api/v1/destinations/{destination}/venues
   */
  public async getDestinationVenues(
    destination: string,
    near?: string,
    radiusKm?: number
  ): Promise<DestinationVenuesResponse> {
    const params = new URLSearchParams();
    if (near) params.set('near', near);
    if (radiusKm !== undefined) params.set('radiusKm', String(radiusKm));
    const queryStr = params.toString() ? `?${params.toString()}` : '';
    return this.request<DestinationVenuesResponse>(
      `/destinations/${encodeURIComponent(destination)}/venues${queryStr}`
    );
  }

  /**
   * Synchronize room state, board items, and missed events upon reconnection.
   * GET /api/v1/trips/{tripId}/sync
   */
  public async getTripSync(
    tripId: string,
    lastSequence?: number
  ): Promise<RoomSyncResponse> {
    const queryStr = lastSequence !== undefined ? `?lastSequence=${lastSequence}` : '';
    return this.request<RoomSyncResponse>(
      `/trips/${encodeURIComponent(tripId)}/sync${queryStr}`
    );
  }

  /**
   * Retrieve authoritative 100%-accurate Decimal budget summary, expenditure, and personal headroom.
   * GET /api/v1/trips/{tripId}/budget
   */
  public async getTripBudget(tripId: string): Promise<TripBudgetSummaryResponse> {
    return this.request<TripBudgetSummaryResponse>(
      `/trips/${encodeURIComponent(tripId)}/budget`
    );
  }

  /**
   * Retrieve active schedule overlaps, budget breaches, and resolved conflict history.
   * GET /api/v1/trips/{tripId}/conflicts
   */
  public async getTripConflicts(tripId: string): Promise<TripConflictsResponse> {
    return this.request<TripConflictsResponse>(
      `/trips/${encodeURIComponent(tripId)}/conflicts`
    );
  }

  // ==========================================================================
  // Real-Time Group Chat & Grounded AI Concierge Endpoints
  // ==========================================================================

  /**
   * Retrieve paginated group chat history for a Trip Room.
   * GET /api/v1/trips/{tripId}/chat?limit={limit}&offset={offset}
   */
  public async getChatHistory(
    tripId: string,
    limit: number = 50,
    offset: number = 0
  ): Promise<ChatHistoryResponse> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    return this.request<ChatHistoryResponse>(
      `/trips/${encodeURIComponent(tripId)}/chat?${params.toString()}`
    );
  }

  /**
   * Persist and broadcast a group chat message to all connected room participants.
   * POST /api/v1/trips/{tripId}/chat
   */
  public async sendChatMessage(
    tripId: string,
    payload: ChatMessageCreateRequest
  ): Promise<ChatMessageResponse> {
    return this.request<ChatMessageResponse>(
      `/trips/${encodeURIComponent(tripId)}/chat`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Query the grounded AI Concierge for hard-constraint-verified recommendations.
   * Backend persists the answer into chat_messages and broadcasts trip.ai.suggestion.
   * POST /api/v1/trips/{tripId}/ai/ask
   */
  public async askAiConcierge(
    tripId: string,
    payload: AIConciergeAskRequest
  ): Promise<AIConciergeAskResponse> {
    return this.request<AIConciergeAskResponse>(
      `/trips/${encodeURIComponent(tripId)}/ai/ask`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  }

  // ============================================================================
  // Trip Invitations & Join-by-Code Endpoints
  // ============================================================================

  /**
   * Retrieve invitations and active invite code for a Trip Room.
   * Backend masks sensitive codes/emails for non-leader members.
   * GET /api/v1/trips/{tripId}/invitations
   */
  public async getTripInvitations(tripId: string): Promise<InvitationListResponse> {
    return this.request<InvitationListResponse>(
      `/trips/${encodeURIComponent(tripId)}/invitations`
    );
  }

  /**
   * Create a new invitation or regenerate the room's invitation code (Leader/Admin only).
   * POST /api/v1/trips/{tripId}/invitations
   */
  public async createOrRegenerateInvitation(
    tripId: string,
    payload: InvitationCreateRequest = {}
  ): Promise<InvitationResponse> {
    return this.request<InvitationResponse>(
      `/trips/${encodeURIComponent(tripId)}/invitations`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Revoke an existing invitation (Leader/Admin only).
   * DELETE /api/v1/trips/{tripId}/invitations/{invitationId}
   */
  public async revokeInvitation(
    tripId: string,
    invitationId: string
  ): Promise<InvitationResponse> {
    return this.request<InvitationResponse>(
      `/trips/${encodeURIComponent(tripId)}/invitations/${encodeURIComponent(invitationId)}`,
      {
        method: 'DELETE',
      }
    );
  }

  /**
   * Validate an invitation code and join the corresponding Trip Room.
   * POST /api/v1/invitations/join
   */
  public async joinTripByCode(
    payload: InvitationJoinRequest
  ): Promise<JoinTripResponse> {
    return this.request<JoinTripResponse>('/invitations/join', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  /**
   * List participants in a Trip Room.
   * GET /api/v1/trips/{tripId}/members
   */
  public async getTripMembers(tripId: string): Promise<MemberListResponse> {
    return this.request<MemberListResponse>(
      `/trips/${encodeURIComponent(tripId)}/members`
    );
  }
}

export const apiClient = new ApiClient();
