"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { Loading, cx } from "@/components/ui";
import { useSession } from "@/lib/session";

const TABS = [
  { href: "/portal", label: "My record" },
  { href: "/portal/requests", label: "My requests" },
  { href: "/portal/cases", label: "Complaints" },
  { href: "/portal/notifications", label: "Messages" },
];

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  const { me, loading, logout } = useSession();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!me) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (me.account_type !== "citizen") router.replace("/dashboard");
  }, [me, loading, pathname, router]);

  if (loading || !me || me.account_type !== "citizen") return <Loading label="Opening your portal…" />;

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex h-14 max-w-4xl items-center gap-3 px-4">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-sm font-bold text-white dark:text-[#0d1520]">I</span>
          <span className="flex-1 font-semibold">Imboni · Resident portal</span>
          <button onClick={logout} className="rounded-lg px-3 py-1.5 text-sm hover:bg-surface-2">Sign out</button>
        </div>
        <nav className="mx-auto flex max-w-4xl gap-1 overflow-x-auto px-4" aria-label="Portal">
          {TABS.map((t) => {
            const active = t.href === "/portal" ? pathname === "/portal" : pathname.startsWith(t.href);
            return (
              <Link key={t.href} href={t.href}
                    className={cx("whitespace-nowrap border-b-2 px-3 py-2 text-sm", active ? "border-primary font-medium text-primary" : "border-transparent text-muted hover:text-text")}>
                {t.label}
              </Link>
            );
          })}
        </nav>
      </header>
      <main className="mx-auto max-w-4xl space-y-4 p-4">{children}</main>
      <footer className="mx-auto max-w-4xl px-4 py-6 text-xs text-muted">
        Imboni prototype: not an officially approved government system. You only ever see your own information.
      </footer>
    </div>
  );
}
