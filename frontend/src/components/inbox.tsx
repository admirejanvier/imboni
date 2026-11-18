"use client";

import { Button, Card, ErrorBox, Loading, fmtDate, useAction } from "./ui";
import { api, type Page } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Notification = { id: string; title: string; body: string; created_at: string; read_at: string | null };

/** The signed-in user's own in-app notifications (staff and residents). */
export function Inbox() {
  const list = useApi<Page<Notification>>("notifications/inbox/");
  const [readAll, pending] = useAction(() => api("notifications/inbox/read-all/", { method: "POST" }), () => list.reload());
  const [readOne] = useAction((id: string) => api(`notifications/inbox/${id}/read/`, { method: "POST" }), () => list.reload());
  return (
    <Card title="Notifications" actions={<Button variant="secondary" disabled={pending} onClick={() => readAll()}>Mark all read</Button>}>
      <ErrorBox error={list.error} />
      {list.loading ? <Loading /> : list.data?.results.length ? (
        <ul className="divide-y divide-border">
          {list.data.results.map((n) => (
            <li key={n.id} className="flex gap-3 py-3">
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read_at ? "bg-transparent" : "bg-primary"}`} />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">{n.title}</div>
                <div className="text-sm text-muted">{n.body}</div>
                <div className="text-xs text-muted">{fmtDate(n.created_at, true)}</div>
              </div>
              {!n.read_at && <button className="text-xs text-primary underline" onClick={() => readOne(n.id)}>Mark read</button>}
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-muted">No notifications.</p>}
    </Card>
  );
}
