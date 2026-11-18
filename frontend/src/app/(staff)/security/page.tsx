"use client";

import QRCode from "qrcode";
import { useState } from "react";

import { Alert, Button, Card, ErrorBox, Field, Input, PageHeader, useAction } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function SecurityPage() {
  const { me, refresh } = useSession();
  const [setup, setSetup] = useState<{ secret: string; qr: string } | null>(null);
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState<string[] | null>(null);

  const [start, starting, startErr] = useAction(async () => {
    const res = await api<{ secret: string; otpauth_uri: string }>("auth/mfa/setup/", { method: "POST" });
    setSetup({ secret: res.secret, qr: await QRCode.toDataURL(res.otpauth_uri, { margin: 1, width: 220 }) });
  });
  const [confirm, confirming, confirmErr] = useAction(async () => {
    const res = await api<{ recovery_codes: string[] }>("auth/mfa/confirm/", { body: { code } });
    setRecovery(res.recovery_codes);
    setSetup(null);
    await refresh();
  });

  if (!me) return null;
  return (
    <>
      <PageHeader title="My security" subtitle="Two-step sign-in protects privileged roles even if a password is stolen." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Authenticator app">
          {recovery ? (
            <div className="space-y-3">
              <Alert tone="success">Two-step sign-in is on, and your roles are active in this session.</Alert>
              <p className="text-sm font-medium">Save these recovery codes now. Each works once if you lose your phone. They will not be shown again.</p>
              <ul className="grid grid-cols-2 gap-2 rounded-lg bg-surface-2 p-3 font-mono text-sm">
                {recovery.map((c) => <li key={c}>{c}</li>)}
              </ul>
            </div>
          ) : me.mfa.enrolled ? (
            <Alert tone="success">Two-step sign-in is set up. To replace a lost phone, ask a technical administrator to reset it.</Alert>
          ) : setup ? (
            <div className="space-y-4">
              <p className="text-sm">Scan this code with Google Authenticator, Microsoft Authenticator or a similar app, then enter the 6-digit code it shows.</p>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={setup.qr} alt="QR code for your authenticator app" className="rounded-lg border border-border bg-white p-2" width={220} height={220} />
              <p className="text-xs text-muted">Can&apos;t scan? Enter this key manually: <span className="font-mono">{setup.secret}</span></p>
              <ErrorBox error={confirmErr} />
              <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); confirm(); }}>
                <Field label="Code from the app"><Input inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} required className="tracking-widest" /></Field>
                <Button disabled={confirming}>Confirm</Button>
              </form>
            </div>
          ) : (
            <div className="space-y-3">
              {me.mfa.required_by_roles && <Alert tone="warn">Your role requires this. Its permissions are off until you finish.</Alert>}
              <ErrorBox error={startErr} />
              <Button disabled={starting} onClick={() => start()}>Set up authenticator app</Button>
            </div>
          )}
        </Card>
        <Card title="Your roles">
          <ul className="space-y-2 text-sm">
            {me.role_assignments.length ? me.role_assignments.map((a) => (
              <li key={a.id} className="flex items-center justify-between gap-2 rounded-lg border border-border p-3">
                <div><div className="font-medium">{a.role_name}</div><div className="text-xs text-muted">{a.scope.name}</div></div>
                <span className={`text-xs ${a.active_in_session ? "text-accent" : "text-warn"}`}>{a.active_in_session ? "active" : "needs two-step sign-in"}</span>
              </li>
            )) : <li className="text-muted">No roles assigned.</li>}
          </ul>
        </Card>
      </div>
    </>
  );
}
