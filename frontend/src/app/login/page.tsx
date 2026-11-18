"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthFrame } from "@/components/auth-frame";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";

/** Only same-site relative paths are accepted as a post-login destination. */
function safeNext(): string | null {
  const next = new URLSearchParams(window.location.search).get("next");
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : null;
}

function go(me: Me) {
  window.location.href = safeNext() ?? (me.account_type === "citizen" ? "/portal" : "/dashboard");
}

export default function LoginPage() {
  const [step, setStep] = useState<"password" | "code">("password");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submitPassword(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await api<Me | { mfa_required: true }>("auth/login/", { body: { username, password } });
      setPassword("");
      if ("mfa_required" in res) setStep("code");
      else go(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  async function submitCode(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      go(await api<Me>("auth/mfa/verify/", { body: { code } }));
    } catch (err) {
      setError((err as Error).message);
      setCode("");
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthFrame title={step === "password" ? "Sign in" : "Two-step verification"}
               subtitle={step === "password" ? "Staff and citizens use the same sign-in." :
                 "Enter the 6-digit code from your authenticator app, or one of your recovery codes."}>
      {error && <div className="mb-4"><Alert tone="error">{error}</Alert></div>}
      {step === "password" ? (
        <form onSubmit={submitPassword} className="space-y-4">
          <Field label="Username">
            <Input autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} autoFocus />
          </Field>
          <Field label="Password">
            <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Button type="submit" className="w-full" disabled={pending}>{pending ? "Signing in…" : "Sign in"}</Button>
          <p className="text-center text-sm text-muted">
            Resident without an account? <Link href="/register" className="font-medium text-primary underline">Create one</Link>
          </p>
        </form>
      ) : (
        <form onSubmit={submitCode} className="space-y-4">
          <Field label="Verification code">
            <Input inputMode="numeric" autoComplete="one-time-code" required value={code}
                   onChange={(e) => setCode(e.target.value)} autoFocus className="tracking-widest" />
          </Field>
          <Button type="submit" className="w-full" disabled={pending}>{pending ? "Checking…" : "Verify"}</Button>
          <button type="button" className="w-full text-sm text-muted underline" onClick={() => { setStep("password"); setError(null); }}>
            Start again
          </button>
        </form>
      )}
    </AuthFrame>
  );
}
