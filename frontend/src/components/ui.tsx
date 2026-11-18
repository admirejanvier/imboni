"use client";

import Link from "next/link";
import { useState } from "react";

import { ApiError } from "@/lib/api";

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, children, actions, className }: { title?: string; children: React.ReactNode; actions?: React.ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-xl border border-border bg-surface p-5 shadow-sm", className)}>
      {(title || actions) && (
        <div className="mb-4 flex items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint, tone = "default" }: { label: string; value: React.ReactNode; hint?: string; tone?: "default" | "good" | "warn" | "bad" }) {
  const toneClass = { default: "text-text", good: "text-accent", warn: "text-warn", bad: "text-danger" }[tone];
  return (
    <div className="rounded-xl border border-border bg-surface p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className={cx("mt-1 text-2xl font-semibold tabular-nums", toneClass)}>{value ?? "—"}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

const BADGE: Record<string, string> = {
  approved: "bg-accent-soft text-accent", verified: "bg-accent-soft text-accent", resolved: "bg-accent-soft text-accent",
  paid: "bg-accent-soft text-accent", operational: "bg-accent-soft text-accent", completed: "bg-accent-soft text-accent",
  active: "bg-accent-soft text-accent", accepted: "bg-accent-soft text-accent", held: "bg-accent-soft text-accent",
  rejected: "bg-danger-soft text-danger", failed: "bg-danger-soft text-danger", unpaid: "bg-danger-soft text-danger",
  damaged: "bg-danger-soft text-danger", disputed: "bg-danger-soft text-danger", urgent: "bg-danger-soft text-danger",
  declined: "bg-danger-soft text-danger",
  in_progress: "bg-primary-soft text-primary", submitted: "bg-primary-soft text-primary", open: "bg-primary-soft text-primary",
  referred: "bg-primary-soft text-primary", sent: "bg-primary-soft text-primary", scheduled: "bg-primary-soft text-primary",
  ongoing: "bg-primary-soft text-primary", under_repair: "bg-warn-soft text-warn", pending: "bg-warn-soft text-warn",
  unknown: "bg-warn-soft text-warn", unverified: "bg-warn-soft text-warn", high: "bg-warn-soft text-warn",
  proposed: "bg-warn-soft text-warn", planned: "bg-warn-soft text-warn",
};

export function Badge({ value, label }: { value: string; label?: string }) {
  return (
    <span className={cx("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
      BADGE[value] ?? "bg-surface-2 text-muted")}>
      {label ?? value.replaceAll("_", " ")}
    </span>
  );
}

export function Button({ variant = "primary", className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-primary text-white hover:bg-primary-strong dark:text-[#0d1520]",
    secondary: "border border-border bg-surface hover:bg-surface-2",
    danger: "bg-danger text-white hover:opacity-90 dark:text-[#0d1520]",
    ghost: "hover:bg-surface-2",
  }[variant];
  return (
    <button {...props} className={cx("inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50", styles, className)} />
  );
}

export function LinkButton({ href, children, variant = "primary" }: { href: string; children: React.ReactNode; variant?: "primary" | "secondary" }) {
  const styles = variant === "primary" ? "bg-primary text-white hover:bg-primary-strong dark:text-[#0d1520]" : "border border-border bg-surface hover:bg-surface-2";
  return <Link href={href} className={cx("inline-flex items-center rounded-lg px-3.5 py-2 text-sm font-medium transition", styles)}>{children}</Link>;
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

const inputClass = "w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary";

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(inputClass, props.className)} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea rows={3} {...props} className={cx(inputClass, props.className)} />;
}

export function Select({ options, placeholder, ...props }: React.SelectHTMLAttributes<HTMLSelectElement> & { options: { value: string; label: string }[]; placeholder?: string }) {
  return (
    <select {...props} className={cx(inputClass, props.className)}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

export function Alert({ tone = "info", children }: { tone?: "info" | "warn" | "error" | "success"; children: React.ReactNode }) {
  const styles = {
    info: "border-primary/30 bg-primary-soft text-text",
    warn: "border-warn/30 bg-warn-soft text-text",
    error: "border-danger/30 bg-danger-soft text-text",
    success: "border-accent/30 bg-accent-soft text-text",
  }[tone];
  return <div role={tone === "error" ? "alert" : "status"} className={cx("rounded-lg border px-4 py-3 text-sm", styles)}>{children}</div>;
}

export function ErrorBox({ error }: { error: Error | null }) {
  if (!error) return null;
  const text = error instanceof ApiError && error.status === 403
    ? "You don't have access to this in your current role and area."
    : error.message;
  return <Alert tone="error">{text}</Alert>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="py-8 text-center text-sm text-muted">{label}</div>;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-sm text-muted">{children}</div>;
}

export type Column<T> = { key: string; header: string; render: (row: T) => React.ReactNode; className?: string };

export function Table<T>({ columns, rows, rowHref, empty = "Nothing to show." }: { columns: Column<T>[]; rows: T[]; rowHref?: (row: T) => string; empty?: string }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface">
      <table className="w-full text-left text-sm">
        <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
          <tr>{columns.map((c) => <th key={c.key} className={cx("px-4 py-2.5 font-medium", c.className)}>{c.header}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((row, i) => (
            <tr key={i} className={cx(rowHref && "cursor-pointer hover:bg-surface-2")}
                onClick={rowHref ? () => { window.location.href = rowHref(row); } : undefined}>
              {columns.map((c) => <td key={c.key} className={cx("px-4 py-2.5 align-top", c.className)}>{c.render(row)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Run an async action with pending/error state; returns [run, pending, error]. */
export function useAction<A extends unknown[]>(fn: (...args: A) => Promise<unknown>, onDone?: () => void) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const run = async (...args: A) => {
    setPending(true);
    setError(null);
    try {
      await fn(...args);
      onDone?.();
      return true;
    } catch (e) {
      setError(e as Error);
      return false;
    } finally {
      setPending(false);
    }
  };
  return [run, pending, error] as const;
}

export function fmtDate(value: string | null | undefined, withTime = false) {
  if (!value) return "—";
  const d = new Date(value);
  return withTime
    ? d.toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function label(value: string | null | undefined) {
  return value ? value.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase()) : "—";
}
