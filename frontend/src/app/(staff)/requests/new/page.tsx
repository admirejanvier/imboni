"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ServiceForm } from "@/components/service-form";
import { Alert, Button, Card, Field, Input, PageHeader } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import type { ServiceRequest, ServiceType } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function NewRequestPage() {
  const router = useRouter();
  const types = useApi<Page<ServiceType>>("services/types/");
  const [code, setCode] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [applicant, setApplicant] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const all = types.data?.results ?? [];
  const selected = all.find((t) => t.code === code) ?? null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const r = await api<ServiceRequest>("services/requests/", { body: { service_type: code, applicant: applicant.trim(), form_data: values } });
      router.push(`/requests/${r.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader title="New service request" subtitle="Submit on behalf of a resident who came to the office." />
      <Card>
        {error && <div className="mb-4"><Alert tone="error">{error}</Alert></div>}
        <form onSubmit={submit} className="max-w-xl space-y-4">
          <Field label="Resident ID" hint="Open the resident's record; the ID is the last part of its address">
            <Input required value={applicant} onChange={(e) => setApplicant(e.target.value)} />
          </Field>
          <ServiceForm types={all} selected={selected} onSelect={(c) => { setCode(c); setValues({}); }} values={values} onChange={setValues} />
          <Button disabled={pending || !selected}>{pending ? "Submitting…" : "Submit request"}</Button>
        </form>
      </Card>
    </>
  );
}
