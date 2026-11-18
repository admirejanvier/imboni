"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { useOnline } from "@/lib/browser";
import { useSession } from "@/lib/session";
import { LEVEL_LABEL } from "@/lib/types";

import { PurposeSelect } from "./purpose";
import { Alert, Loading, cx } from "./ui";

type NavItem = { href: string; label: string; cap?: string; icon: string };
type NavGroup = { title: string; items: NavItem[] };

const NAV: NavGroup[] = [
  { title: "Overview", items: [
    { href: "/dashboard", label: "Dashboard", icon: "◧" },
    { href: "/notifications", label: "Notifications", icon: "◔" },
    { href: "/announcements", label: "Announcements", cap: "geography.view", icon: "◉" },
  ] },
  { title: "Registry", items: [
    { href: "/citizens", label: "Citizens", cap: "registry.view", icon: "◍" },
    { href: "/households", label: "Households", cap: "registry.view", icon: "⌂" },
    { href: "/corrections", label: "Corrections", cap: "registry.approve_correction", icon: "✎" },
    { href: "/duplicates", label: "Duplicates", cap: "registry.resolve_duplicates", icon: "⧉" },
    { href: "/link-requests", label: "Account links", cap: "registry.link_accounts", icon: "⛓" },
  ] },
  { title: "Services", items: [
    { href: "/requests", label: "Service requests", cap: "services.view", icon: "☰" },
    { href: "/cases", label: "Cases & complaints", cap: "cases.view", icon: "⚑" },
    { href: "/social", label: "Social protection", cap: "social.view", icon: "♡" },
    { href: "/payments", label: "Payments", cap: "payments.view", icon: "₣" },
    { href: "/schools", label: "Schools", cap: "education.view", icon: "✎" },
  ] },
  { title: "Community", items: [
    { href: "/infrastructure", label: "Infrastructure", cap: "infrastructure.view", icon: "⛫" },
    { href: "/community", label: "Meetings & projects", cap: "community.view", icon: "◎" },
    { href: "/reports", label: "Reports", cap: "reports.view", icon: "▤" },
  ] },
  { title: "Administration", items: [
    { href: "/access", label: "Roles & access", cap: "access.manage_assignments", icon: "⚿" },
    { href: "/audit", label: "Audit trail", cap: "audit.view", icon: "⌕" },
    { href: "/security", label: "My security", icon: "⛨" },
  ] },
];

export function StaffShell({ children }: { children: React.ReactNode }) {
  const { me, loading, can, primary, logout } = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const online = useOnline();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState<number | null>(null);

  useEffect(() => {
    if (loading) return;
    if (!me) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (me.account_type === "citizen") router.replace("/portal");
  }, [me, loading, pathname, router]);

  useEffect(() => {
    if (!me || me.account_type !== "staff") return;
    const tick = () => api<{ unread: number }>("notifications/inbox/unread-count/").then((r) => setUnread(r.unread)).catch(() => {});
    tick();
    const t = setInterval(tick, 60_000);
    return () => clearInterval(t);
  }, [me]);

  if (loading || !me || me.account_type !== "staff") return <Loading label="Checking your session…" />;

  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((i) => !i.cap || can(i.cap)) })).filter((g) => g.items.length);
  const scopeLabel = primary
    ? `${LEVEL_LABEL[primary.level]} · ${primary.scope.name}`
    : "No active role in this session";

  return (
    <div className="flex min-h-screen">
      <aside className={cx(
        "fixed inset-y-0 left-0 z-30 w-64 shrink-0 overflow-y-auto border-r border-border bg-surface transition-transform md:sticky md:top-0 md:h-screen md:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-16 items-center gap-2 border-b border-border px-5">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-sm font-bold text-white dark:text-[#0d1520]">I</span>
          <div>
            <div className="font-semibold leading-tight">Imboni</div>
            <div className="text-[11px] leading-tight text-muted">Connected communities</div>
          </div>
        </div>
        <nav className="space-y-5 p-3" aria-label="Main">
          {groups.map((g) => (
            <div key={g.title}>
              <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted">{g.title}</div>
              {g.items.map((i) => {
                const active = pathname === i.href || pathname.startsWith(`${i.href}/`);
                return (
                  <Link key={i.href} href={i.href} onClick={() => setOpen(false)}
                        className={cx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm",
                          active ? "bg-primary-soft font-medium text-primary" : "text-text hover:bg-surface-2")}>
                    <span aria-hidden className="w-4 text-center text-muted">{i.icon}</span>
                    <span className="flex-1">{i.label}</span>
                    {i.href === "/notifications" && unread ? (
                      <span className="rounded-full bg-primary px-1.5 text-[11px] font-semibold text-white dark:text-[#0d1520]">{unread}</span>
                    ) : null}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>
      {open && <button aria-label="Close menu" className="fixed inset-0 z-20 bg-black/30 md:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-border bg-surface/95 px-4 backdrop-blur md:px-6">
          <button className="rounded-lg p-2 hover:bg-surface-2 md:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>☰</button>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium">{me.display_name || me.username}</div>
            <div className="truncate text-xs text-muted">{scopeLabel}</div>
          </div>
          <PurposeSelect />
          <button onClick={logout} className="rounded-lg px-3 py-1.5 text-sm hover:bg-surface-2">Sign out</button>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-4 p-4 md:p-6">
          {!online && <Alert tone="warn">You are offline. Staff data is not stored on this device; reconnect to continue.</Alert>}
          {me.mfa.action_needed === "enrol" && (
            <Alert tone="warn">
              Your role requires two-step sign-in. Its permissions stay switched off until you{" "}
              <Link href="/security" className="font-medium underline">set up an authenticator app</Link>.
            </Alert>
          )}
          {me.mfa.action_needed === "verify" && (
            <Alert tone="warn">Sign out and sign in again with your authenticator code to activate your role.</Alert>
          )}
          {children}
        </main>
        <footer className="border-t border-border px-6 py-3 text-xs text-muted">
          Imboni prototype: not an officially approved government system. Synthetic data only.
        </footer>
      </div>
    </div>
  );
}
