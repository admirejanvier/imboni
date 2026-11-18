"use client";

import { useCallback, useEffect, useState } from "react";

import { useOnline } from "@/lib/browser";
import { discard, flush, listOutbox, subscribe, type OutboxItem } from "@/lib/outbox";

import { Alert, Button, fmtDate } from "./ui";

/** Shows queued offline submissions and sends them when the connection returns. */
export function OutboxStatus({ owner, onSent }: { owner: string; onSent?: () => void }) {
  const [items, setItems] = useState<OutboxItem[]>([]);
  const online = useOnline();
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(() => { listOutbox(owner).then(setItems).catch(() => setItems([])); }, [owner]);

  const send = useCallback(async () => {
    if (!navigator.onLine) return;
    setBusy(true);
    try {
      const n = await flush(owner);
      if (n) onSent?.();
    } finally {
      setBusy(false);
      refresh();
    }
  }, [owner, onSent, refresh]);

  // Load the queue, keep it in sync, and send whenever we are (or come back) online.
  useEffect(() => subscribe(refresh), [refresh]);
  useEffect(() => {
    if (!online) return;
    const t = setTimeout(send, 0); // deferred: never set state synchronously inside the effect
    return () => clearTimeout(t);
  }, [online, send]);
  useEffect(() => {
    const t = setTimeout(refresh, 0);
    return () => clearTimeout(t);
  }, [refresh]);

  if (!online && !items.length) return <Alert tone="warn">You are offline. You can still prepare a request or complaint; it will be sent when you reconnect.</Alert>;
  if (!items.length) return null;
  const rejected = items.filter((i) => i.status === "rejected");
  return (
    <Alert tone={rejected.length ? "error" : "warn"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium">
          {items.length - rejected.length} waiting to be sent{rejected.length ? ` · ${rejected.length} need your attention` : ""}
          {!online && " (offline)"}
        </span>
        {online && <Button variant="secondary" className="!py-1" disabled={busy} onClick={send}>{busy ? "Sending…" : "Send now"}</Button>}
      </div>
      <ul className="mt-2 space-y-1">
        {items.map((i) => (
          <li key={i.client_reference} className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>{i.label} · saved {fmtDate(i.created_at, true)}{i.error && <span className="text-danger"> · {i.error}</span>}</span>
            {i.status === "rejected" && <button className="text-xs underline" onClick={() => discard(i.client_reference)}>Discard</button>}
          </li>
        ))}
      </ul>
    </Alert>
  );
}
