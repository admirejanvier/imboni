"use client";

import { useState } from "react";

import { Badge, Button, ErrorBox, Input, Loading, PageHeader, Table, fmtDate } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Log = { id: string; occurred_at: string; actor_label: string; action: string; outcome: string; target_type: string; target_id: string; ip_address: string | null };
type Access = { id: number; occurred_at: string; actor: string; action: string; purpose: string; resource: string; record_count: number };

export default function AuditPage() {
  const [tab, setTab] = useState<"audit" | "access">("audit");
  const [actor, setActor] = useState("");
  const [filter, setFilter] = useState("");
  const audit = useApi<Page<Log>>(tab === "audit" ? "audit/logs/" : null, { params: { actor: filter } });
  const access = useApi<Page<Access>>(tab === "access" ? "audit/data-access/" : null, { params: { actor: filter } });

  return (
    <>
      <PageHeader title="Audit trail" subtitle="Append-only: the database itself refuses edits and deletions."
                  actions={<form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setFilter(actor.trim()); }}>
                    <Input placeholder="Filter by username" value={actor} onChange={(e) => setActor(e.target.value)} className="!w-48" />
                    <Button variant="secondary">Filter</Button>
                  </form>} />
      <div className="mb-4 flex gap-2">
        <Button variant={tab === "audit" ? "primary" : "secondary"} onClick={() => setTab("audit")}>Actions</Button>
        <Button variant={tab === "access" ? "primary" : "secondary"} onClick={() => setTab("access")}>Personal-data access</Button>
      </div>
      {tab === "audit" ? (
        <>
          <ErrorBox error={audit.error} />
          {audit.loading ? <Loading /> : (
            <Table rows={audit.data?.results ?? []} columns={[
              { key: "t", header: "When", render: (l) => fmtDate(l.occurred_at, true) },
              { key: "a", header: "Who", render: (l) => l.actor_label || "anonymous" },
              { key: "x", header: "Action", render: (l) => <span className="font-mono text-xs">{l.action}</span> },
              { key: "o", header: "Outcome", render: (l) => <Badge value={l.outcome === "success" ? "approved" : l.outcome === "denied" ? "rejected" : "pending"} label={l.outcome} /> },
              { key: "g", header: "Target", render: (l) => <span className="text-xs text-muted">{l.target_type} {l.target_id.slice(0, 8)}</span> },
              { key: "ip", header: "IP", render: (l) => l.ip_address ?? "—" },
            ]} />
          )}
        </>
      ) : (
        <>
          <ErrorBox error={access.error} />
          {access.loading ? <Loading /> : (
            <Table rows={access.data?.results ?? []} columns={[
              { key: "t", header: "When", render: (l) => fmtDate(l.occurred_at, true) },
              { key: "a", header: "Who", render: (l) => l.actor },
              { key: "x", header: "Action", render: (l) => l.action },
              { key: "p", header: "Declared purpose", render: (l) => l.purpose.replaceAll("_", " ") },
              { key: "r", header: "Resource", render: (l) => <span className="font-mono text-xs">{l.resource}</span> },
              { key: "n", header: "Records", render: (l) => l.record_count, className: "tabular-nums" },
            ]} />
          )}
        </>
      )}
    </>
  );
}
