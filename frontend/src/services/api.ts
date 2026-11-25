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
  ApiErrorDetail,
  ApiErrorEnvelope,
  AuthTokenResponse,
  HealthResponse,
  InteractionCreateRequest,
  InteractionResponse,
  LoginRequest,
  RecommendationQueryOptions,
  RecommendationRailResponse,
  RegisterRequest,
  TokenRefreshRequest,
  TripAnalyticsResponse,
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
}

export const apiClient = new ApiClient();
