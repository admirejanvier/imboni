"use client";

import { Inbox } from "@/components/inbox";
import { PageHeader } from "@/components/ui";

export default function NotificationsPage() {
  return (
    <>
      <PageHeader title="Notifications" subtitle="SMS delivery is simulated until an approved gateway is integrated." />
      <Inbox />
    </>
  );
}
