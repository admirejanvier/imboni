"use client";

import { useState } from "react";

import { Modal } from "@/components/modal";
import { RequirePurpose } from "@/components/purpose";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/useApi";

type Payment = { id: string; reference: string; payer: { id: string; full_name: string }; purpose: string; amount: string; currency: string;
  status: string; receipt_number: string; created_by: string; verified_by: string | null; created_at: string };

export default function PaymentsPage() {
  const { purpose, can, me } = useSession();
  const list = useApi<Page<Payment>>(purpose ? "payments/references/" : null, { purpose });
  const recon = useApi<{ rows: { status: string; purpose: string; count: number; total: string }[] }>("payments/references/reconciliation/");
  const [verifying, setVerifying] = useState<Payment | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const reload = () => { list.reload(); recon.reload(); };
  const [create, creating, createErr] = useAction(async (f: FormData) => {
    const p = await api<Payment>("payments/references/", { body: Object.fromEntries(f) });
    setNotice(`Payment reference ${p.reference} issued. Give it to the payer.`);
  }, reload);
  const [verify, saving, verifyErr] = useAction(async (f: FormData) => {
    await api(`payments/references/${verifying?.id}/verify/`, { body: Object.fromEntries(f) });
    setVerifying(null);
    setNotice("Verification recorded.");
  }, reload);

  return (
    <>
      <PageHeader title="Payment references" subtitle="Imboni issues references and records receipt checks. It does not collect or hold money." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <RequirePurpose suggested="service_delivery">
            <ErrorBox error={list.error} />
            {list.loading ? <Loading /> : (
              <Table rows={list.data?.results ?? []} empty="No payment references."
                     columns={[
                       { key: "ref", header: "Reference", render: (p) => <span className="font-mono text-xs">{p.reference}</span> },
                       { key: "who", header: "Payer", render: (p) => p.payer.full_name },
                       { key: "for", header: "Purpose", render: (p) => p.purpose },
                       { key: "amt", header: "Amount", render: (p) => `${Number(p.amount).toLocaleString()} ${p.currency}`, className: "tabular-nums" },
                       { key: "s", header: "Status", render: (p) => <Badge value={p.status} /> },
                       { key: "at", header: "Issued", render: (p) => fmtDate(p.created_at) },
                       { key: "a", header: "", render: (p) => p.status === "pending" && can("payments.verify") && p.created_by !== me?.username
                         ? <Button variant="secondary" onClick={() => setVerifying(p)}>Verify</Button> : null },
                     ]} />
            )}
          </RequirePurpose>
          <Card title="Reconciliation (your area)">
            <Table rows={recon.data?.rows ?? []} empty="No payments yet." columns={[
              { key: "s", header: "Status", render: (r) => <Badge value={r.status} /> },
              { key: "p", header: "Purpose", render: (r) => r.purpose },
              { key: "c", header: "Count", render: (r) => r.count, className: "tabular-nums" },
              { key: "t", header: "Total (RWF)", render: (r) => Number(r.total).toLocaleString(), className: "tabular-nums" },
            ]} />
          </Card>
        </div>
        <Card title="Issue a payment reference">
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create(new FormData(e.currentTarget)); }}>
            <ErrorBox error={createErr} />
            <Field label="Payer (resident ID)"><Input name="payer" required /></Field>
            <Field label="Purpose"><Input name="purpose" required /></Field>
            <Field label="Amount (RWF)"><Input name="amount" type="number" min="1" step="1" required /></Field>
            <Button disabled={creating}>Issue reference</Button>
          </form>
        </Card>
      </div>
      <Modal open={!!verifying} onClose={() => setVerifying(null)} title={`Verify ${verifying?.reference ?? ""}`}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); verify(new FormData(e.currentTarget)); }}>
          <ErrorBox error={verifyErr} />
          <Field label="Outcome"><Select name="outcome" options={[{ value: "verified", label: "Receipt checked: paid" }, { value: "failed", label: "Could not be verified" }]} /></Field>
          <Field label="Receipt number"><Input name="receipt_number" /></Field>
          <Field label="Channel (as reported)"><Input name="channel" placeholder="e.g. bank deposit" /></Field>
          <Field label="External reference"><Input name="external_reference" /></Field>
          <Button disabled={saving}>Record</Button>
        </form>
      </Modal>
    </>
  );
}
