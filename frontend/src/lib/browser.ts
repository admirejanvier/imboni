"use client";

import { useCallback, useSyncExternalStore } from "react";

/** navigator.onLine as React state (server snapshot: assume online). */
export function useOnline(): boolean {
  return useSyncExternalStore(
    (cb) => {
      window.addEventListener("online", cb);
      window.addEventListener("offline", cb);
      return () => {
        window.removeEventListener("online", cb);
        window.removeEventListener("offline", cb);
      };
    },
    () => navigator.onLine,
    () => true,
  );
}

const storageListeners = new Set<() => void>();

/** A sessionStorage value as React state (per-tab; cleared when the tab closes). */
export function useSessionValue(key: string): [string | null, (v: string | null) => void] {
  const value = useSyncExternalStore(
    (cb) => {
      storageListeners.add(cb);
      return () => storageListeners.delete(cb);
    },
    () => {
      try {
        return sessionStorage.getItem(key);
      } catch {
        return null;
      }
    },
    () => null,
  );
  const set = useCallback((v: string | null) => {
    try {
      if (v) sessionStorage.setItem(key, v);
      else sessionStorage.removeItem(key);
    } catch {
      /* storage unavailable: value simply isn't remembered */
    }
    storageListeners.forEach((l) => l());
  }, [key]);
  return [value, set];
}
