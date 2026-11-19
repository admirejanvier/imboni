# ADR 0002: Administrative geography model

**Status:** Accepted · **Date:** 2026-11-18

## Context

Every citizen, household, request and case will be located in a village, and
every staff permission is scoped to a unit. The hierarchy must be impossible
to corrupt and must keep its history through administrative reforms.

## Options considered

1. **One generic `AdministrativeUnit` table** with `level` and `parent`.
   Flexible, but the database cannot stop a village being parented by a
   district; that rule would live only in application code.
2. **One table per level** with a foreign key to the parent level. *(chosen)*

## Decision

* Tables `Province`, `District`, `Sector`, `Cell`, `Village`, each with a
  `PROTECT` foreign key to its parent. Provinces (incl. City of Kigali) are
  included because they are part of Rwanda's real structure; they are not one
  of the five dashboard levels.
* **Hierarchical codes:** a child's code must start with its parent's code
  (validated on save).
* **History:** units are never deleted (`PROTECT`) and never moved by editing
  their parent (validation rejects it). A reform retires the old unit
  (`valid_to`) and creates a successor. Every create/rename/retire writes an
  append-only `AdministrativeChange` with its legal reference, plus an audit
  record. A parent can only be retired after its children, and a child can
  never outlive its parent.
* **Uniqueness:** active names are unique within a parent (partial unique
  index); retired names may be reused.
* **Structure changes are a national function** (`geography.manage` at
  national scope).
* **Reading the structure:** unit names and codes are public reference data,
  so any user with `geography.view` may read the whole tree. Data *located in*
  the tree (citizens, households, cases) is scope-filtered by its own module.

## Deferred

* **Boundaries:** PostGIS is not part of the standard PostgreSQL installer.
  When it is installed (Stack Builder), add an `AdministrativeBoundary` table
  holding versioned `MultiPolygon` geometry per unit.
* **Official dataset (done 2026-11-19):** all 14,837 villages with official
  9-digit NISR codes are loaded from `backend/data/geography/rwanda_admin_units_nisr.csv`
  (source and checks in `backend/data/geography/README.md`). District codes are
  now the official 3-digit codes (e.g. 101 Nyarugenge). **Sector and cell names
  are pending:** the source has codes only, so they are labelled
  "Sector <code> (name pending)" until renamed from an official list.
* Transfer / merge / split operations (the change types exist; the services
  will be written when the first real reform needs them).
