"use client";

import { useState } from "react";

import { Modal } from "@/components/modal";
import { Alert, Button, ErrorBox, Field, Input, Loading, PageHeader, Table, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type LinkRequest = { id: string; username: string; claimed_given_name: string; claimed_family_name: string;
  claimed_date_of_birth: string; claimed_national_id: string; village: Unit; created_at: string };

export default function LinkRequestsPage() {
  const list = useApi<Page<LinkRequest>>("portal/link-requests/");
  const [current, setCurrent] = useState<LinkRequest | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [review, pending, err] = useAction(async (approve: boolean, f?: FormData) => {
    await api(`portal/link-requests/${current?.id}/review/`, { body: approve ? {
      approve: true, citizen: f?.get("citizen"), identity_confirmed_in_person: f?.get("confirmed") === "on", note: f?.get("note") ?? "",
    } : { approve: false, note: "Identity could not be confirmed" } });
    setNotice(approve ? "Account linked." : "Request rejected.");
    setCurrent(null);
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Resident account links" subtitle="Link a self-registered account to the resident's record only after checking their ID in person." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <ErrorBox error={list.error} />
      {list.loading ? <Loading /> : (
        <Table rows={list.data?.results ?? []} empty="No pending requests."
               columns={[
                 { key: "n", header: "Claimed name", render: (r) => `${r.claimed_given_name} ${r.claimed_family_name}` },
                 { key: "d", header: "Born", render: (r) => fmtDate(r.claimed_date_of_birth) },
                 { key: "id", header: "National ID", render: (r) => <span className="font-mono text-xs">{r.claimed_national_id}</span> },
                 { key: "v", header: "Village", render: (r) => r.village.name },
                 { key: "u", header: "Account", render: (r) => r.username },
                 { key: "a", header: "", render: (r) => <Button variant="secondary" onClick={() => setCurrent(r)}>Review</Button> },
               ]} />
      )}
      <Modal open={!!current} onClose={() => setCurrent(null)} title="Confirm identity and link">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); review(true, new FormData(e.currentTarget)); }}>
          <ErrorBox error={err} />
          <p className="text-sm">The person must be in front of you with their ID card. The record&apos;s national ID must match the claim.</p>
          <Field label="Resident record ID" hint="Find the resident under Citizens and copy the ID from the address bar"><Input name="citizen" required /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="confirmed" required /> I checked the original ID in person</label>
          <Field label="Note"><Input name="note" /></Field>
          <div className="flex gap-2">
            <Button disabled={pending}>Link account</Button>
            <Button type="button" variant="danger" disabled={pending} onClick={() => review(false)}>Reject</Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
