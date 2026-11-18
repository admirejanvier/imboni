"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert, Button, Card, Field, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { CASE_TYPES, type Case } from "@/lib/types";

export default function NewCasePage() {
  const { primary } = useSession();
  const router = useRouter();
  const [form, setForm] = useState({
    village_code: primary?.level === "village" ? primary.scope.code ?? "" : "",
    case_type: "complaint", title: "", description: "", priority: "normal", reporter: "", parcel_reference: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const c = await api<Case>("cases/", { body: { ...form, reporter: form.reporter.trim() || null } });
      router.push(`/cases/${c.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader title="Open a case" />
      <Card>
        {error && <div className="mb-4"><Alert tone="error">{error}</Alert></div>}
        <form onSubmit={submit} className="grid max-w-2xl gap-4 md:grid-cols-2">
          <Field label="Village code"><Input required value={form.village_code} onChange={set("village_code")} /></Field>
          <Field label="Type"><Select value={form.case_type} onChange={set("case_type")} options={CASE_TYPES} /></Field>
          <div className="md:col-span-2"><Field label="Title"><Input required value={form.title} onChange={set("title")} /></Field></div>
          <div className="md:col-span-2"><Field label="Description"><Textarea required value={form.description} onChange={set("description")} /></Field></div>
          <Field label="Priority"><Select value={form.priority} onChange={set("priority")} options={["low", "normal", "high", "urgent"].map((p) => ({ value: p, label: p }))} /></Field>
          <Field label="Reporter (resident ID)" hint="optional"><Input value={form.reporter} onChange={set("reporter")} /></Field>
          {form.case_type === "land_dispute" && <Field label="Parcel UPI (as stated)"><Input value={form.parcel_reference} onChange={set("parcel_reference")} /></Field>}
          <div className="md:col-span-2"><Button disabled={pending}>{pending ? "Opening…" : "Open case"}</Button></div>
        </form>
      </Card>
    </>
  );
}
