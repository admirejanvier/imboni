"use client";

import { useParams } from "next/navigation";

import { Timeline } from "@/components/timeline";
import { Alert, Badge, Button, Card, ErrorBox, Loading, PageHeader, label, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import type { ServiceRequest } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function PortalRequestDetail() {
  const { id } = useParams<{ id: string }>();
  const r = useApi<ServiceRequest>(`portal/requests/${id}/`);
  const [cancel, cancelling, cancelErr] = useAction(() => api(`portal/requests/${id}/cancel/`, { body: { reason: "Cancelled by applicant" } }), () => r.reload());
  const [upload, uploading, uploadErr] = useAction((f: FormData) => api(`portal/requests/${id}/documents/`, { form: f }), () => r.reload());
  const d = r.data;

  return (
    <>
      <ErrorBox error={r.error} />
      {!d ? <Loading /> : (
        <>
          <PageHeader title={d.service_name} subtitle={<><span className="font-mono">{d.reference}</span> · <Badge value={d.status} /></>} />
          {d.status === "referred" && (
            <Alert tone="info">Your request was verified locally and forwarded to {d.referrals?.[0]?.institution}, which issues the final document.</Alert>
          )}
          {d.decision_note && <Alert tone={d.status === "rejected" ? "error" : "info"}>{d.decision_note}</Alert>}
          <div className="grid gap-4 md:grid-cols-2">
            <Card title="Progress">
              <Timeline items={(d.history ?? []).map((h) => ({ title: h.action === "submit" ? "submitted" : h.action, detail: h.comment || label(h.to_status), at: h.created_at }))} />
              {d.current_step && <p className="mt-3 text-sm text-muted">Now with the {d.current_step.handling_level} office: {d.current_step.name}.</p>}
            </Card>
            <Card title="Documents">
              {d.documents?.length ? <ul className="space-y-1 text-sm">{d.documents.map((x) => <li key={x.id}>{x.original_name}</li>)}</ul>
                : <p className="text-sm text-muted">No documents uploaded.</p>}
              {(d.status === "submitted" || d.status === "in_progress") && (
                <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); upload(new FormData(e.currentTarget)); e.currentTarget.reset(); }}>
                  <ErrorBox error={uploadErr} />
                  <input type="file" name="file" required accept="application/pdf,image/png,image/jpeg" className="block text-sm" />
                  <Button variant="secondary" disabled={uploading}>Upload</Button>
                </form>
              )}
            </Card>
          </div>
          {(d.status === "submitted" || d.status === "in_progress") && (
            <div>
              <ErrorBox error={cancelErr} />
              <Button variant="ghost" disabled={cancelling} onClick={() => { if (confirm("Cancel this request?")) cancel(); }}>Cancel request</Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
