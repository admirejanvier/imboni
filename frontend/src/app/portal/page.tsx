"use client";

import { Alert, Badge, Card, ErrorBox, Loading, PageHeader, fmtDate, label } from "@/components/ui";
import type { Unit } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Linked = {
  linked: true; full_name: string; given_name: string; family_name: string; sex: string; date_of_birth: string | null;
  nationality: string; village: Unit; verification_status: string; identifiers: { id_type: string; value: string }[];
  contacts: { kind: string; value: string }[]; household: { code: string; relationship: string } | null;
};
type Unlinked = { linked: false; link_request: { status: string; village: Unit; created_at: string; review_note: string } | null };
type HouseholdView = { household: { code: string; village: Unit; members: { full_name: string; relationship: string }[] } | null };
type Announcement = { id: string; title: string; body: string; priority: string; area: string; created_at: string };

export default function PortalHome() {
  const me = useApi<Linked | Unlinked>("portal/me/");
  const linked = me.data?.linked === true;
  const hh = useApi<HouseholdView>(linked ? "portal/household/" : null);
  const ann = useApi<Announcement[]>(linked ? "portal/announcements/" : null);

  if (me.loading) return <Loading />;
  if (me.error) return <ErrorBox error={me.error} />;
  if (!me.data) return null;

  if (!me.data.linked) {
    const lr = me.data.link_request;
    return (
      <>
        <PageHeader title="Welcome to Imboni" />
        <Alert tone={lr?.status === "rejected" ? "error" : "info"}>
          {lr?.status === "rejected"
            ? `Your account could not be linked${lr.review_note ? `: ${lr.review_note}` : ""}. Please visit your village or cell office.`
            : <>Your account is waiting to be linked to your record. Visit the office of <b>{lr?.village.name ?? "your village"}</b> with your ID card so an officer can confirm it is you.</>}
        </Alert>
      </>
    );
  }

  const d = me.data;
  return (
    <>
      <PageHeader title={`Muraho, ${d.given_name}`} subtitle={`${d.village.name}`} />
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="My record">
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-muted">Name</dt><dd className="font-medium">{d.full_name}</dd></div>
            <div><dt className="text-muted">Date of birth</dt><dd>{fmtDate(d.date_of_birth)}</dd></div>
            <div><dt className="text-muted">Sex</dt><dd>{label(d.sex)}</dd></div>
            <div><dt className="text-muted">Verification</dt><dd><Badge value={d.verification_status} /></dd></div>
            {d.identifiers.map((i) => <div key={i.id_type}><dt className="text-muted">{label(i.id_type)}</dt><dd className="font-mono">{i.value}</dd></div>)}
            {d.contacts.map((c) => <div key={c.value}><dt className="text-muted">{label(c.kind)}</dt><dd>{c.value}</dd></div>)}
          </dl>
          <p className="mt-3 text-xs text-muted">Something wrong? Ask your village or cell office to request a correction.</p>
        </Card>
        <Card title="My household">
          {hh.data?.household ? (
            <>
              <p className="mb-2 font-mono text-sm">{hh.data.household.code}</p>
              <ul className="space-y-1 text-sm">
                {hh.data.household.members.map((m, i) => <li key={i}>{m.full_name} <span className="text-muted">· {label(m.relationship)}</span></li>)}
              </ul>
            </>
          ) : <p className="text-sm text-muted">You are not registered in a household.</p>}
        </Card>
        <Card title="Announcements for your area" className="md:col-span-2">
          {ann.data?.length ? (
            <ul className="space-y-3">
              {ann.data.map((a) => (
                <li key={a.id} className="rounded-lg border border-border p-3">
                  <div className="flex items-center gap-2">{a.priority === "emergency" && <Badge value="urgent" label="Emergency" />}<span className="font-medium">{a.title}</span></div>
                  <p className="mt-1 text-sm">{a.body}</p>
                  <p className="mt-1 text-xs text-muted">{a.area} · {fmtDate(a.created_at)}</p>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No announcements.</p>}
        </Card>
      </div>
    </>
  );
}
