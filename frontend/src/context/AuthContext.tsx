/**
 * TRAVELMATE AI — Authoritative Authentication & RBAC Context
 *
 * Security & Architectural Guarantees:
 * 1. Genuine Credentials & Server-Authoritative Roles:
 *    - All authentication flows authenticate against backend FastAPI endpoints (/auth/login, /auth/register).
 *    - User roles (viewer, planner, leader, admin) are granted solely by the backend.
 *    - No mock authentication, synthetic users, or client-side demo role switchers are permitted.
 * 2. Password Hashing:
 *    - Passwords are submitted in plaintext over TLS directly to the server.
 *    - Server hashes passwords using PBKDF2-HMAC-SHA256 with 600,000 iterations.
 *    - No client-side hashing is performed.
 * 3. Session Persistence Strategy (sessionStorage):
 *    - Tokens and user metadata are preserved in browser sessionStorage.
 *    - Session is strictly tab-scoped and cleared when the browser tab is closed.
 *    - XSS Limitation: If malicious script executes within the origin, sessionStorage can be read.
 *      Mitigated via backend 60-minute token expiration, refresh-token rotation, strict CSP,
 *      and server-side RBAC validation on every protected endpoint.
 */

import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiClient, ApiClientError } from '../services/api';
import {
  AuthTokenResponse,
  LoginRequest,
  RegisterRequest,
  UserProfile,
  UserRole,
} from '../types';

export interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (credentials: LoginRequest) => Promise<AuthTokenResponse>;
  register: (payload: RegisterRequest) => Promise<AuthTokenResponse>;
  logout: () => void;
  setSession: (user: UserProfile, accessToken: string, refreshToken: string) => void;
  clearSession: () => void;
  hasMinimumRole: (requiredRole: UserRole) => boolean;
  refreshUserProfile: () => Promise<void>;
}

const ROLE_HIERARCHY: Record<UserRole, number> = {
  viewer: 1,
  planner: 2,
  leader: 3,
  admin: 4,
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(() => apiClient.getStoredUser());
  const [token, setToken] = useState<string | null>(() => apiClient.getAccessToken());
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // Set up auth error callback and perform background token verification on mount
  useEffect(() => {
    let isMounted = true;

    // Listen for unrecoverable auth errors from the API client (e.g. expired refresh token)
    apiClient.setOnAuthError(() => {
      if (isMounted) {
        setUser(null);
        setToken(null);
      }
    });

    const verifySession = async () => {
      const storedToken = apiClient.getAccessToken();
      const storedUser = apiClient.getStoredUser();

      if (storedToken && storedUser) {
        try {
          // Re-verify current token against /auth/me to ensure user is active & valid
          const freshUser = await apiClient.getMe();
          if (isMounted) {
            setUser(freshUser);
            setToken(apiClient.getAccessToken());
          }
        } catch (err) {
          // If 401 or token is invalid, clearSession is called by apiClient automatically
          if (isMounted && err instanceof ApiClientError && err.status === 401) {
            setUser(null);
            setToken(null);
          }
        }
      }
      if (isMounted) {
        setIsLoading(false);
      }
    };

    verifySession();

    return () => {
      isMounted = false;
      apiClient.setOnAuthError(null);
    };
  }, []);

  const login = async (credentials: LoginRequest): Promise<AuthTokenResponse> => {
    setIsLoading(true);
    try {
      const resp = await apiClient.login(credentials);
      setUser(resp.user);
      setToken(resp.accessToken);
      return resp;
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (payload: RegisterRequest): Promise<AuthTokenResponse> => {
    setIsLoading(true);
    try {
      const resp = await apiClient.register(payload);
      setUser(resp.user);
      setToken(resp.accessToken);
      return resp;
    } finally {
      setIsLoading(false);
    }
  };

  const logout = () => {
    apiClient.clearSession();
    setUser(null);
    setToken(null);
  };

  const setSession = (
    nextUser: UserProfile,
    accessToken: string,
    refreshToken: string
  ) => {
    apiClient.setSession(accessToken, refreshToken, nextUser);
    setUser(nextUser);
    setToken(accessToken);
  };

  const clearSession = () => {
    logout();
  };

  const refreshUserProfile = async (): Promise<void> => {
    if (!token) return;
    try {
      const freshUser = await apiClient.getMe();
      setUser(freshUser);
    } catch {
      // If fetching me fails, apiClient handles 401 refresh
    }
  };

  const hasMinimumRole = (requiredRole: UserRole): boolean => {
    if (!user) return false;
    return ROLE_HIERARCHY[user.role] >= ROLE_HIERARCHY[requiredRole];
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(user && token),
        isLoading,
        login,
        register,
        logout,
        setSession,
        clearSession,
        hasMinimumRole,
        refreshUserProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextValue => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
