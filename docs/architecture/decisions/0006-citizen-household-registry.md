# ADR 0006: Citizen and household registry

**Status:** Accepted · **Date:** 2026-11-18

## Decision

* Imboni keeps an **administrative coordination record**, not the national
  identity system of record. Identifiers (national ID, birth registration,
  passport, refugee ID) are references; an identifier (type + normalised
  value) can belong to only one record (database-enforced).
* **Residence is history.** `Citizen.village` is the current village and changes
  only through `move_citizen` / `move_household`, which close the open
  `ResidencyRecord` and open a new one. The **authority over the current
  village** records a move; this stops an officer elsewhere from pulling people
  into their area.
* **Households:** one active membership per citizen, one active head per
  household (partial unique indexes). Changes end memberships and create new
  ones, so composition history is never overwritten. A household whose last
  member leaves is dissolved.
* **Corrections** to identity fields need a request and approval by a
  *different* authorised person (DB check constraint), and are rejected if the
  record changed since the request.
* **Duplicates:** a fuzzy match (same birth date, similar names in either order,
  same sex) creates a `DuplicateCandidate` but does not block registration.
  Resolution needs `registry.resolve_duplicates` over both records' villages
  (sector level or above). Merging moves identifiers and contacts, ends the
  secondary's memberships and residency, and marks it `merged` with a pointer.
* **Privacy:** every personal-data read requires an `X-Imboni-Purpose` header
  and is written to `DataAccessLog`. Identifier values are masked unless the
  caller holds `registry.view_identifiers` (sector level and above, national
  registry officer). Citizen data is deliberately **not** in the Django admin.
* National administrators and technical administrators **cannot** read citizen
  records; a separate `national_registry_officer` role can.
