"use client";

import { useEffect } from "react";

import { Loading } from "@/components/ui";
import { useSession } from "@/lib/session";

export default function Home() {
  const { me, loading } = useSession();
  useEffect(() => {
    if (loading) return;
    window.location.replace(!me ? "/login" : me.account_type === "citizen" ? "/portal" : "/dashboard");
  }, [me, loading]);
  return <Loading label="Opening Imboni…" />;
}
