# ADR 0010: Web frontend, offline outbox and mobile access

**Status:** Accepted · **Date:** 2026-11-18

## Frontend

* **Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4.** One app
  serves all five administrative levels and the resident portal; what a user
  sees follows their **capabilities** from `/auth/me/` (computed server-side,
  MFA-aware). Hiding a menu is convenience only: every call is authorised by
  the Django backend.
* **Same origin.** The browser talks only to the frontend origin; `/api` and
  `/admin` are proxied to Django (Next rewrites in development, nginx in
  production). Session cookies stay HttpOnly and SameSite; CSRF tokens are
  sent on unsafe requests.
* **Purpose of access is a first-class UI element.** Staff choose a declared
  purpose (top bar, kept per browser tab in sessionStorage); personal-data
  screens show nothing until one is chosen, and every request carries it.
* **Data is fetched client-side** (no server components touching personal
  data), so rendered HTML never contains personal records and can be cached
  as an app shell.

## Offline (PWA)

* `public/sw.js` caches only the app shell (pages, build assets, icon,
  manifest). **API responses are never cached.**
* Residents can prepare a service request or complaint offline. It is stored
  in an IndexedDB outbox with a `client_reference` UUID and sent when the
  connection returns. The server's idempotency makes retries safe. An item
  leaves the outbox only on a 2xx; a rejection keeps it with the reason until
  the user discards it. Items older than 14 days expire visibly.
* Staff screens do not work offline: no officer device stores citizen records.

## Mobile

* Bearer **device tokens** (`/auth/token/`) are ready for a native app:
  hashed at rest, 30-day expiry, revocable, MFA-aware.
* The **Flutter app is not built**: the Flutter SDK is not installed on the
  development machine. The installable PWA covers phones in the meantime.
