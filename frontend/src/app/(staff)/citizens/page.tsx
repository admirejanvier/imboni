"use client";

import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Badge, Button, ErrorBox, Input, LinkButton, Loading, PageHeader, Table, fmtDate } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Citizen } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function CitizensPage() {
  const { purpose, can } = useSession();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const list = useApi<Page<Citizen>>(purpose ? "registry/citizens/" : null, { purpose, params: { search, page } });

  return (
    <>
      <PageHeader title="Citizens" subtitle="Residents in your administrative area. Every view is logged with its purpose."
                  actions={can("registry.manage") ? <LinkButton href="/citizens/new">Register resident</LinkButton> : null} />
      <RequirePurpose>
        <form className="mb-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(query); }}>
          <Input placeholder="Search by name or ID number" value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-md" />
          <Button type="submit" variant="secondary">Search</Button>
        </form>
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : (
          <>
            <Table rows={list.data?.results ?? []} rowHref={(c) => `/citizens/${c.id}`} empty="No residents match."
                   columns={[
                     { key: "name", header: "Name", render: (c) => <span className="font-medium">{c.full_name}</span> },
                     { key: "dob", header: "Born", render: (c) => fmtDate(c.date_of_birth) },
                     { key: "sex", header: "Sex", render: (c) => c.sex },
                     { key: "village", header: "Village", render: (c) => c.village.name },
                     { key: "id", header: "ID", render: (c) => <span className="font-mono text-xs">{c.identifiers[0]?.value ?? "—"}</span> },
                     { key: "ver", header: "Verification", render: (c) => <Badge value={c.verification_status} /> },
                   ]} />
            {list.data && list.data.count > 50 && (
              <div className="mt-3 flex items-center gap-3 text-sm">
                <Button variant="secondary" disabled={!list.data.previous} onClick={() => setPage(page - 1)}>Previous</Button>
                <span className="text-muted">Page {page} of {Math.ceil(list.data.count / 50)} · {list.data.count} residents</span>
                <Button variant="secondary" disabled={!list.data.next} onClick={() => setPage(page + 1)}>Next</Button>
              </div>
            )}
          </>
        )}
      </RequirePurpose>
    </>
  );
}
