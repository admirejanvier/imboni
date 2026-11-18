# ADR 0007: Service workflows, cases, documents and notifications

**Status:** Accepted · **Date:** 2026-11-18

## Workflow engine

* A `ServiceType` points at a `ServiceWorkflow`: ordered `WorkflowStep`s, each
  decided at **one** administrative level. Requests pass only through the
  levels their workflow names.
* Only an officer holding the step's capability **at exactly that level**,
  covering the applicant's village, may act (`has_capability(..., at_level=)`).
  A sector officer cannot short-circuit a cell step.
* Actions: approve (next step or final approval), reject (reason required),
  refer (reason required; creates a `Referral`). Services whose `outcome` is
  `referral` **cannot be approved locally at the final step**: Imboni verifies
  and refers to the competent institution and never issues documents reserved
  to other institutions.
* Every action → append-only `RequestStatusHistory`, audit record,
  notifications to the applicant and to the officers of the next step.
* `client_reference` (UUID) makes submissions idempotent for offline clients.
* The seeded catalogue is **demonstration only** (`is_demo=True`).

## Documents

* PDF/PNG/JPEG only, verified by file signature (not extension or declared
  type); max 5 MB; SHA-256 recorded; stored under a random name in a private
  media directory; downloaded only through the permission-checked API (nginx
  returns 404 for `/media/`). Production: encrypted object storage.

## Cases (complaints, incidents, infrastructure, land, social protection)

* A case has a village and a *current level*. An officer may act if they hold
  `cases.manage` over the village at the current level **or wider**; after
  escalation, lower levels can still see but not act.
* Social protection cases are automatically sensitive and need
  `cases.view_sensitive` (cell level and above).
* Notes are internal by default; only public notes and visible events reach
  the reporter.

## Notifications

* In-app notifications are delivered; SMS and email go through pluggable
  backends. **No SMS gateway is integrated**: messages are marked `simulated`
  so nobody mistakes them for delivered messages.
* Announcements are published to an area (emergency needs a dedicated
  capability) and reach staff and linked citizens in and below that area.
