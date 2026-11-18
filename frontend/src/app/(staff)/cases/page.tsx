"use client";

import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Badge, ErrorBox, LinkButton, Loading, PageHeader, Select, Table, fmtDate, label } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { CASE_TYPES, type Case } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function CasesPage() {
  const { purpose, can } = useSession();
  const [status, setStatus] = useState("open");
  const [type, setType] = useState("");
  const list = useApi<Page<Case>>(purpose ? "cases/" : null, {
    purpose, params: { open: status === "open" ? true : undefined, status: status === "open" || status === "all" ? undefined : status, case_type: type },
  });

  return (
    <>
      <PageHeader title="Cases & complaints" subtitle="Handled at the lowest level able to resolve them; escalated only when needed."
                  actions={can("cases.manage") ? <LinkButton href="/cases/new">Open a case</LinkButton> : null} />
      <RequirePurpose suggested="case_management">
        <div className="mb-4 flex flex-wrap gap-2">
          <Select className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)} options={[
            { value: "open", label: "Open" }, { value: "resolved", label: "Resolved" }, { value: "closed", label: "Closed" },
            { value: "rejected", label: "Rejected" }, { value: "all", label: "All" }]} />
          <Select className="!w-auto" value={type} onChange={(e) => setType(e.target.value)} placeholder="All types" options={CASE_TYPES} />
        </div>
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : (
          <Table rows={list.data?.results ?? []} rowHref={(c) => `/cases/${c.id}`} empty="No cases."
                 columns={[
                   { key: "ref", header: "Reference", render: (c) => <span className="font-mono text-xs">{c.reference}</span> },
                   { key: "t", header: "Title", render: (c) => <span className="font-medium">{c.title}</span> },
                   { key: "ty", header: "Type", render: (c) => label(c.case_type) },
                   { key: "lvl", header: "At level", render: (c) => label(c.current_level) },
                   { key: "p", header: "Priority", render: (c) => <Badge value={c.priority} /> },
                   { key: "s", header: "Status", render: (c) => <Badge value={c.status} /> },
                   { key: "v", header: "Village", render: (c) => c.village.name },
                   { key: "at", header: "Opened", render: (c) => fmtDate(c.created_at) },
                 ]} />
        )}
      </RequirePurpose>
    </>
  );
}
