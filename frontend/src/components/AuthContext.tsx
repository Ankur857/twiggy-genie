"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import type { Cart, User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  cart: Cart | null;
  loading: boolean;
  login: (token: string) => Promise<void>;
  logout: () => void;
  refreshCart: () => Promise<Cart | null>;
  setCart: (cart: Cart | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshCart = useCallback(async (): Promise<Cart | null> => {
    const activeToken = getStoredToken();
    if (!activeToken) {
      setCart(null);
      return null;
    }
    try {
      const data = await apiFetch<Cart>("/cart");
      setCart(data);
      return data;
    } catch {
      return null;
    }
  }, []);

  const loadProfile = useCallback(async () => {
    const saved = getStoredToken();
    if (!saved) {
      setUser(null);
      setToken(null);
      setCart(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<User>("/auth/me");
      setToken(saved);
      setUser(me);
      const cartData = await apiFetch<Cart>("/cart");
      setCart(cartData);
    } catch {
      setStoredToken(null);
      setToken(null);
      setUser(null);
      setCart(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const login = useCallback(async (newToken: string) => {
    setStoredToken(newToken);
    setToken(newToken);
    const me = await apiFetch<User>("/auth/me");
    setUser(me);
    const cartData = await apiFetch<Cart>("/cart");
    setCart(cartData);
  }, []);

  const logout = useCallback(() => {
    setStoredToken(null);
    setToken(null);
    setUser(null);
    setCart(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, token, cart, loading, login, logout, refreshCart, setCart }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
