# ADR 0008: Sector modules and external integrations

**Status:** Accepted · **Date:** 2026-11-18

## Integrations (Phase 11)

* Imboni does **not** invent government APIs. `KNOWN_SYSTEMS` lists named
  slots (Mutuelle/RSSB, IremboGov, NIDA, education, land, IMIBEREHO, SMS,
  payments). Each stays `not_configured` until an approved provider class is
  written against the institution's real, documented API under a data-sharing
  agreement and registered in `IMBONI_INTEGRATIONS`.
* `providers.call()` never raises to callers: failures return `unavailable`.
  Every call is logged (`IntegrationLog`) with the subject's identifier stored
  only as a salted hash.
* Where no integration exists, modules use a **clearly labelled manual
  process** (officer inspected a receipt or letter; referral recorded by hand).

## The "unknown is not negative" rule

* **Mutuelle:** `unpaid` can only be stored from an integration answer that
  carries a reference (database check constraint). Manual inspection can only
  conclude `paid` (receipt seen) or `unknown`. Failed or missing integrations
  yield `unknown` with an explanation.
* **Education:** `not_enrolled` (like `enrolled`) needs a reference; otherwise `unknown`.

## Modules

* **Social protection:** programme referrals per household with a strict
  status machine; sensitive (`social.*`, cell level and above). Eligibility
  stays with the administering institution.
* **Payments:** Imboni issues payment *references* and records receipt
  verification by a second person (DB four-eyes constraint). It does not
  collect or process money.
* **Infrastructure:** assets with coordinates validated against Rwanda's
  bounding box; problems are cases linked to the asset (Workflow D);
  `MaintenanceRecord` keeps status history. PostGIS later.
* **Community:** meetings (Inteko z'Abaturage, Umuganda), attendance for
  residents of the meeting's area only, projects with progress history.
* **Land:** land matters are cases (`land_dispute`) or referral service types
  carrying the parcel UPI *as stated*; Imboni does not replace land registration.
