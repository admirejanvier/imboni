"use client";

import { useState } from "react";

import { OutboxStatus } from "@/components/outbox-status";
import { Timeline } from "@/components/timeline";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Textarea, fmtDate, label } from "@/components/ui";
import { NetworkError, api, type Page } from "@/lib/api";
import { enqueue, newClientReference } from "@/lib/outbox";
import { useSession } from "@/lib/session";
import { CASE_TYPES } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type MyCase = { id: string; reference: string; case_type: string; title: string; status: string; current_level: string; resolution: string; created_at: string;
  description?: string; timeline?: { kind: string; to: string; comment: string; at: string }[] };

export default function PortalCases() {
  const { me } = useSession();
  const list = useApi<Page<MyCase>>("portal/cases/");
  const [openId, setOpenId] = useState<string | null>(null);
  const detail = useApi<MyCase>(openId ? `portal/cases/${openId}/` : null);
  const [form, setForm] = useState({ case_type: "complaint", title: "", description: "", parcel_reference: "" });
  const [notice, setNotice] = useState<{ tone: "success" | "warn"; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!me) return;
    setPending(true);
    setError(null);
    const client_reference = newClientReference();
    try {
      const c = await api<MyCase>("portal/cases/", { body: { ...form, client_reference } });
      setNotice({ tone: "success", text: `Received as ${c.reference}. Your village office has been notified.` });
      setForm({ ...form, title: "", description: "", parcel_reference: "" });
      list.reload();
    } catch (err) {
      if (err instanceof NetworkError) {
        await enqueue({ client_reference, kind: "complaint", url: "portal/cases/", body: form, label: form.title || "Complaint", owner: me.username });
        setNotice({ tone: "warn", text: "No connection. Your report is saved on this device and will be sent automatically." });
        setForm({ ...form, title: "", description: "", parcel_reference: "" });
      } else setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader title="Complaints & reports" subtitle="Report a problem with a service, an incident, broken infrastructure or a land matter." />
      {me && <OutboxStatus owner={me.username} onSent={() => list.reload()} />}
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <Card title="New report">
        {error && <div className="mb-3"><Alert tone="error">{error}</Alert></div>}
        <form onSubmit={submit} className="grid max-w-2xl gap-4 md:grid-cols-2">
          <Field label="Type"><Select value={form.case_type} onChange={set("case_type")} options={CASE_TYPES.filter((t) => t.value !== "social_protection")} /></Field>
          <Field label="Short title"><Input required value={form.title} onChange={set("title")} /></Field>
          <div className="md:col-span-2"><Field label="What happened?"><Textarea required value={form.description} onChange={set("description")} /></Field></div>
          {form.case_type === "land_dispute" && <Field label="Parcel UPI (if known)"><Input value={form.parcel_reference} onChange={set("parcel_reference")} /></Field>}
          <div className="md:col-span-2"><Button disabled={pending}>{pending ? "Sending…" : "Send report"}</Button></div>
        </form>
      </Card>
      <Card title="My reports">
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : list.data?.results.length ? (
          <ul className="divide-y divide-border">
            {list.data.results.map((c) => (
              <li key={c.id} className="py-3">
                <button className="flex w-full flex-wrap items-center justify-between gap-2 text-left" onClick={() => setOpenId(openId === c.id ? null : c.id)}>
                  <div>
                    <div className="font-medium">{c.title}</div>
                    <div className="text-xs text-muted"><span className="font-mono">{c.reference}</span> · {label(c.case_type)} · {fmtDate(c.created_at)} · {c.current_level} level</div>
                  </div>
                  <Badge value={c.status} />
                </button>
                {openId === c.id && (
                  <div className="mt-3 rounded-lg bg-surface-2 p-3">
                    {detail.loading || !detail.data ? <Loading /> : (
                      <>
                        <p className="mb-3 text-sm">{detail.data.description}</p>
                        <Timeline items={(detail.data.timeline ?? []).map((t) => ({ title: t.kind, detail: [t.to, t.comment].filter(Boolean).join(" · "), at: t.at }))} />
                        {c.resolution && <p className="mt-3 text-sm"><b>Outcome:</b> {c.resolution}</p>}
                      </>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted">You have not sent any reports.</p>}
      </Card>
    </>
  );
}
