/**
 * Thin client for the Imboni API (same origin; proxied to Django).
 * - Sends the session cookie and the CSRF token on unsafe methods.
 * - Sends the declared data-access purpose when asked (personal-data endpoints).
 * - Turns DRF error bodies into readable messages.
 */

const CSRF_COOKIE = process.env.NEXT_PUBLIC_CSRF_COOKIE ?? "csrftoken";

export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, message: string, body: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

/** Thrown when the request never reached the server (offline, DNS, proxy down). */
export class NetworkError extends Error {}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

let csrfPromise: Promise<void> | null = null;
async function ensureCsrf() {
  if (readCookie(CSRF_COOKIE)) return;
  csrfPromise ??= fetch("/api/v1/auth/csrf/", { credentials: "same-origin" }).then(() => undefined);
  await csrfPromise;
  csrfPromise = null;
}

export function formatError(body: unknown): string {
  if (!body) return "Something went wrong.";
  if (typeof body === "string") return body;
  if (Array.isArray(body)) return body.map(formatError).join(" ");
  if (typeof body === "object") {
    const obj = body as Record<string, unknown>;
    if (obj.detail) return formatError(obj.detail);
    return Object.entries(obj)
      .map(([k, v]) => (k === "non_field_errors" ? formatError(v) : `${k.replaceAll("_", " ")}: ${formatError(v)}`))
      .join(" · ");
  }
  return String(body);
}

export type ApiOptions = {
  method?: string;
  body?: unknown;
  purpose?: string | null;
  params?: Record<string, string | number | boolean | undefined | null>;
  form?: FormData;
};

export async function api<T = unknown>(path: string, opts: ApiOptions = {}): Promise<T> {
  const method = (opts.method ?? (opts.body || opts.form ? "POST" : "GET")).toUpperCase();
  const url = new URL(path.startsWith("/") ? path : `/api/v1/${path}`, window.location.origin);
  for (const [k, v] of Object.entries(opts.params ?? {})) {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  }
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.purpose) headers["X-Imboni-Purpose"] = opts.purpose;
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    await ensureCsrf();
    const token = readCookie(CSRF_COOKIE);
    if (token) headers["X-CSRFToken"] = token;
  }
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }

  let res: Response;
  try {
    res = await fetch(url, { method, headers, body, credentials: "same-origin" });
  } catch {
    throw new NetworkError("No connection to the Imboni server.");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = text;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    if (res.status >= 502 && res.status <= 504) throw new NetworkError("The Imboni server is not reachable.");
    throw new ApiError(res.status, formatError(data), data);
  }
  return data as T;
}

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
