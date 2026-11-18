"use client";

import { useState } from "react";

import { RequirePurpose } from "@/components/purpose";
import { Badge, ErrorBox, LinkButton, Loading, PageHeader, Select, Table, fmtDate, label } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { ServiceRequest } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function RequestsPage() {
  const { purpose, can, primary } = useSession();
  const [status, setStatus] = useState("open");
  const [mine, setMine] = useState("all");
  const params = {
    open: status === "open" ? true : undefined,
    status: status !== "open" && status !== "all" ? status : undefined,
    step_level: mine === "level" ? primary?.level : undefined,
    assigned_to_me: mine === "assigned" ? true : undefined,
  };
  const list = useApi<Page<ServiceRequest>>(purpose ? "services/requests/" : null, { purpose, params });

  return (
    <>
      <PageHeader title="Service requests" subtitle="Requests from residents of your area, decided level by level."
                  actions={can("services.submit_on_behalf") ? <LinkButton href="/requests/new">New request</LinkButton> : null} />
      <RequirePurpose suggested="service_delivery">
        <div className="mb-4 flex flex-wrap gap-2">
          <Select className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)} options={[
            { value: "open", label: "Open" }, { value: "approved", label: "Approved" }, { value: "rejected", label: "Rejected" },
            { value: "referred", label: "Referred" }, { value: "cancelled", label: "Cancelled" }, { value: "all", label: "All statuses" }]} />
          <Select className="!w-auto" value={mine} onChange={(e) => setMine(e.target.value)} options={[
            { value: "all", label: "Whole area" }, { value: "level", label: `Waiting at ${primary?.level ?? "my"} level` },
            { value: "assigned", label: "Assigned to me" }]} />
        </div>
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : (
          <Table rows={list.data?.results ?? []} rowHref={(r) => `/requests/${r.id}`} empty="No requests."
                 columns={[
                   { key: "ref", header: "Reference", render: (r) => <span className="font-mono text-xs">{r.reference}</span> },
                   { key: "svc", header: "Service", render: (r) => r.service_name },
                   { key: "who", header: "Applicant", render: (r) => r.applicant.full_name },
                   { key: "step", header: "Current step", render: (r) => r.current_step ? `${r.current_step.name} (${r.current_step.handling_level})` : "—" },
                   { key: "st", header: "Status", render: (r) => <Badge value={r.status} /> },
                   { key: "ch", header: "Channel", render: (r) => label(r.channel) },
                   { key: "at", header: "Submitted", render: (r) => fmtDate(r.created_at) },
                 ]} />
        )}
      </RequirePurpose>
    </>
  );
}
