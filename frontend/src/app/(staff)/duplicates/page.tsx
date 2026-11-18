"use client";

import Link from "next/link";
import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Alert, Button, Card, ErrorBox, Loading, PageHeader, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Brief = { id: string; full_name: string; date_of_birth: string | null; village: Unit; status: string };
type Candidate = { id: string; citizen_a: Brief; citizen_b: Brief; score: string; reasons: string[] };

export default function DuplicatesPage() {
  const { purpose } = useSession();
  const list = useApi<Page<Candidate>>(purpose ? "registry/duplicates/" : null, { purpose });
  const [notice, setNotice] = useState<string | null>(null);
  const [resolve, pending, err] = useAction(async (id: string, is_duplicate: boolean, keep?: string) => {
    await api(`registry/duplicates/${id}/resolve/`, { body: { is_duplicate, keep: keep ?? null } });
    setNotice(is_duplicate ? "Records merged. The other record now points to the kept one." : "Marked as different people.");
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Possible duplicate records" subtitle="Flagged automatically at registration. Merging moves identifiers and contacts to the record you keep." />
      <RequirePurpose suggested="duplicate_resolution">
        {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
        <ErrorBox error={list.error ?? err} />
        {list.loading ? <Loading /> : !list.data?.results.length ? <p className="text-sm text-muted">No open candidates.</p> : (
          <div className="space-y-4">
            {list.data.results.map((c) => (
              <Card key={c.id} title={`Match score ${Math.round(Number(c.score) * 100)}%`}>
                <p className="mb-3 text-sm text-muted">{c.reasons.join(" · ")}</p>
                <div className="grid gap-3 md:grid-cols-2">
                  {[c.citizen_a, c.citizen_b].map((p) => (
                    <div key={p.id} className="rounded-lg border border-border p-3 text-sm">
                      <Link href={`/citizens/${p.id}`} className="font-medium text-primary underline">{p.full_name}</Link>
                      <div className="text-muted">Born {fmtDate(p.date_of_birth)} · {p.village.name}</div>
                      <Button className="mt-2" disabled={pending} onClick={() => resolve(c.id, true, p.id)}>Keep this record</Button>
                    </div>
                  ))}
                </div>
                <Button className="mt-3" variant="secondary" disabled={pending} onClick={() => resolve(c.id, false)}>Not the same person</Button>
              </Card>
            ))}
          </div>
        )}
      </RequirePurpose>
    </>
  );
}
