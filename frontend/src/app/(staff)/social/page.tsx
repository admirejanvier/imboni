"use client";

import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, Textarea, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/useApi";

type Referral = { id: string; household: string; programme: string; status: string; reason: string; outcome_note: string; created_by: string; created_at: string };
type Programme = { code: string; name: string; administering_institution: string; is_demo: boolean };
const NEXT: Record<string, string[]> = { proposed: ["referred", "closed"], referred: ["accepted", "declined", "closed"], accepted: ["closed"], declined: ["closed"], closed: [] };

export default function SocialPage() {
  const { purpose, can } = useSession();
  const list = useApi<Page<Referral>>(purpose ? "social/referrals/" : null, { purpose });
  const programmes = useApi<Page<Programme>>("social/programmes/");
  const [notice, setNotice] = useState<string | null>(null);
  const [create, creating, createErr] = useAction(async (f: FormData) => {
    await api("social/referrals/", { body: Object.fromEntries(f) });
    setNotice("Referral proposed.");
  }, () => list.reload());
  const [move, moving, moveErr] = useAction(async (id: string, status: string) => {
    await api(`social/referrals/${id}/status/`, { body: { status } });
    setNotice(`Referral marked ${status}.`);
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Social protection" subtitle="Sensitive: referrals of households to support programmes. Eligibility is decided by the administering institution." />
      <RequirePurpose suggested="social_protection">
        {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <ErrorBox error={list.error ?? moveErr} />
            {list.loading ? <Loading /> : (
              <Table rows={list.data?.results ?? []} empty="No referrals."
                     columns={[
                       { key: "h", header: "Household", render: (r) => <span className="font-mono">{r.household}</span> },
                       { key: "p", header: "Programme", render: (r) => programmes.data?.results.find((p) => p.code === r.programme)?.name ?? r.programme },
                       { key: "s", header: "Status", render: (r) => <Badge value={r.status} /> },
                       { key: "r", header: "Reason", render: (r) => r.reason },
                       { key: "at", header: "Created", render: (r) => fmtDate(r.created_at) },
                       { key: "a", header: "", render: (r) => can("social.manage") && (
                         <div className="flex flex-wrap gap-1">{NEXT[r.status].map((s) => (
                           <Button key={s} variant="secondary" className="!px-2 !py-1 text-xs" disabled={moving} onClick={() => move(r.id, s)}>{s}</Button>))}</div>) },
                     ]} />
            )}
          </div>
          {can("social.manage") && (
            <Card title="Propose a referral">
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create(new FormData(e.currentTarget)); }}>
                <ErrorBox error={createErr} />
                <Field label="Household ID" hint="From the household page address"><Input name="household" required /></Field>
                <Field label="Programme"><Select name="programme" required options={(programmes.data?.results ?? []).map((p) => ({ value: p.code, label: p.name }))} /></Field>
                <Field label="Reason"><Textarea name="reason" required /></Field>
                <Button disabled={creating}>Propose</Button>
              </form>
            </Card>
          )}
        </div>
      </RequirePurpose>
    </>
  );
}
