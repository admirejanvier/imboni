"use client";

import { useState } from "react";

import { Button, Card, ErrorBox, Input, Loading, PageHeader, Stat, Table, label } from "@/components/ui";
import { useSession } from "@/lib/session";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Counts = Record<string, number | string>;
type Summary = {
  area: Unit; small_cell_threshold: number;
  population: { residents: number | string; households: number | string; verified: number | string; by_sex: Counts };
  service_requests: { by_status: Counts; by_service: Counts };
  cases: { by_status: Counts; by_type: Counts };
  infrastructure: { assets_by_status: Counts; open_issues: number };
  payments: { verified_count: number | string; verified_total_rwf: string };
  community_projects: Counts;
  health_coverage_latest?: Counts;
};
type Row = { code: string; name: string; residents: number | string; households: number | string; open_requests: number | string; open_cases: number | string; damaged_assets: number };

function Bars({ data }: { data: Counts }) {
  const entries = Object.entries(data);
  const max = Math.max(1, ...entries.map(([, v]) => (typeof v === "number" ? v : 0)));
  if (!entries.length) return <p className="text-sm text-muted">No data.</p>;
  return (
    <ul className="space-y-2">
      {entries.map(([k, v]) => (
        <li key={k} className="text-sm">
          <div className="flex justify-between"><span>{label(k)}</span><span className="tabular-nums text-muted">{v}</span></div>
          <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-2">
            <div className="h-full rounded-full bg-primary" style={{ width: `${typeof v === "number" ? (v / max) * 100 : 4}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function ReportsPage() {
  const { can } = useSession();
  const [code, setCode] = useState("");
  const [unit, setUnit] = useState("");
  const s = useApi<Summary>("reports/summary/", { params: { unit_code: unit } });
  const b = useApi<{ rows: Row[] }>("reports/breakdown/", { params: { unit_code: unit } });
  const d = s.data;

  return (
    <>
      <PageHeader title="Reports" subtitle={d ? `${d.area.name} (${label(d.area.level)}). Aggregated figures only; counts below ${d.small_cell_threshold} are shown as “<${d.small_cell_threshold}”.` : "Aggregated figures for your area."}
                  actions={<form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setUnit(code.trim()); }}>
                    <Input placeholder="Unit code inside your area" value={code} onChange={(e) => setCode(e.target.value)} className="!w-56" />
                    <Button variant="secondary">Show</Button>
                    {can("reports.export") && <a className="inline-flex items-center rounded-lg border border-border px-3 text-sm hover:bg-surface-2"
                       href={`/api/v1/reports/breakdown.csv${unit ? `?unit_code=${encodeURIComponent(unit)}` : ""}`}>Export CSV</a>}
                  </form>} />
      <ErrorBox error={s.error} />
      {s.loading || !d ? <Loading /> : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Residents" value={d.population.residents} />
            <Stat label="Households" value={d.population.households} />
            <Stat label="Verified residents" value={d.population.verified} />
            <Stat label="Verified payments (RWF)" value={Number(d.payments.verified_total_rwf).toLocaleString()} hint={`${d.payments.verified_count} payments`} />
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            <Card title="Residents by sex"><Bars data={d.population.by_sex} /></Card>
            <Card title="Requests by status"><Bars data={d.service_requests.by_status} /></Card>
            <Card title="Requests by service"><Bars data={d.service_requests.by_service} /></Card>
            <Card title="Cases by type"><Bars data={d.cases.by_type} /></Card>
            <Card title="Cases by status"><Bars data={d.cases.by_status} /></Card>
            <Card title={`Infrastructure (${d.infrastructure.open_issues} open issues)`}><Bars data={d.infrastructure.assets_by_status} /></Card>
            <Card title="Community projects"><Bars data={d.community_projects} /></Card>
            {d.health_coverage_latest && <Card title="Mutuelle coverage (latest)"><Bars data={d.health_coverage_latest} /></Card>}
          </div>
          {!!b.data?.rows.length && (
            <Card title="Comparison of units below">
              <Table rows={b.data.rows} columns={[
                { key: "n", header: "Unit", render: (r) => <><div className="font-medium">{r.name}</div><div className="font-mono text-xs text-muted">{r.code}</div></> },
                { key: "r", header: "Residents", render: (r) => r.residents, className: "tabular-nums" },
                { key: "h", header: "Households", render: (r) => r.households, className: "tabular-nums" },
                { key: "q", header: "Open requests", render: (r) => r.open_requests, className: "tabular-nums" },
                { key: "c", header: "Open cases", render: (r) => r.open_cases, className: "tabular-nums" },
                { key: "a", header: "Damaged assets", render: (r) => r.damaged_assets, className: "tabular-nums" },
              ]} />
            </Card>
          )}
        </div>
      )}
    </>
  );
}
