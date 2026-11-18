"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Timeline } from "@/components/timeline";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Textarea, fmtDate, label, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Case } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function CaseDetail() {
  const { id } = useParams<{ id: string }>();
  const { purpose } = useSession();
  const c = useApi<Case>(purpose ? `cases/${id}/` : null, { purpose });
  const [text, setText] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [assignee, setAssignee] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const [run, pending, err] = useAction(async (action: string) => {
    const body: Record<string, unknown> = {
      notes: { body: text, is_internal: !isPublic }, escalate: { reason: text }, resolve: { resolution: text },
      reject: { reason: text }, close: {}, assign: { username: assignee },
    }[action] as Record<string, unknown>;
    await api(`cases/${id}/${action}/`, { body });
    setNotice({ notes: "Note added.", escalate: "Escalated to the next level.", resolve: "Case resolved.", reject: "Case rejected.",
                close: "Case closed.", assign: `Assigned to ${assignee}.` }[action] ?? "Done.");
    setText("");
  }, () => c.reload());

  const d = c.data;
  const open = d && (d.status === "open" || d.status === "in_progress");
  return (
    <RequirePurpose suggested="case_management">
      <ErrorBox error={c.error} />
      {!d ? <Loading /> : (
        <>
          <PageHeader title={d.title}
                      subtitle={<><span className="font-mono">{d.reference}</span> · {label(d.case_type)} · {d.village.name} · at {d.current_level} level · <Badge value={d.status} /> <Badge value={d.priority} /></>} />
          {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
          {d.is_sensitive && <div className="mb-4"><Alert tone="warn">Sensitive case: visible only to officers with sensitive-case access.</Alert></div>}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <Card title="Description">
                <p className="whitespace-pre-wrap text-sm">{d.description}</p>
                <div className="mt-3 text-sm text-muted">
                  Reporter: {d.reporter?.full_name ?? "—"} · Assigned to: {d.assigned_to ?? "nobody"} · Opened {fmtDate(d.created_at, true)}
                </div>
                {d.resolution && <p className="mt-3 text-sm"><span className="text-muted">Resolution:</span> {d.resolution}</p>}
              </Card>
              {d.can_act ? (
                <Card title="Act on this case">
                  <ErrorBox error={err} />
                  <div className="space-y-3">
                    <Field label="Note / reason / resolution"><Textarea value={text} onChange={(e) => setText(e.target.value)} /></Field>
                    <label className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} />
                      Share this note with the reporter (otherwise internal)
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" disabled={pending || !text} onClick={() => run("notes")}>Add note</Button>
                      {open && <Button variant="secondary" disabled={pending || !text} onClick={() => run("escalate")}>Escalate</Button>}
                      {open && <Button disabled={pending || !text} onClick={() => run("resolve")}>Resolve</Button>}
                      {open && <Button variant="danger" disabled={pending || !text} onClick={() => run("reject")}>Reject</Button>}
                      {d.status === "resolved" && <Button variant="secondary" disabled={pending} onClick={() => run("close")}>Close</Button>}
                    </div>
                    {open && (
                      <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
                        <Field label="Assign to (username)"><Input value={assignee} onChange={(e) => setAssignee(e.target.value)} /></Field>
                        <Button variant="secondary" disabled={pending || !assignee} onClick={() => run("assign")}>Assign</Button>
                      </div>
                    )}
                  </div>
                </Card>
              ) : open && (
                <Alert tone="info">This case is handled at {d.current_level} level. You can follow it, but only officers at that level or above can act.</Alert>
              )}
              <Card title="Notes">
                {d.notes?.length ? (
                  <ul className="space-y-3">
                    {d.notes.map((n) => (
                      <li key={n.id} className="rounded-lg border border-border p-3 text-sm">
                        <div className="mb-1 flex items-center gap-2 text-xs text-muted">
                          <span>{n.author}</span><span>{fmtDate(n.created_at, true)}</span>
                          <Badge value={n.is_internal ? "pending" : "sent"} label={n.is_internal ? "internal" : "shared with reporter"} />
                        </div>
                        <p className="whitespace-pre-wrap">{n.body}</p>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-muted">No notes.</p>}
              </Card>
            </div>
            <Card title="History">
              <Timeline items={(d.events ?? []).map((e) => ({
                title: e.kind, detail: [e.from_value && `${e.from_value} → ${e.to_value}`, !e.from_value && e.to_value, e.comment].filter(Boolean).join(" · "),
                who: e.actor, at: e.created_at }))} />
            </Card>
          </div>
        </>
      )}
    </RequirePurpose>
  );
}
