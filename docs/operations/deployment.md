# Deployment (staging / pilot)

> The Docker files were written on a machine without Docker and have **not
> been built or run yet**. Build and test them on a Docker host or in CI first.
> Production hosting must be chosen after the security, data-residency,
> capacity and disaster-recovery assessment required by the specification.

## Components

| Service | Image | Role |
|---|---|---|
| `gateway` | nginx 1.28 | TLS, HTTP→HTTPS, static files, blocks `/media/`, coarse rate limit |
| `backend` | built from `backend/Dockerfile` | Django + gunicorn, runs as unprivileged user |
| `db` | postgres 18 | primary database (not exposed outside the internal network) |

## Steps

1. `copy deploy\production.env.example deploy\production.env` and fill in
   every value (generate `DJANGO_SECRET_KEY` and `MFA_ENCRYPTION_KEY` freshly;
   keep both in a secrets manager and back up `MFA_ENCRYPTION_KEY`).
2. Put the TLS certificate and key in `deploy/tls/fullchain.pem` and `privkey.pem`.
3. `docker compose --env-file deploy/production.env up -d --build`
4. `docker compose exec backend python manage.py check --deploy`
5. Bootstrap: `bootstrap_access` runs automatically. Load the **official**
   administrative units (not the demo seed), create the first account, and
   grant `national_administrator` with `manage.py grant_role ... --reference "<appointment>"`.
6. Before any real data: revoke `UPDATE`/`DELETE` on `audit_auditlog` and
   `audit_dataaccesslog` from the application role, enable encrypted backups,
   restrict the Django admin to an internal network, and complete the privacy
   impact assessment (docs/compliance).

## Release checklist

- [ ] Full test suite green (`pytest`) against PostgreSQL
- [ ] `manage.py check --deploy` shows no security warnings except a deliberate HSTS-preload decision
- [ ] Backup taken **and restore-tested** (`manage.py backup_database`)
- [ ] Migrations reviewed; no data migration rewrites history tables
