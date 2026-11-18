"use client";

import { useState } from "react";

import { Alert, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, label, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type School = { id: string; code: string; name: string; level: string; village: Unit; is_active: boolean };
const LEVELS = ["nursery", "primary", "secondary", "tvet", "higher"];

export default function SchoolsPage() {
  const { can } = useSession();
  const list = useApi<Page<School>>("education/schools/");
  const [notice, setNotice] = useState<string | null>(null);
  const [create, pending, err] = useAction(async (f: FormData) => {
    await api("education/schools/", { body: Object.fromEntries(f) });
    setNotice("School registered.");
  }, () => list.reload());

  return (
    <>
      <PageHeader title="Schools" subtitle="Schools in your area, used for enrolment verification and education support requests." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <ErrorBox error={list.error} />
          {list.loading ? <Loading /> : (
            <Table rows={list.data?.results ?? []} empty="No schools registered." columns={[
              { key: "n", header: "Name", render: (s) => <span className="font-medium">{s.name}</span> },
              { key: "c", header: "Code", render: (s) => <span className="font-mono text-xs">{s.code}</span> },
              { key: "l", header: "Level", render: (s) => label(s.level) },
              { key: "v", header: "Village", render: (s) => s.village.name },
            ]} />
          )}
        </div>
        {can("education.verify") && (
          <Card title="Register a school">
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create(new FormData(e.currentTarget)); }}>
              <ErrorBox error={err} />
              <Field label="Name"><Input name="name" required /></Field>
              <Field label="Code"><Input name="code" required /></Field>
              <Field label="Level"><Select name="level" options={LEVELS.map((l) => ({ value: l, label: label(l) }))} /></Field>
              <Field label="Village code"><Input name="village_code" required /></Field>
              <Button disabled={pending}>Register</Button>
            </form>
          </Card>
        )}
      </div>
    </>
  );
}
