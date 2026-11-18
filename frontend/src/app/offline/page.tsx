import Link from "next/link";

export const metadata = { title: "Offline" };

export default function OfflinePage() {
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div className="max-w-md rounded-2xl border border-border bg-surface p-6 text-center shadow-sm">
        <h1 className="text-xl font-semibold">You are offline</h1>
        <p className="mt-2 text-sm text-muted">
          Requests and complaints you prepare in the resident portal are kept on this device and sent automatically when
          you reconnect. Staff information is not available offline.
        </p>
        <Link href="/portal" className="mt-4 inline-block text-sm font-medium text-primary underline">Open the resident portal</Link>
      </div>
    </div>
  );
}
