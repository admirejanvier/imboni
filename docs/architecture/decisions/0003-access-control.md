# ADR 0003: Role-based access control with administrative scope

**Status:** Accepted · **Date:** 2026-11-18

## Decision

* **Capability** (`geography.view`, `audit.view`, ...) is the unit of
  permission, tagged with a sensitivity (standard / personal / sensitive).
* **Role** bundles capabilities and is held at exactly one administrative
  level (e.g. `village_leader` at village level).
* **RoleAssignment** = user + role + scope unit + validity period +
  appointment reference + who granted it + revocation details.
  The specification lists `user_role_assignments` and `user_scope_assignments`
  separately; they are combined here so a permission can never exist without an
  area. A database check constraint guarantees that exactly the foreign key
  matching the level is set.
* **One policy module** (`apps/access/policy.py`) makes every decision:
  * deny by default;
  * a national assignment covers all units; any other assignment covers its own
    unit and its descendants, never siblings or ancestors;
  * revoked, expired, not-yet-valid assignments and inactive users grant nothing;
  * `scope_filter()` narrows querysets; `has_capability()` checks one object.
* **`is_superuser` / `is_staff` are ignored by the policy.** They only control
  the Django admin console. The technical administrator role holds only
  `system.view_status` and therefore cannot read citizen or audit data.
* **Granting roles** goes through `services.assign_role`, which requires
  `access.manage_assignments` covering the target unit, forbids
  self-assignment, and audits both successes and denials. The admin console
  shows assignments read-only. The `grant_role` management command exists only
  to bootstrap the first national administrator and is audited.
* **Citizens** hold no staff roles (enforced). Their access to their own
  records will be ownership-based (Phase 4/9).

## Pending

* ~~MFA~~: done, see ADR 0005. Roles with `requires_mfa` grant nothing in a
  session that has not passed MFA.
* **Purpose of access** (legal basis per request) will be added with the
  citizen registry, together with data-access logging.
