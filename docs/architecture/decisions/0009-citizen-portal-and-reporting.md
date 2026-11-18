# ADR 0009: Citizen portal, offline support and reporting

**Status:** Accepted · **Date:** 2026-11-18

## Citizen portal

* Citizens self-register, but the account is **not linked automatically**.
  An officer covering the claimed village confirms identity in person; the
  record's national ID (and birth date, if recorded) must match the claim.
* Every portal endpoint derives data from `request.user.citizen_record`; no
  parameter can address another person. Household view shows members' names
  and relationships only. Internal case notes never reach citizens.
* Citizens hold no staff roles (DB-enforced), so all staff endpoints refuse them.

## Offline (server side)

* Submissions carry a client-generated `client_reference`; re-sending returns
  the original (200) instead of creating a duplicate. `/portal/sync/status/`
  tells a client which queued items the server already holds, so a failed
  sync never silently loses a request. The PWA/IndexedDB client is Phase 6/9
  frontend work.

## Reporting

* Aggregates only. Small-cell suppression: counts 1–4 in personal-data
  categories are reported as "<5". Health figures appear only with `health.view`.
* A user sees reports for their own scope (default) or any unit inside it;
  breakdown rows compare child units; CSV export needs `reports.export` and is audited.

## Not yet done

* Mobile (Flutter) app and token authentication for it.
* Trigram index (`pg_trgm`) for name search at national scale.
