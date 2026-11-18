"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, fmtDate, label, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Household } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const RELATIONSHIPS = ["spouse", "child", "parent", "sibling", "grandchild", "other_relative", "non_relative"];

export default function HouseholdDetail() {
  const { id } = useParams<{ id: string }>();
  const { purpose, can } = useSession();
  const hh = useApi<Household>(purpose ? `registry/households/${id}/` : null, { purpose });
  const coverage = useApi<{ members: { full_name: string; relationship: string; status: string; source: string }[] }>(
    purpose && can("health.view") ? `health/mutuelle/households/${id}/` : null,
    { purpose, params: { period: `${new Date().getFullYear() - (new Date().getMonth() >= 6 ? 0 : 1)}-${new Date().getFullYear() + (new Date().getMonth() >= 6 ? 1 : 0)}` } });
  const [notice, setNotice] = useState<string | null>(null);
  const after = (msg: string) => () => { setNotice(msg); hh.reload(); };
  const [add, adding, addErr] = useAction(async (f: FormData) => {
    await api(`registry/households/${id}/members/`, { body: Object.fromEntries(f) });
  }, after("Member added."));

  return (
    <RequirePurpose suggested="household_management">
      <ErrorBox error={hh.error} />
      {!hh.data ? <Loading /> : (
        <>
          <PageHeader title={`Household ${hh.data.code}`} subtitle={<>{hh.data.village.name} · <Badge value={hh.data.status} /></>} />
          {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title={`Members (${hh.data.member_count})`} className="lg:col-span-2">
              <Table rows={hh.data.members} columns={[
                { key: "n", header: "Name", render: (m) => <Link className="font-medium text-primary underline" href={`/citizens/${m.citizen.id}`}>{m.citizen.full_name}</Link> },
                { key: "r", header: "Relationship", render: (m) => label(m.relationship) },
                { key: "dob", header: "Born", render: (m) => fmtDate(m.citizen.date_of_birth) },
                { key: "since", header: "Member since", render: (m) => fmtDate(m.start_date) },
              ]} />
            </Card>
            {can("registry.manage") && hh.data.status === "active" && (
              <Card title="Add a member">
                <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); add(new FormData(e.currentTarget)); }}>
                  <ErrorBox error={addErr} />
                  <Field label="Resident ID" hint="Open the resident's record and copy the ID from the address bar"><Input name="citizen" required /></Field>
                  <Field label="Relationship to head"><Select name="relationship" options={RELATIONSHIPS.map((r) => ({ value: r, label: label(r) }))} /></Field>
                  <Button disabled={adding}>Add member</Button>
                </form>
              </Card>
            )}
            {coverage.data && (
              <Card title="Mutuelle coverage (current period)" className="lg:col-span-3">
                <Table rows={coverage.data.members} columns={[
                  { key: "n", header: "Member", render: (m) => m.full_name },
                  { key: "r", header: "Relationship", render: (m) => label(m.relationship) },
                  { key: "s", header: "Status", render: (m) => <Badge value={m.status} /> },
                  { key: "src", header: "Source", render: (m) => m.source },
                ]} />
              </Card>
            )}
          </div>
        </>
      )}
    </RequirePurpose>
  );
}
