"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { Modal } from "@/components/modal";
import { RequirePurpose } from "@/components/purpose";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, Textarea, fmtDate, label, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Citizen } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Mutuelle = { id: string; coverage_period: string; status: string; method: string; source: string; reference: string; explanation: string; verified_at: string };

function currentPeriod() {
  const y = new Date().getFullYear();
  return new Date().getMonth() >= 6 ? `${y}-${y + 1}` : `${y - 1}-${y}`;
}

export default function CitizenDetail() {
  const { id } = useParams<{ id: string }>();
  const { purpose, can } = useSession();
  const router = useRouter();
  const c = useApi<Citizen>(purpose ? `registry/citizens/${id}/` : null, { purpose });
  const health = useApi<Mutuelle[]>(purpose && can("health.view") ? `health/mutuelle/citizens/${id}/` : null, { purpose });
  const [dialog, setDialog] = useState<null | "verify" | "move" | "correct" | "mutuelle">(null);
  const [notice, setNotice] = useState<string | null>(null);
  const done = (msg: string) => () => { setDialog(null); setNotice(msg); c.reload(); health.reload(); };

  const [verify, verifying, verifyErr] = useAction(async (f: FormData) => {
    await api(`registry/citizens/${id}/verify/`, { body: Object.fromEntries(f) });
  }, done("Verification recorded."));
  const [move, moving, moveErr] = useAction(async (f: FormData) => {
    await api(`registry/citizens/${id}/move/`, { body: Object.fromEntries(f) });
  }, done("Move recorded."));
  const [correct, correcting, correctErr] = useAction(async (f: FormData) => {
    await api(`registry/citizens/${id}/corrections/`, { body: Object.fromEntries(f) });
  }, done("Correction requested. A second authorised officer must approve it."));
  const [checkMutuelle, checking, mutErr] = useAction(async (f: FormData) => {
    const method = String(f.get("method"));
    await api("health/mutuelle/verify/", { body: {
      citizen: id, coverage_period: f.get("coverage_period"), method,
      receipt_seen: f.get("receipt_seen") === "on", receipt_reference: f.get("receipt_reference") ?? "",
    } });
  }, done("Coverage check recorded."));

  const [createHousehold, creatingHh, hhErr] = useAction(async () => {
    const hh = await api<{ id: string }>("registry/households/", { body: { village_code: c.data?.village.code, head: id } });
    router.push(`/households/${hh.id}`);
  });

  const submit = (fn: (f: FormData) => Promise<boolean>) => (e: React.FormEvent<HTMLFormElement>) => { e.preventDefault(); fn(new FormData(e.currentTarget)); };

  return (
    <RequirePurpose>
      <ErrorBox error={c.error} />
      {c.loading || !c.data ? <Loading /> : (
        <>
          <PageHeader title={c.data.full_name}
                      subtitle={<>{c.data.village.name} · <Badge value={c.data.status} /> <Badge value={c.data.verification_status} /></>}
                      actions={<>
                        {can("registry.verify") && <Button variant="secondary" onClick={() => setDialog("verify")}>Record verification</Button>}
                        {can("registry.manage") && <Button variant="secondary" onClick={() => setDialog("move")}>Record move</Button>}
                        {can("registry.request_correction") && <Button variant="secondary" onClick={() => setDialog("correct")}>Request correction</Button>}
                        {can("health.verify_mutuelle") && <Button variant="secondary" onClick={() => setDialog("mutuelle")}>Check Mutuelle</Button>}
                      </>} />
          {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Identity" className="lg:col-span-2">
              <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm md:grid-cols-3">
                {[["Given name", c.data.given_name], ["Family name", c.data.family_name], ["Other names", c.data.other_names || "—"],
                  ["Sex", label(c.data.sex)], ["Date of birth", fmtDate(c.data.date_of_birth)], ["Nationality", c.data.nationality]].map(([k, v]) => (
                  <div key={k}><dt className="text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>
                ))}
              </dl>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div>
                  <h3 className="mb-2 text-sm font-semibold">Identifiers</h3>
                  {c.data.identifiers.length ? c.data.identifiers.map((i) => (
                    <div key={i.id_type} className="text-sm"><span className="text-muted">{label(i.id_type)}:</span> <span className="font-mono">{i.value}</span></div>
                  )) : <p className="text-sm text-muted">None recorded</p>}
                  {c.data.identifiers.some((i) => i.value.includes("•")) && <p className="mt-1 text-xs text-muted">Full numbers are visible at sector level and above.</p>}
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-semibold">Contacts</h3>
                  {c.data.contacts.length ? c.data.contacts.map((x) => <div key={x.value} className="text-sm">{label(x.kind)}: {x.value}</div>)
                    : <p className="text-sm text-muted">None recorded</p>}
                </div>
              </div>
            </Card>
            <Card title="Household">
              {c.data.household ? (
                <div className="text-sm">
                  <Link href={`/households/${c.data.household.id}`} className="font-mono font-medium text-primary underline">{c.data.household.code}</Link>
                  <div className="mt-1 text-muted">Relationship: {label(c.data.household.relationship)}</div>
                </div>
              ) : (
                <div className="space-y-3">
                  <p className="text-sm text-muted">Not in a household.</p>
                  {can("registry.manage") && c.data.status === "active" && (
                    <>
                      <ErrorBox error={hhErr} />
                      <Button variant="secondary" disabled={creatingHh} onClick={() => createHousehold()}>
                        Create household with this resident as head
                      </Button>
                    </>
                  )}
                </div>
              )}
            </Card>
            <Card title="Residence history" className="lg:col-span-2">
              <Table rows={c.data.residency_history ?? []} columns={[
                { key: "v", header: "Village", render: (r) => r.village.name },
                { key: "from", header: "From", render: (r) => fmtDate(r.start_date) },
                { key: "to", header: "To", render: (r) => r.end_date ? fmtDate(r.end_date) : <Badge value="active" label="current" /> },
                { key: "why", header: "Reason", render: (r) => r.reason },
              ]} />
            </Card>
            <Card title="Verifications">
              {c.data.verifications?.length ? (
                <ul className="space-y-2 text-sm">
                  {c.data.verifications.map((v) => (
                    <li key={v.id}><Badge value={v.outcome === "verified" ? "verified" : v.outcome} /> {label(v.method)} · {fmtDate(v.created_at)} · {v.verified_by}</li>
                  ))}
                </ul>
              ) : <p className="text-sm text-muted">Not yet verified.</p>}
            </Card>
            {can("health.view") && (
              <Card title="Mutuelle coverage" className="lg:col-span-3">
                <Table rows={health.data ?? []} empty="Never verified: status is unknown."
                       columns={[
                         { key: "p", header: "Period", render: (m) => m.coverage_period },
                         { key: "s", header: "Status", render: (m) => <Badge value={m.status} /> },
                         { key: "src", header: "Source", render: (m) => m.source },
                         { key: "ref", header: "Reference", render: (m) => m.reference || "—" },
                         { key: "why", header: "Note", render: (m) => m.explanation || "—" },
                         { key: "at", header: "Checked", render: (m) => fmtDate(m.verified_at, true) },
                       ]} />
              </Card>
            )}
          </div>

          <Modal open={dialog === "verify"} onClose={() => setDialog(null)} title="Record verification">
            <form onSubmit={submit(verify)} className="space-y-3">
              <ErrorBox error={verifyErr} />
              <Field label="Method"><Select name="method" options={[
                { value: "document_check", label: "Original ID document inspected" },
                { value: "in_person", label: "Confirmed in person" },
                { value: "authorised_registry", label: "Checked against an authorised registry" }]} /></Field>
              <Field label="Outcome"><Select name="outcome" options={[
                { value: "verified", label: "Verified" }, { value: "failed", label: "Did not match" }, { value: "inconclusive", label: "Inconclusive" }]} /></Field>
              <Field label="Reference"><Input name="reference" /></Field>
              <Button disabled={verifying}>Save</Button>
            </form>
          </Modal>
          <Modal open={dialog === "move"} onClose={() => setDialog(null)} title="Record a move">
            <form onSubmit={submit(move)} className="space-y-3">
              <ErrorBox error={moveErr} />
              <Field label="New village code"><Input name="village_code" required /></Field>
              <Field label="Reason"><Input name="reason" required /></Field>
              <Button disabled={moving}>Record move</Button>
            </form>
          </Modal>
          <Modal open={dialog === "correct"} onClose={() => setDialog(null)} title="Request a correction">
            <form onSubmit={submit(correct)} className="space-y-3">
              <ErrorBox error={correctErr} />
              <Field label="Field"><Select name="field_name" options={["given_name", "family_name", "other_names", "sex", "date_of_birth", "nationality"].map((f) => ({ value: f, label: label(f) }))} /></Field>
              <Field label="Correct value" hint="Dates as YYYY-MM-DD"><Input name="new_value" required /></Field>
              <Field label="Reason"><Textarea name="reason" required /></Field>
              <Field label="Evidence reference"><Input name="evidence_reference" /></Field>
              <Button disabled={correcting}>Submit for approval</Button>
            </form>
          </Modal>
          <Modal open={dialog === "mutuelle"} onClose={() => setDialog(null)} title="Check Mutuelle coverage">
            <form onSubmit={submit(checkMutuelle)} className="space-y-3">
              <ErrorBox error={mutErr} />
              <Alert tone="info">If no answer is available the result is recorded as <b>unknown</b>, never as unpaid.</Alert>
              <Field label="Coverage period"><Input name="coverage_period" defaultValue={currentPeriod()} pattern="\d{4}-\d{4}" required /></Field>
              <Field label="Method"><Select name="method" options={[
                { value: "integration", label: "Authorised integration" },
                { value: "manual_receipt", label: "I inspected the receipt or card" }]} /></Field>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="receipt_seen" /> Official receipt or card was presented</label>
              <Field label="Receipt / card number"><Input name="receipt_reference" /></Field>
              <Button disabled={checking}>Record</Button>
            </form>
          </Modal>
        </>
      )}
    </RequirePurpose>
  );
}
