"use client";

import Link from "next/link";
import { useState } from "react";

import { OutboxStatus } from "@/components/outbox-status";
import { ServiceForm } from "@/components/service-form";
import { Alert, Badge, Button, Card, ErrorBox, Loading, PageHeader, fmtDate } from "@/components/ui";
import { NetworkError, api, type Page } from "@/lib/api";
import { enqueue, newClientReference } from "@/lib/outbox";
import { useSession } from "@/lib/session";
import type { ServiceRequest, ServiceType } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function PortalRequests() {
  const { me } = useSession();
  const list = useApi<Page<ServiceRequest>>("portal/requests/");
  const types = useApi<Page<ServiceType>>("services/types/");
  const [code, setCode] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<{ tone: "success" | "warn"; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const selected = types.data?.results.find((t) => t.code === code) ?? null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !me) return;
    setPending(true);
    setError(null);
    const body = { service_type: code, form_data: values };
    const client_reference = newClientReference();
    try {
      const r = await api<ServiceRequest>("portal/requests/", { body: { ...body, client_reference } });
      setNotice({ tone: "success", text: `Request ${r.reference} received. You will be notified at each step.` });
      setCode(""); setValues({});
      list.reload();
    } catch (err) {
      if (err instanceof NetworkError) {
        await enqueue({ client_reference, kind: "service_request", url: "portal/requests/", body, label: selected.name, owner: me.username });
        setNotice({ tone: "warn", text: "No connection. Your request is saved on this device and will be sent automatically." });
        setCode(""); setValues({});
      } else setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader title="My requests" />
      {me && <OutboxStatus owner={me.username} onSent={() => list.reload()} />}
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <Card title="Apply for a service">
        {error && <div className="mb-3"><Alert tone="error">{error}</Alert></div>}
        <ErrorBox error={types.error} />
        <form onSubmit={submit} className="max-w-xl space-y-4">
          <ServiceForm types={types.data?.results ?? []} selected={selected} onSelect={(c) => { setCode(c); setValues({}); }} values={values} onChange={setValues} />
          <Button disabled={pending || !selected}>{pending ? "Sending…" : "Submit"}</Button>
        </form>
      </Card>
      <Card title="Submitted">
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : list.data?.results.length ? (
          <ul className="divide-y divide-border">
            {list.data.results.map((r) => (
              <li key={r.id}>
                <Link href={`/portal/requests/${r.id}`} className="flex flex-wrap items-center justify-between gap-2 py-3 hover:bg-surface-2">
                  <div>
                    <div className="font-medium">{r.service_name}</div>
                    <div className="text-xs text-muted"><span className="font-mono">{r.reference}</span> · {fmtDate(r.created_at)}{r.current_step && ` · now at ${r.current_step.handling_level} level`}</div>
                  </div>
                  <Badge value={r.status} />
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted">You have not submitted any requests.</p>}
      </Card>
    </>
  );
}
