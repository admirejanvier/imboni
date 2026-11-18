"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Timeline } from "@/components/timeline";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Table, Textarea, fmtDate, label, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { ServiceRequest } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function RequestDetail() {
  const { id } = useParams<{ id: string }>();
  const { purpose } = useSession();
  const r = useApi<ServiceRequest>(purpose ? `services/requests/${id}/` : null, { purpose });
  const [comment, setComment] = useState("");
  const [institution, setInstitution] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const [act, acting, actErr] = useAction(async (action: "approve" | "reject" | "refer") => {
    const res = await api<ServiceRequest>(`services/requests/${id}/act/`, { body: { action, comment, institution } });
    setNotice(res.status === "in_progress" ? `Approved at this step. Next: ${res.current_step?.name}.` : `Request ${res.status}.`);
    setComment("");
  }, () => r.reload());
  const [upload, uploading, uploadErr] = useAction(async (f: FormData) => {
    await api(`services/requests/${id}/documents/`, { form: f });
    setNotice("Document uploaded.");
  }, () => r.reload());

  const d = r.data;
  return (
    <RequirePurpose suggested="service_delivery">
      <ErrorBox error={r.error} />
      {!d ? <Loading /> : (
        <>
          <PageHeader title={d.service_name}
                      subtitle={<><span className="font-mono">{d.reference}</span> · {d.applicant.full_name} · {d.village.name} · <Badge value={d.status} /></>} />
          {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <Card title="Details">
                <dl className="grid gap-3 text-sm md:grid-cols-2">
                  {Object.entries(d.form_data).map(([k, v]) => (
                    <div key={k}><dt className="text-muted">{label(k)}</dt><dd className="font-medium">{v}</dd></div>
                  ))}
                  <div><dt className="text-muted">Channel</dt><dd>{label(d.channel)}</dd></div>
                  <div><dt className="text-muted">Submitted</dt><dd>{fmtDate(d.created_at, true)}</dd></div>
                </dl>
                {d.decision_note && <p className="mt-3 text-sm"><span className="text-muted">Decision note:</span> {d.decision_note}</p>}
              </Card>

              {d.can_act && d.current_step && (
                <Card title={`Your decision: ${d.current_step.name}`}>
                  <ErrorBox error={actErr} />
                  <div className="space-y-3">
                    <Field label="Comment" hint="Required to reject or refer">
                      <Textarea value={comment} onChange={(e) => setComment(e.target.value)} />
                    </Field>
                    {d.current_step.can_refer && (
                      <Field label="Institution (for referral)" hint="Leave empty to use the service's competent institution">
                        <Input value={institution} onChange={(e) => setInstitution(e.target.value)} />
                      </Field>
                    )}
                    <div className="flex flex-wrap gap-2">
                      <Button disabled={acting} onClick={() => act("approve")}>Approve</Button>
                      <Button disabled={acting} variant="danger" onClick={() => act("reject")}>Reject</Button>
                      {d.current_step.can_refer && <Button disabled={acting} variant="secondary" onClick={() => act("refer")}>Refer</Button>}
                    </div>
                  </div>
                </Card>
              )}
              {d.status === "submitted" || d.status === "in_progress" ? (
                !d.can_act && <Alert tone="info">This step ({d.current_step?.name}) is decided at {d.current_step?.handling_level} level by the officer responsible for the applicant&apos;s area.</Alert>
              ) : null}

              <Card title="Documents">
                <Table rows={d.documents ?? []} empty="No documents yet." columns={[
                  { key: "n", header: "File", render: (x) => <a className="text-primary underline" href={`/api/v1/services/documents/${x.id}/download/`}
                                                                onClick={(e) => { e.preventDefault(); downloadWithPurpose(x.id, x.original_name, purpose); }}>{x.original_name}</a> },
                  { key: "t", header: "Type", render: (x) => x.content_type },
                  { key: "s", header: "Size", render: (x) => `${Math.ceil(x.size / 1024)} KB` },
                  { key: "r", header: "Review", render: (x) => x.latest_review ? <Badge value={x.latest_review.outcome} /> : "—" },
                ]} />
                <form className="mt-3 flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); upload(new FormData(e.currentTarget)); e.currentTarget.reset(); }}>
                  <ErrorBox error={uploadErr} />
                  <input type="file" name="file" required accept="application/pdf,image/png,image/jpeg" className="text-sm" />
                  <Button variant="secondary" disabled={uploading}>Upload</Button>
                  <span className="text-xs text-muted">PDF, PNG or JPEG, up to 5 MB</span>
                </form>
              </Card>

              {!!d.referrals?.length && (
                <Card title="Referrals">
                  <Table rows={d.referrals} columns={[
                    { key: "i", header: "Institution", render: (x) => x.institution },
                    { key: "s", header: "Status", render: (x) => <Badge value={x.status} /> },
                    { key: "r", header: "Reason", render: (x) => x.reason ?? "" },
                  ]} />
                </Card>
              )}
            </div>
            <Card title="History">
              <Timeline items={(d.history ?? []).map((h) => ({
                title: h.action, detail: [h.step, h.comment].filter(Boolean).join(": "), who: h.actor, at: h.created_at }))} />
            </Card>
          </div>
        </>
      )}
    </RequirePurpose>
  );
}

/** Document downloads are personal-data reads, so they carry the declared purpose header. */
async function downloadWithPurpose(id: string, name: string, purpose: string | null) {
  const res = await fetch(`/api/v1/services/documents/${id}/download/`, {
    credentials: "same-origin", headers: purpose ? { "X-Imboni-Purpose": purpose } : {},
  });
  if (!res.ok) { alert("The document could not be downloaded."); return; }
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}
