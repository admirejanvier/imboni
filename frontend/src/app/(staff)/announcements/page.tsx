"use client";

import { useState } from "react";

import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Textarea, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/useApi";

type Announcement = { id: string; title: string; body: string; priority: string; area: string; published_by: string; recipients_count: number; created_at: string };

export default function AnnouncementsPage() {
  const { can, primary } = useSession();
  const list = useApi<Page<Announcement>>("notifications/announcements/");
  const [notice, setNotice] = useState<string | null>(null);
  const [publish, pending, err] = useAction(async (f: FormData) => {
    const a = await api<Announcement>("notifications/announcements/", { body: {
      ...Object.fromEntries(f), audience_staff: f.get("audience_staff") === "on", audience_citizens: f.get("audience_citizens") === "on" } });
    setNotice(`Published to ${a.recipients_count} people.`);
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Announcements" subtitle="From your area and the levels above it." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <ErrorBox error={list.error} />
          {list.loading ? <Loading /> : list.data?.results.length ? list.data.results.map((a) => (
            <Card key={a.id}>
              <div className="flex flex-wrap items-center gap-2">
                {a.priority === "emergency" && <Badge value="urgent" label="Emergency" />}
                <h2 className="font-semibold">{a.title}</h2>
              </div>
              <p className="mt-2 whitespace-pre-wrap text-sm">{a.body}</p>
              <p className="mt-2 text-xs text-muted">{a.area} · {a.published_by} · {fmtDate(a.created_at, true)} · {a.recipients_count} recipients</p>
            </Card>
          )) : <p className="text-sm text-muted">No announcements.</p>}
        </div>
        {can("notifications.announce") && (
          <Card title="Publish">
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); publish(new FormData(e.currentTarget)); }}>
              <ErrorBox error={err} />
              <Field label="Area (unit code)" hint="Empty = national (national roles only)"><Input name="unit_code" defaultValue={primary?.scope.code ?? ""} /></Field>
              <Field label="Title"><Input name="title" required /></Field>
              <Field label="Message"><Textarea name="body" required rows={5} /></Field>
              <Field label="Priority"><Select name="priority" options={[{ value: "normal", label: "Normal" },
                ...(can("notifications.announce_emergency") ? [{ value: "emergency", label: "Emergency" }] : [])]} /></Field>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="audience_staff" defaultChecked /> Staff</label>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="audience_citizens" defaultChecked /> Residents with accounts</label>
              <Button disabled={pending}>Publish</Button>
            </form>
          </Card>
        )}
      </div>
    </>
  );
}
