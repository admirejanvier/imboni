"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthFrame } from "@/components/auth-frame";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api } from "@/lib/api";

const EMPTY = { username: "", password: "", phone: "", national_id: "", given_name: "", family_name: "", date_of_birth: "", village_code: "" };

export default function RegisterPage() {
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await api<{ detail: string }>("portal/register/", { body: form });
      setDone(res.detail);
      setForm(EMPTY);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <AuthFrame title="Account created">
        <Alert tone="success">{done}</Alert>
        <p className="mt-4 text-sm text-muted">
          Until an officer confirms your identity you can sign in, but you will not see any personal records.
        </p>
        <Link href="/login" className="mt-4 inline-block text-sm font-medium text-primary underline">Go to sign in</Link>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame title="Create a resident account"
               subtitle="Your account is linked to your record only after a local officer checks your ID in person.">
      {error && <div className="mb-4"><Alert tone="error">{error}</Alert></div>}
      <form onSubmit={submit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Given name"><Input required value={form.given_name} onChange={set("given_name")} /></Field>
        <Field label="Family name"><Input required value={form.family_name} onChange={set("family_name")} /></Field>
        <Field label="National ID number" hint="16 digits">
          <Input required inputMode="numeric" pattern="\d{16}" value={form.national_id} onChange={set("national_id")} />
        </Field>
        <Field label="Date of birth"><Input required type="date" value={form.date_of_birth} onChange={set("date_of_birth")} /></Field>
        <Field label="Mobile phone" hint="e.g. 0788123456"><Input required value={form.phone} onChange={set("phone")} /></Field>
        <Field label="Village code" hint="Ask your village leader"><Input required value={form.village_code} onChange={set("village_code")} /></Field>
        <Field label="Username"><Input required autoComplete="username" value={form.username} onChange={set("username")} /></Field>
        <Field label="Password" hint="At least 12 characters">
          <Input required type="password" minLength={12} autoComplete="new-password" value={form.password} onChange={set("password")} />
        </Field>
        <div className="sm:col-span-2">
          <Button type="submit" className="w-full" disabled={pending}>{pending ? "Creating…" : "Create account"}</Button>
        </div>
      </form>
    </AuthFrame>
  );
}
