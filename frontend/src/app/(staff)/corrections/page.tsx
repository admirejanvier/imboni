"use client";

import Link from "next/link";
import { useState } from "react";

import { Alert, Badge, Button, ErrorBox, Loading, PageHeader, Table, fmtDate, label, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/useApi";

type Correction = { id: string; citizen: string; field_name: string; old_value: string; new_value: string; reason: string;
  evidence_reference: string; status: string; requested_by: string; created_at: string };

export default function CorrectionsPage() {
  const { me } = useSession();
  const list = useApi<Page<Correction>>("registry/corrections/", { params: { status: "pending" } });
  const [notice, setNotice] = useState<string | null>(null);
  const [review, pending, err] = useAction(async (id: string, approve: boolean) => {
    await api(`registry/corrections/${id}/review/`, { body: { approve } });
    setNotice(approve ? "Correction approved and applied." : "Correction rejected.");
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Record corrections" subtitle="A correction must be approved by someone other than the person who requested it." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <ErrorBox error={list.error ?? err} />
      {list.loading ? <Loading /> : (
        <Table rows={list.data?.results ?? []} empty="No corrections waiting for review."
               columns={[
                 { key: "c", header: "Resident", render: (c) => <Link className="text-primary underline" href={`/citizens/${c.citizen}`}>Open record</Link> },
                 { key: "f", header: "Field", render: (c) => label(c.field_name) },
                 { key: "o", header: "Change", render: (c) => <><s className="text-muted">{c.old_value || "—"}</s> → <b>{c.new_value}</b></> },
                 { key: "r", header: "Reason", render: (c) => <>{c.reason}{c.evidence_reference && <div className="text-xs text-muted">Evidence: {c.evidence_reference}</div>}</> },
                 { key: "by", header: "Requested", render: (c) => <>{c.requested_by}<div className="text-xs text-muted">{fmtDate(c.created_at)}</div></> },
                 { key: "a", header: "", render: (c) => c.requested_by === me?.username ? <Badge value="pending" label="yours: needs another reviewer" /> : (
                   <div className="flex gap-2">
                     <Button disabled={pending} onClick={() => review(c.id, true)}>Approve</Button>
                     <Button disabled={pending} variant="secondary" onClick={() => review(c.id, false)}>Reject</Button>
                   </div>) },
               ]} />
      )}
    </>
  );
}
