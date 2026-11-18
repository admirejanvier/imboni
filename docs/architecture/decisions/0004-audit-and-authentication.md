# ADR 0004: Authentication and audit trail

**Status:** Accepted · **Date:** 2026-11-18

## Authentication

* **Session cookies** (HttpOnly, SameSite=Lax, Secure outside local dev,
  8-hour lifetime, end at browser close) with CSRF protection, including on the
  login endpoint itself. Credentials and tokens never sit in
  JavaScript-readable storage. Token authentication for the mobile app is a
  Phase 9 decision.
* **Argon2** password hashing; minimum length 12 plus Django's common/numeric
  password validators.
* **Login rate limit:** 5 attempts per minute per client. Failure responses do
  not reveal whether a username exists.
* `login()` rotates the session key, preventing session fixation.

## Audit trail

* `AuditLog` records actor (and a username snapshot), action, outcome
  (success / failure / denied), target, IP address, user agent and details.
* Recorded now: logins, failed logins, logouts, role grants and revocations
  (including denied attempts), and every geography change.
* **Append-only:** the model refuses updates and deletes, the admin is
  read-only, and actor foreign keys are `PROTECT` (accounts are deactivated,
  not deleted). **Before production**, the application database role must have
  `UPDATE`/`DELETE` revoked on `audit_auditlog`, and logs should be shipped to
  separate storage.
* The client IP is `REMOTE_ADDR` only; `X-Forwarded-For` will be trusted only
  once a known reverse proxy is configured (Phase 13).
