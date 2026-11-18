"use client";

import { useState } from "react";

import { AssetMap, type MapAsset } from "@/components/asset-map";
import { Modal } from "@/components/modal";
import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, Textarea, label, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Asset = MapAsset & { village: Unit; description: string; open_issues: number };
const TYPES = ["road", "bridge", "water_point", "electricity", "public_building", "other"];
const STATUSES = ["operational", "damaged", "under_repair", "decommissioned"];

export default function InfrastructurePage() {
  const { can } = useSession();
  const list = useApi<Page<Asset>>("infrastructure/assets/");
  const [notice, setNotice] = useState<string | null>(null);
  const [reporting, setReporting] = useState<Asset | null>(null);
  const [updating, setUpdating] = useState<Asset | null>(null);
  const [create, creating, createErr] = useAction(async (f: FormData) => {
    const body = Object.fromEntries(f);
    await api("infrastructure/assets/", { body: { ...body, latitude: body.latitude || null, longitude: body.longitude || null } });
    setNotice("Asset registered.");
  }, () => list.reload());
  const [report, sending, reportErr] = useAction(async (f: FormData) => {
    const res = await api<{ reference: string }>(`infrastructure/assets/${reporting?.id}/issues/`, { body: Object.fromEntries(f) });
    setReporting(null);
    setNotice(`Problem reported as case ${res.reference}.`);
  }, () => list.reload());
  const [setStatus, saving, statusErr] = useAction(async (f: FormData) => {
    await api(`infrastructure/assets/${updating?.id}/status/`, { body: Object.fromEntries(f) });
    setUpdating(null);
    setNotice("Status updated.");
  }, () => list.reload());

  const assets = list.data?.results ?? [];
  return (
    <>
      <PageHeader title="Infrastructure" subtitle="Public assets in your area and reported problems (handled as cases)." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <ErrorBox error={list.error} />
      {list.loading ? <Loading /> : (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <AssetMap assets={assets} />
            <Table rows={assets} empty="No assets registered." columns={[
              { key: "n", header: "Asset", render: (a) => <><div className="font-medium">{a.name}</div><div className="text-xs text-muted">{label(a.asset_type)}</div></> },
              { key: "v", header: "Village", render: (a) => a.village.name },
              { key: "s", header: "Status", render: (a) => <Badge value={a.status} /> },
              { key: "i", header: "Open issues", render: (a) => a.open_issues, className: "tabular-nums" },
              { key: "x", header: "", render: (a) => can("infrastructure.manage") && (
                <div className="flex gap-1">
                  <Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => setReporting(a)}>Report problem</Button>
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => setUpdating(a)}>Update status</Button>
                </div>) },
            ]} />
          </div>
          {can("infrastructure.manage") && (
            <Card title="Register an asset">
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create(new FormData(e.currentTarget)); }}>
                <ErrorBox error={createErr} />
                <Field label="Name"><Input name="name" required /></Field>
                <Field label="Type"><Select name="asset_type" options={TYPES.map((t) => ({ value: t, label: label(t) }))} /></Field>
                <Field label="Village code"><Input name="village_code" required /></Field>
                <div className="grid grid-cols-2 gap-2">
                  <Field label="Latitude"><Input name="latitude" placeholder="-1.95" /></Field>
                  <Field label="Longitude"><Input name="longitude" placeholder="30.06" /></Field>
                </div>
                <Field label="Description"><Textarea name="description" /></Field>
                <Button disabled={creating}>Register</Button>
              </form>
            </Card>
          )}
        </div>
      )}
      <Modal open={!!reporting} onClose={() => setReporting(null)} title={`Report a problem: ${reporting?.name ?? ""}`}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); report(new FormData(e.currentTarget)); }}>
          <ErrorBox error={reportErr} />
          <Field label="What is wrong?"><Input name="title" required /></Field>
          <Field label="Details"><Textarea name="description" required /></Field>
          <Field label="Priority"><Select name="priority" defaultValue="normal" options={["low", "normal", "high", "urgent"].map((p) => ({ value: p, label: p }))} /></Field>
          <Button disabled={sending}>Report</Button>
        </form>
      </Modal>
      <Modal open={!!updating} onClose={() => setUpdating(null)} title={`Update status: ${updating?.name ?? ""}`}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setStatus(new FormData(e.currentTarget)); }}>
          <ErrorBox error={statusErr} />
          <Field label="New status"><Select name="status" defaultValue={updating?.status} options={STATUSES.map((s) => ({ value: s, label: label(s) }))} /></Field>
          <Field label="Note"><Textarea name="note" /></Field>
          <Button disabled={saving}>Save</Button>
        </form>
      </Modal>
    </>
  );
}
