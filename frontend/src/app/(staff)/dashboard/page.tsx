"use client";

import Link from "next/link";

import { RequirePurpose } from "@/components/purpose";
import { Alert, Badge, Card, ErrorBox, Loading, PageHeader, Stat, Table, fmtDate, label } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { LEVEL_LABEL, type Case, type Level, type ServiceRequest } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Summary = {
  area: { level: Level; code: string | null; name: string };
  population: { residents: number | string; households: number | string; verified: number | string; average_household_size: number | null };
  service_requests: { by_status: Record<string, number | string>; open_by_step_level: Record<string, number | string> };
  cases: { open_by_level: Record<string, number | string>; by_status: Record<string, number | string> };
  infrastructure: { open_issues: number; assets_by_status: Record<string, number> };
  health_coverage_latest?: Record<string, number | string>;
};
type Breakdown = { rows: { code: string; name: string; level: Level; residents: number | string; households: number | string; open_requests: number | string; open_cases: number | string; damaged_assets: number }[] };
type Announcement = { id: string; title: string; body: string; priority: string; area: string; created_at: string };

const CHILD_LABEL: Partial<Record<Level, string>> = {
  national: "Provinces", province: "Districts", district: "Sectors", sector: "Cells", cell: "Villages",
};

/** Sum counts; suppressed values ("<5") make the total a lower bound, shown as "N+". */
function sum(obj: Record<string, number | string> | undefined, keys?: string[]): number | string {
  const vals = Object.entries(obj ?? {}).filter(([k]) => !keys || keys.includes(k)).map(([, v]) => v);
  const total = vals.reduce<number>((a, v) => a + (typeof v === "number" ? v : 0), 0);
  return vals.some((v) => typeof v === "string") ? `${total}+` : total;
}

function AwaitingMe({ level }: { level: Level }) {
  const { purpose, can } = useSession();
  const reqs = useApi<Page<ServiceRequest>>(can("services.view") && purpose ? "services/requests/" : null,
    { purpose, params: { open: true, step_level: level } });
  const cases = useApi<Page<Case>>(can("cases.view") && purpose ? "cases/" : null,
    { purpose, params: { open: true, current_level: level } });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {can("services.view") && (
        <Card title={`Requests awaiting a ${level}-level decision`} actions={<Link className="text-sm text-primary underline" href="/requests">All requests</Link>}>
          <RequirePurpose suggested="service_delivery">
            <ErrorBox error={reqs.error} />
            {reqs.loading ? <Loading /> : (
              <Table rows={reqs.data?.results.slice(0, 6) ?? []} rowHref={(r) => `/requests/${r.id}`} empty="Nothing waiting for you."
                     columns={[
                       { key: "ref", header: "Reference", render: (r) => <span className="font-mono text-xs">{r.reference}</span> },
                       { key: "svc", header: "Service", render: (r) => r.service_name },
                       { key: "who", header: "Applicant", render: (r) => r.applicant.full_name },
                       { key: "at", header: "Submitted", render: (r) => fmtDate(r.created_at) },
                     ]} />
            )}
          </RequirePurpose>
        </Card>
      )}
      {can("cases.view") && (
        <Card title={`Open cases at ${level} level`} actions={<Link className="text-sm text-primary underline" href="/cases">All cases</Link>}>
          <RequirePurpose suggested="case_management">
            <ErrorBox error={cases.error} />
            {cases.loading ? <Loading /> : (
              <Table rows={cases.data?.results.slice(0, 6) ?? []} rowHref={(c) => `/cases/${c.id}`} empty="No open cases at your level."
                     columns={[
                       { key: "ref", header: "Reference", render: (c) => <span className="font-mono text-xs">{c.reference}</span> },
                       { key: "title", header: "Title", render: (c) => c.title },
                       { key: "type", header: "Type", render: (c) => label(c.case_type) },
                       { key: "prio", header: "Priority", render: (c) => <Badge value={c.priority} /> },
                     ]} />
            )}
          </RequirePurpose>
        </Card>
      )}
    </div>
  );
}

export default function DashboardPage() {
  const { me, primary, can } = useSession();
  const summary = useApi<Summary>(can("reports.view") ? "reports/summary/" : null);
  const breakdown = useApi<Breakdown>(can("reports.view") && primary?.level !== "village" ? "reports/breakdown/" : null);
  const ann = useApi<Page<Announcement>>(can("geography.view") ? "notifications/announcements/" : null);

  if (!me) return null;
  if (!primary) {
    return (
      <>
        <PageHeader title="Welcome" />
        <Alert tone="info">
          You have no active role in this session. If your role needs two-step sign-in, set it up under{" "}
          <Link href="/security" className="underline">My security</Link>; otherwise ask your administrator for an assignment.
        </Alert>
      </>
    );
  }

  const s = summary.data;
  const level = primary.level;
  return (
    <>
      <PageHeader title={`${LEVEL_LABEL[level].split(" ")[0]} dashboard`}
                  subtitle={`${primary.role_name} · ${primary.scope.name}`} />
      <ErrorBox error={summary.error} />
      {s && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Residents" value={s.population.residents} hint={`${s.population.verified} verified`} />
          <Stat label="Households" value={s.population.households}
                hint={s.population.average_household_size ? `${s.population.average_household_size} people on average` : undefined} />
          <Stat label="Open requests" value={sum(s.service_requests.by_status, ["submitted", "in_progress"])}
                hint={`${s.service_requests.open_by_step_level[level] ?? 0} at your level`} tone="warn" />
          <Stat label="Infrastructure issues" value={s.infrastructure.open_issues}
                tone={s.infrastructure.open_issues ? "bad" : "good"} hint="open reports" />
        </div>
      )}
      {s?.health_coverage_latest && (
        <Card title="Mutuelle coverage (latest verification per resident)">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Paid" value={s.health_coverage_latest.paid} tone="good" />
            <Stat label="Unpaid (authoritative)" value={s.health_coverage_latest.unpaid} tone="bad" />
            <Stat label="Unknown" value={s.health_coverage_latest.unknown} tone="warn" hint="never counted as unpaid" />
            <Stat label="Never verified" value={s.health_coverage_latest.never_verified} />
          </div>
        </Card>
      )}

      <AwaitingMe level={level} />

      <div className="grid gap-4 lg:grid-cols-3">
        {breakdown.data && CHILD_LABEL[level] && (
          <Card title={CHILD_LABEL[level]} className="lg:col-span-2"
                actions={can("reports.export") ? <a className="text-sm text-primary underline" href="/api/v1/reports/breakdown.csv">Export CSV</a> : null}>
            <Table rows={breakdown.data.rows} empty="No units below this level yet."
                   columns={[
                     { key: "name", header: "Name", render: (r) => <><div className="font-medium">{r.name}</div><div className="font-mono text-xs text-muted">{r.code}</div></> },
                     { key: "res", header: "Residents", render: (r) => r.residents, className: "tabular-nums" },
                     { key: "hh", header: "Households", render: (r) => r.households, className: "tabular-nums" },
                     { key: "req", header: "Open requests", render: (r) => r.open_requests, className: "tabular-nums" },
                     { key: "cases", header: "Open cases", render: (r) => r.open_cases, className: "tabular-nums" },
                     { key: "assets", header: "Damaged assets", render: (r) => r.damaged_assets, className: "tabular-nums" },
                   ]} />
            <p className="mt-2 text-xs text-muted">Counts below 5 are shown as “&lt;5” to protect privacy.</p>
          </Card>
        )}
        <Card title="Announcements" className={breakdown.data && CHILD_LABEL[level] ? "" : "lg:col-span-3"}
              actions={<Link className="text-sm text-primary underline" href="/announcements">All</Link>}>
          {ann.loading ? <Loading /> : (ann.data?.results.length ? (
            <ul className="space-y-3">
              {ann.data.results.slice(0, 5).map((a) => (
                <li key={a.id} className="rounded-lg border border-border p-3">
                  <div className="flex items-center gap-2">
                    {a.priority === "emergency" && <Badge value="urgent" label="Emergency" />}
                    <span className="font-medium">{a.title}</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-sm text-muted">{a.body}</p>
                  <p className="mt-1 text-xs text-muted">{a.area} · {fmtDate(a.created_at)}</p>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No announcements.</p>)}
        </Card>
      </div>
    </>
  );
}
