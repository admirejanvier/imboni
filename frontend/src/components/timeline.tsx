import { fmtDate, label } from "./ui";

export type TimelineItem = { title: string; detail?: string; who?: string | null; at: string };

export function Timeline({ items }: { items: TimelineItem[] }) {
  if (!items.length) return <p className="text-sm text-muted">No history yet.</p>;
  return (
    <ol className="relative space-y-4 border-l border-border pl-5">
      {items.map((i, n) => (
        <li key={n}>
          <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full bg-primary" />
          <div className="text-sm font-medium">{label(i.title)}</div>
          {i.detail && <div className="text-sm text-muted">{i.detail}</div>}
          <div className="text-xs text-muted">{[i.who, fmtDate(i.at, true)].filter(Boolean).join(" · ")}</div>
        </li>
      ))}
    </ol>
  );
}
