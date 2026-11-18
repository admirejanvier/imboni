"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert, Button, Card, Field, Input, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Citizen } from "@/lib/types";

export default function NewCitizenPage() {
  const { primary } = useSession();
  const router = useRouter();
  const [form, setForm] = useState({
    village_code: primary?.level === "village" ? primary.scope.code ?? "" : "",
    given_name: "", family_name: "", other_names: "", sex: "unknown", date_of_birth: "", national_id: "", phone: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [dupes, setDupes] = useState<{ id: string; count: number } | null>(null);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await api<Citizen & { possible_duplicates: string[] }>("registry/citizens/", {
        body: {
          village_code: form.village_code, given_name: form.given_name, family_name: form.family_name,
          other_names: form.other_names, sex: form.sex, date_of_birth: form.date_of_birth || null,
          identifiers: form.national_id ? [{ id_type: "national_id", value: form.national_id }] : [],
          contacts: form.phone ? [{ kind: "phone", value: form.phone }] : [],
        },
      });
      if (res.possible_duplicates.length) setDupes({ id: res.id, count: res.possible_duplicates.length });
      else router.push(`/citizens/${res.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader title="Register a resident" subtitle="Use synthetic data only while Imboni is a prototype." />
      {dupes && (
        <div className="mb-4">
          <Alert tone="warn">
            Registered, but {dupes.count} possible duplicate record(s) were flagged for review by the sector.{" "}
            <a className="font-medium underline" href={`/citizens/${dupes.id}`}>Open the new record</a>
          </Alert>
        </div>
      )}
      <Card>
        {error && <div className="mb-4"><Alert tone="error">{error}</Alert></div>}
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-2">
          <Field label="Village code"><Input required value={form.village_code} onChange={set("village_code")} /></Field>
          <Field label="Sex">
            <Select value={form.sex} onChange={set("sex")} options={[
              { value: "female", label: "Female" }, { value: "male", label: "Male" }, { value: "unknown", label: "Not recorded" }]} />
          </Field>
          <Field label="Given name"><Input required value={form.given_name} onChange={set("given_name")} /></Field>
          <Field label="Family name"><Input required value={form.family_name} onChange={set("family_name")} /></Field>
          <Field label="Other names"><Input value={form.other_names} onChange={set("other_names")} /></Field>
          <Field label="Date of birth"><Input type="date" value={form.date_of_birth} onChange={set("date_of_birth")} /></Field>
          <Field label="National ID number" hint="16 digits, optional">
            <Input inputMode="numeric" pattern="\d{16}" value={form.national_id} onChange={set("national_id")} />
          </Field>
          <Field label="Mobile phone" hint="optional"><Input value={form.phone} onChange={set("phone")} /></Field>
          <div className="md:col-span-2"><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Register"}</Button></div>
        </form>
      </Card>
    </>
  );
}
