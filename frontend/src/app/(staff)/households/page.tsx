"use client";

import { RequirePurpose } from "@/components/purpose";
import { ErrorBox, Loading, PageHeader, Table, fmtDate } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Household } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export default function HouseholdsPage() {
  const { purpose } = useSession();
  const list = useApi<Page<Household>>(purpose ? "registry/households/" : null, { purpose });
  return (
    <>
      <PageHeader title="Households" subtitle="Create a household from a resident's record (head of household)." />
      <RequirePurpose suggested="household_management">
        <ErrorBox error={list.error} />
        {list.loading ? <Loading /> : (
          <Table rows={list.data?.results ?? []} rowHref={(h) => `/households/${h.id}`}
                 columns={[
                   { key: "code", header: "Code", render: (h) => <span className="font-mono">{h.code}</span> },
                   { key: "head", header: "Head", render: (h) => h.members.find((m) => m.relationship === "head")?.citizen.full_name ?? "—" },
                   { key: "n", header: "Members", render: (h) => h.member_count },
                   { key: "v", header: "Village", render: (h) => h.village.name },
                   { key: "at", header: "Registered", render: (h) => fmtDate(h.created_at) },
                 ]} />
        )}
      </RequirePurpose>
    </>
  );
}
