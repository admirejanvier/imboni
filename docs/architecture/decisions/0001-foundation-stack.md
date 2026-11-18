# ADR 0001: Foundation stack and project structure

**Status:** Accepted · **Date:** 2026-11-18

## Decision

* **One Django project** (`backend/`) containing every module as a Django app
  under `apps/`. Administrative levels are *data* (roles and scopes), not
  separate applications, so national, district, sector, cell and village
  dashboards all use one database, one identity system and one API.
* **Django 5.2 LTS** (security support until April 2028) rather than the
  newest feature release; a public-sector platform values a long support window.
* **PostgreSQL only**, including in tests. No SQLite fallback, so constraint
  and query behaviour in tests matches production.
* **Settings split** into `base` / `dev` / `test`; secrets come only from the
  environment or an uncommitted `.env`.
* **Internal integer keys, public UUIDs.** API responses expose `public_id`
  (as `id`) or administrative codes, never database primary keys.
* **Deferred infrastructure:** Redis, Celery, object storage, Docker, PostGIS
  and the Next.js frontend are added when a phase actually needs them.

## Consequences

Contributors need a local PostgreSQL server. `scripts/setup_dev_db.ps1`
creates the role and database.
