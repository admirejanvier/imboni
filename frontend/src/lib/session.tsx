"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { ApiError, api } from "./api";
import { useSessionValue } from "./browser";
import type { Assignment, Level, Me } from "./types";

type SessionState = {
  me: Me | null;
  loading: boolean;
  refresh: () => Promise<Me | null>;
  logout: () => Promise<void>;
  can: (capability: string) => boolean;
  /** The widest active assignment: decides which dashboard the user sees. */
  primary: Assignment | null;
  purpose: string | null;
  setPurpose: (p: string | null) => void;
};

const SessionContext = createContext<SessionState | null>(null);
const ORDER: Level[] = ["national", "province", "district", "sector", "cell", "village"];

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [purpose, setPurpose] = useSessionValue("imboni.purpose");

  const refresh = useCallback(async () => {
    try {
      const data = await api<Me>("auth/me/");
      setMe(data);
      return data;
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) setMe(null);
      return null;
    }
  }, []);

  useEffect(() => {
    let current = true;
    api<Me>("auth/me/")
      .then((data) => { if (current) setMe(data); })
      .catch(() => { if (current) setMe(null); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, []);

  const logout = useCallback(async () => {
    try {
      await api("auth/logout/", { method: "POST" });
    } finally {
      setMe(null);
      setPurpose(null);
      router.replace("/login");
    }
  }, [router, setPurpose]);

  const value = useMemo<SessionState>(() => {
    const active = (me?.role_assignments ?? []).filter((a) => a.active_in_session);
    const primary = [...active].sort((a, b) => ORDER.indexOf(a.level) - ORDER.indexOf(b.level))[0] ?? null;
    const caps = new Set(me?.capabilities ?? []);
    return { me, loading, refresh, logout, can: (c) => caps.has(c), primary, purpose, setPurpose };
  }, [me, loading, refresh, logout, purpose, setPurpose]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}
