"use client";

import { useState } from "react";

import { Modal } from "@/components/modal";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, fmtDate, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import type { Level, Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Assignment = { id: string; user: string; role: string; level: Level; scope: Unit; valid_from: string; valid_until: string | null;
  reference: string; assigned_by: string | null; revoked_at: string | null; is_current: boolean };
type Role = { code: string; name: string; level: Level; requires_mfa: boolean; capabilities: string[] };

export default function AccessPage() {
  const [onlyCurrent, setOnlyCurrent] = useState(true);
  const list = useApi<Page<Assignment>>("access/assignments/", { params: { current: onlyCurrent ? true : undefined } });
  const roles = useApi<Page<Role>>("access/roles/");
  const [revoking, setRevoking] = useState<Assignment | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [grant, granting, grantErr] = useAction(async (f: FormData) => {
    await api("access/assignments/", { body: Object.fromEntries(f) });
    setNotice("Role granted. The holder may need two-step sign-in before it becomes active.");
  }, () => list.reload());
  const [revoke, saving, revokeErr] = useAction(async (f: FormData) => {
    await api(`access/assignments/${revoking?.id}/revoke/`, { body: Object.fromEntries(f) });
    setRevoking(null);
    setNotice("Role revoked.");
  }, () => list.reload());
  const [roleCode, setRoleCode] = useState("");
  const role = roles.data?.results.find((r) => r.code === roleCode);

  return (
    <>
      <PageHeader title="Roles & access" subtitle="Grant and revoke roles inside your own area. You cannot grant roles to yourself." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <label className="mb-3 flex items-center gap-2 text-sm">
            <input type="checkbox" checked={onlyCurrent} onChange={(e) => setOnlyCurrent(e.target.checked)} /> Current assignments only
          </label>
          <ErrorBox error={list.error} />
          {list.loading ? <Loading /> : (
            <Table rows={list.data?.results ?? []} empty="No assignments in your area." columns={[
              { key: "u", header: "User", render: (a) => <span className="font-medium">{a.user}</span> },
              { key: "r", header: "Role", render: (a) => roles.data?.results.find((r) => r.code === a.role)?.name ?? a.role },
              { key: "s", header: "Area", render: (a) => a.scope.name },
              { key: "f", header: "Since", render: (a) => fmtDate(a.valid_from) },
              { key: "ref", header: "Reference", render: (a) => a.reference || "—" },
              { key: "st", header: "", render: (a) => a.is_current
                ? <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setRevoking(a)}>Revoke</Button>
                : <Badge value="closed" label={a.revoked_at ? "revoked" : "not current"} /> },
            ]} />
          )}
        </div>
        <Card title="Grant a role">
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); grant(new FormData(e.currentTarget)); }}>
            <ErrorBox error={grantErr} />
            <Field label="Username"><Input name="username" required /></Field>
            <Field label="Role"><Select name="role" required value={roleCode} onChange={(e) => setRoleCode(e.target.value)} placeholder="Choose…"
                                        options={(roles.data?.results ?? []).map((r) => ({ value: r.code, label: `${r.name} (${r.level})` }))} /></Field>
            {role && role.level !== "national" && <Field label={`${role.level} code`}><Input name="unit_code" required /></Field>}
            {role?.requires_mfa && <p className="text-xs text-muted">This role requires two-step sign-in.</p>}
            <Field label="Appointment reference" hint="Letter or decision authorising the role"><Input name="reference" required /></Field>
            <Button disabled={granting}>Grant</Button>
          </form>
        </Card>
      </div>
      <Modal open={!!revoking} onClose={() => setRevoking(null)} title={`Revoke ${revoking?.user ?? ""}`}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); revoke(new FormData(e.currentTarget)); }}>
          <ErrorBox error={revokeErr} />
          <Field label="Reason"><Input name="reason" required /></Field>
          <Button variant="danger" disabled={saving}>Revoke role</Button>
        </form>
      </Modal>
    </>
  );
}
