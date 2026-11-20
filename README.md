# Imboni

**One Nation. One Platform. Connected Communities.**

Imboni is a *proposed* integrated citizen-administration and public-service
coordination platform connecting Rwanda's national, district, sector (Umurenge),
cell (Akagari) and village (Umudugudu) administrations with citizens and households.

> Imboni is not an officially approved government system. Production
> deployment, official data access and institutional integrations require
> government authorisation, agreements and legal review. Development uses
> synthetic data only.

## Status (backend)

| Phase | Scope | State |
|---|---|---|
| 1 | Environment, Django + PostgreSQL, structure, custom user | Done |
| 2 | Administrative geography with history | Done: all 14,837 official villages loaded (NISR codes); sector/cell names and PostGIS boundaries pending |
| 3 | Auth, roles, area scopes, audit, MFA | Done (MFA on Django admin console pending) |
| 4 | Citizen & household registry, residency, verification, corrections, duplicates | Done |
| 5 | REST API, role management, audit API, OpenAPI docs | Done |
| 6 | Next.js frontend, level-adaptive dashboards, resident portal, PWA offline outbox | Done (production build clean, 29/29 end-to-end checks; visual review pending) |
| 7 | Service workflows, documents, referrals, cases, notifications | Done |
| 8 | Health/Mutuelle, education, social protection, payments, infrastructure, community | Done |
| 9 | Citizen portal, offline-safe submissions, mobile device tokens | Done (**Flutter app not built**: SDK not installed) |
| 10 | Aggregated reports, breakdowns, CSV export | Done (GIS maps pending PostGIS) |
| 11 | Integration framework with manual fallbacks | Framework done; **no real integration** (needs agreements + real APIs) |
| 12 | Security/compliance tests, prod settings, backup & restore test, perf probe | Done (independent security review, UAT, legal PIA pending) |
| 13 | Docker, compose stack, nginx gateway, ops docs | Written, **not built or run** (no Docker on dev machine) |

**Tests:** 170 backend tests passing against PostgreSQL 18 (`backend/tests/`); frontend type-check, lint and production build clean.

## Start it (Windows)

Double-click **`Start Imboni.bat`** in the project folder. It opens two server
windows (backend and frontend) and then the browser at http://localhost:3000.
To stop Imboni, close the two server windows. Works without internet except
the infrastructure map tiles.

## Try it locally (manual)

```powershell
# terminal 1: backend
cd backend; .\.venv\Scripts\python.exe manage.py runserver
# terminal 2: frontend
cd frontend; npm run dev
# once: synthetic demo accounts (passwords printed once)
cd backend; .\.venv\Scripts\python.exe manage.py create_demo_users --i-understand-this-is-synthetic
```

Open http://localhost:3000. `demo_village` and `demo_cell` work straight away;
`demo_sector` and `demo_district` must first set up an authenticator app
(their roles stay inactive until then); `demo_resident` opens the resident portal.

## Layout

```
backend/
  config/settings/     base, dev, test, prod
  apps/core/           base models, health, errors, backup/restore, retention, demo seeding
  apps/geography/      provinces → districts → sectors → cells → villages; area helpers
  apps/accounts/       user model, session login, MFA (TOTP + recovery codes)
  apps/access/         capabilities, roles, scoped assignments, THE access policy
  apps/audit/          audit log, data-access log (purpose-bound), audit API
  apps/registry/       citizens, identifiers, households, residency, corrections, duplicates
  apps/services/       service catalogue, workflow engine, documents, referrals
  apps/cases/          complaints & cases with escalation
  apps/notifications/  in-app/SMS/email notifications, announcements
  apps/integrations/   external-system slots (all unconfigured), call logging
  apps/health/         Mutuelle verification ("unknown" is never "unpaid")
  apps/education/      schools, enrolment verification
  apps/social/         social protection programme referrals (sensitive)
  apps/payments/       payment references & receipt verification (no money handling)
  apps/infrastructure/ assets, issue reporting (Workflow D), maintenance history
  apps/community/      meetings, attendance, community projects
  apps/portal/         citizen self-service, account linking, offline sync status
  apps/reports/        aggregated statistics with small-cell suppression
frontend/              Next.js 16 app: staff dashboards + resident portal (PWA)
deploy/                nginx config, production env template
docs/                  architecture decisions, operations, compliance
docker-compose.yml     staging/pilot stack (untested)
```

## Local setup (Windows)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # set DJANGO_SECRET_KEY, DB_PASSWORD, MFA_ENCRYPTION_KEY
powershell -ExecutionPolicy Bypass -File ..\scripts\setup_dev_db.ps1
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_access
.\.venv\Scripts\python.exe manage.py bootstrap_services                 # DEMO service catalogue
.\.venv\Scripts\python.exe manage.py import_geography data\geography\rwanda_admin_units_nisr.csv --commit --legal-reference "NISR catalogue 69"
.\.venv\Scripts\python.exe manage.py seed_demo_people 3000 --i-understand-this-is-synthetic
.\.venv\Scripts\python.exe manage.py runserver
```

* API docs (after signing in): http://127.0.0.1:8000/api/v1/docs/
* Tests: `.\.venv\Scripts\python.exe -m pytest`
* Backup with restore test: `.\.venv\Scripts\python.exe manage.py backup_database`

## Key rules (enforced in the backend, covered by tests)

* Access = capability × role × administrative area; deny by default; superuser flag grants no data.
* Privileged roles are inactive in a session until MFA is passed.
* Every personal-data read needs an `X-Imboni-Purpose` header and is logged.
* Workflow steps are decided only at their own level, by the authority covering the applicant.
* Imboni verifies and refers; it never issues documents reserved for other institutions.
* An unavailable verification is **unknown**, never unpaid / not enrolled (DB constraints).
* Corrections and payment verification need a second person (DB constraints).
* Citizens see only their own data; accounts are linked only after in-person confirmation.
* Reports are aggregated with small-cell suppression.

## API map (`/api/v1/`)

`auth/` · `access/` · `audit/` · `geography/` · `registry/` · `services/` · `cases/` ·
`notifications/` · `integrations/` · `health/` · `education/` · `social/` · `payments/` ·
`infrastructure/` · `community/` · `portal/` · `reports/` · `health/` (liveness at `/api/v1/health/`) ·
`schema/` + `docs/` (OpenAPI). Full, browsable reference at `/api/v1/docs/`.
