import React, { createContext, useContext, useState } from 'react';
import { UserProfile, UserRole } from '../types';
import { apiClient } from '../services/api';

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  setSession: (user: UserProfile, token: string) => void;
  clearSession: () => void;
  hasMinimumRole: (requiredRole: UserRole) => boolean;
}

const ROLE_HIERARCHY: Record<UserRole, number> = {
  viewer: 1,
  planner: 2,
  leader: 3,
  admin: 4,
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState<string | null>(null);

  const setSession = (nextUser: UserProfile, nextToken: string) => {
    setUser(nextUser);
    setToken(nextToken);
    apiClient.setAccessToken(nextToken);
  };

  const clearSession = () => {
    setUser(null);
    setToken(null);
    apiClient.setAccessToken(null);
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
        setSession,
        clearSession,
        hasMinimumRole,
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
