"use client";

import { useSession } from "@/lib/session";
import { PURPOSES } from "@/lib/types";

import { Alert, Select } from "./ui";

/** Compact selector in the top bar: the declared reason for reading personal data. */
export function PurposeSelect() {
  const { purpose, setPurpose } = useSession();
  return (
    <div className="flex items-center gap-2">
      <span className="hidden text-xs text-muted lg:inline">Working on</span>
      <Select aria-label="Purpose of data access" className="!w-auto max-w-[15rem] !py-1.5 text-xs"
              value={purpose ?? ""} onChange={(e) => setPurpose(e.target.value || null)}
              placeholder="Choose purpose…" options={PURPOSES} />
    </div>
  );
}

/** Shown in place of personal data until a purpose has been declared. */
export function RequirePurpose({ children, suggested }: { children: React.ReactNode; suggested?: string }) {
  const { purpose, setPurpose } = useSession();
  if (purpose) return <>{children}</>;
  return (
    <Alert tone="warn">
      <p className="font-medium">Declare why you are accessing personal data</p>
      <p className="mt-1">Every view of citizen information is logged with its purpose, as data-protection rules require.</p>
      <div className="mt-3 max-w-sm">
        <Select value="" onChange={(e) => setPurpose(e.target.value || null)} placeholder="Choose purpose…"
                options={suggested ? [...PURPOSES].sort((a) => (a.value === suggested ? -1 : 1)) : PURPOSES} />
      </div>
    </Alert>
  );
}
