"use client";

import { Alert, Field, Input, Select } from "./ui";
import type { ServiceType } from "@/lib/types";

/** Service picker + the selected service's own form fields. */
export function ServiceForm({ types, selected, onSelect, values, onChange }: {
  types: ServiceType[]; selected: ServiceType | null; onSelect: (code: string) => void;
  values: Record<string, string>; onChange: (v: Record<string, string>) => void;
}) {
  return (
    <div className="space-y-4">
      <Field label="Service">
        <Select required value={selected?.code ?? ""} onChange={(e) => onSelect(e.target.value)} placeholder="Choose a service…"
                options={types.map((t) => ({ value: t.code, label: t.name }))} />
      </Field>
      {selected && (
        <>
          {selected.description && <p className="text-sm text-muted">{selected.description}</p>}
          {selected.outcome === "referral" && (
            <Alert tone="info">Checked locally, then referred to <b>{selected.competent_institution}</b>, which issues the final document.</Alert>
          )}
          {selected.is_demo && <p className="text-xs text-muted">Demonstration service configuration.</p>}
          <div className="text-xs text-muted">Decided by: {selected.steps.map((s) => s.handling_level).join(" → ")}</div>
          {selected.form_fields.map((f) => (
            <Field key={f.name} label={f.label + (f.required ? "" : " (optional)")}>
              <Input required={f.required} value={values[f.name] ?? ""} onChange={(e) => onChange({ ...values, [f.name]: e.target.value })} />
            </Field>
          ))}
          {selected.required_documents.length > 0 && (
            <p className="text-sm text-muted">Bring or upload: {selected.required_documents.join(", ")}.</p>
          )}
        </>
      )}
    </div>
  );
}
