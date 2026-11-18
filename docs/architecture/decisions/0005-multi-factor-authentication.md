# ADR 0005: Multi-factor authentication for privileged roles

**Status:** Accepted · **Date:** 2026-11-18

## Decision

* **Method:** TOTP authenticator apps (RFC 6238, 6 digits, 30 s), plus 10
  single-use recovery codes. SMS codes are not used for privileged accounts
  (SIM-swap risk, and there is no approved SMS gateway yet).
* **Which accounts:** any user holding a role with `requires_mfa` (national,
  district and sector administrators, auditors, technical administrators).
  Anyone may enrol voluntarily.
* **Enforcement lives in the access policy, not the login screen.** A session
  that has not passed MFA gets *no capabilities* from `requires_mfa` roles; its
  other roles keep working. A user object that did not come through the
  MFA-aware authentication class is treated as unverified (fail closed).
* **Login flow:**
  1. `POST /auth/login/`. Without an enrolled device the user is logged in, and
     `/auth/me/` reports `mfa.action_needed = "enrol"`. With a device the user
     is *not* logged in; the session holds a 5-minute pending marker.
  2. `POST /auth/mfa/verify/` with a TOTP or recovery code completes the login
     and marks the session MFA-verified.
* **Enrolment:** `POST /auth/mfa/setup/` returns the secret and an
  `otpauth://` URI (the frontend renders it as a QR code);
  `POST /auth/mfa/confirm/` with a first code activates it and returns recovery
  codes once. Re-enrolment is refused while a device is active.
* **Protections:** secrets encrypted at rest (Fernet, `MFA_ENCRYPTION_KEY`);
  recovery codes stored as SHA-256 hashes; a time-step can never be reused
  (replay protection); 5 requests/minute throttle plus at most 5 wrong codes
  per pending login; every step audited.
* **Lost phone:** `manage.py reset_mfa <user> --reason "..."` (server access
  required, audited). An in-app, two-person reset workflow will replace it.

## Pending

* The Django admin console does not yet require MFA. Before any shared or
  production deployment, either enforce it there or restrict the console to
  technical maintenance on an internal network.
* `MFA_ENCRYPTION_KEY` must be held in a secrets manager in production and
  backed up: losing it invalidates every enrolled authenticator.
