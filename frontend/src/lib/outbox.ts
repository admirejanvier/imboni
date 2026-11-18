"use client";

/**
 * Offline outbox (IndexedDB).
 *
 * Only non-sensitive SUBMISSIONS are queued (a citizen's own request or
 * complaint), never downloaded personal records. Each item carries a
 * client_reference UUID, so re-sending after a dropped connection returns the
 * original record instead of creating a duplicate (the server enforces this).
 *
 * Guarantees:
 * - An item leaves the outbox only after the server confirms it (2xx).
 * - A server rejection (4xx) keeps the item, marked "rejected" with the reason,
 *   until the user discards it explicitly. Nothing is dropped silently.
 * - Network failures leave the item "pending" for the next attempt.
 */
import { ApiError, NetworkError, api } from "./api";

export type OutboxItem = {
  client_reference: string;
  kind: "service_request" | "complaint";
  url: string;
  body: Record<string, unknown>;
  label: string;
  owner: string;
  created_at: string;
  status: "pending" | "sending" | "rejected";
  error?: string;
  attempts: number;
};

const DB = "imboni-offline";
const STORE = "outbox";
const MAX_AGE_DAYS = 14; // offline items expire; the user is told before they are discarded

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "client_reference" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return new Promise<T>((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const req = fn(t.objectStore(STORE));
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

const listeners = new Set<() => void>();
function notify() {
  listeners.forEach((l) => l());
}
export function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export async function listOutbox(owner: string): Promise<OutboxItem[]> {
  const all = await tx<OutboxItem[]>("readonly", (s) => s.getAll() as IDBRequest<OutboxItem[]>);
  return all.filter((i) => i.owner === owner).sort((a, b) => a.created_at.localeCompare(b.created_at));
}

export async function enqueue(item: Omit<OutboxItem, "status" | "attempts" | "created_at">) {
  await tx("readwrite", (s) => s.put({ ...item, status: "pending", attempts: 0, created_at: new Date().toISOString() }));
  notify();
}

export async function discard(client_reference: string) {
  await tx("readwrite", (s) => s.delete(client_reference));
  notify();
}

/** Try to send every pending item. Returns how many were confirmed by the server. */
export async function flush(owner: string): Promise<number> {
  let sent = 0;
  for (const item of await listOutbox(owner)) {
    if (item.status === "rejected") continue;
    const ageDays = (Date.now() - Date.parse(item.created_at)) / 86_400_000;
    if (ageDays > MAX_AGE_DAYS) {
      await tx("readwrite", (s) => s.put({ ...item, status: "rejected", error: "Expired offline item: please submit again." }));
      continue;
    }
    try {
      await api(item.url, { method: "POST", body: { ...item.body, client_reference: item.client_reference } });
      await tx("readwrite", (s) => s.delete(item.client_reference));
      sent += 1;
    } catch (e) {
      if (e instanceof NetworkError) break; // still offline: keep everything for later
      const msg = e instanceof ApiError ? e.message : "Unexpected error";
      await tx("readwrite", (s) => s.put({ ...item, status: "rejected", error: msg, attempts: item.attempts + 1 }));
    }
  }
  notify();
  return sent;
}

export function newClientReference(): string {
  return crypto.randomUUID();
}
