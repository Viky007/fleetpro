import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, clearToken, getToken, registerUnauthorizedHandler, setToken } from "../lib/api";

export interface OwnerUser {
  id: number;
  full_name: string;
  username: string;
  email: string;
  phone?: string | null;
  is_owner: boolean;
  last_login_at?: string | null;
}

interface AuthContextValue {
  user: OwnerUser | null;
  needsSetup: boolean;
  backendError: string | null;
  loading: boolean;
  login: (identifier: string, password: string, rememberMe: boolean) => Promise<void>;
  setupOwner: (data: {
    full_name: string;
    username: string;
    email: string;
    phone?: string;
    password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  retryConnection: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<OwnerUser | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const handleUnauthorized = useCallback(() => {
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(handleUnauthorized);
  }, [handleUnauthorized]);

  const initAuth = useCallback(async () => {
    setLoading(true);
    setBackendError(null);
    try {
      const setup = await api.get<{ needs_setup: boolean }>("/auth/setup-status");
      setNeedsSetup(setup.needs_setup);
      if (!setup.needs_setup && getToken()) {
        const me = await api.get<OwnerUser>("/auth/me");
        setUser(me);
      } else {
        setUser(null);
      }
    } catch (err) {
      setUser(null);
      setBackendError(
        err instanceof Error && err.message
          ? `Backend API unavailable (${err.message}). Make sure the FastAPI server and database are running.`
          : "Cannot connect to the FleetPro backend API on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    initAuth();
  }, [initAuth]);

  const login = async (identifier: string, password: string, rememberMe: boolean) => {
    const res = await api.post<{ access_token: string; user: OwnerUser }>("/auth/login", {
      identifier,
      password,
      remember_me: rememberMe,
    });
    setToken(res.access_token, rememberMe);
    setUser(res.user);
    setNeedsSetup(false);
  };

  const setupOwner = async (data: {
    full_name: string;
    username: string;
    email: string;
    phone?: string;
    password: string;
  }) => {
    const res = await api.post<{ access_token: string; user: OwnerUser }>("/auth/setup", data);
    setToken(res.access_token, true);
    setUser(res.user);
    setNeedsSetup(false);
  };

  const logout = async () => {
    try {
      if (getToken()) await api.post("/auth/logout");
    } catch {
      // ignore network error on logout
    }
    clearToken();
    setUser(null);
  };

  const refreshUser = async () => {
    const me = await api.get<OwnerUser>("/auth/me");
    setUser(me);
  };

  return (
    <AuthContext.Provider value={{ user, needsSetup, backendError, loading, login, setupOwner, logout, refreshUser, retryConnection: initAuth }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
