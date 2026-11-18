"""
Standard capabilities and roles. Idempotent: safe to run on every deployment.

Principle of least privilege: each role gets only what its administrative
duties need. National administrators configure the platform but do NOT read
individual citizen records; a separate national registry role does.
Removing a capability from a role here removes it in the database.
"""
from django.db import transaction

from apps.accounts.models import AccountType
from apps.geography.models import AdministrativeLevel as L

from .models import Capability, Role, Sensitivity as S

CAPABILITIES = {
    # Geography & platform
    "geography.view": ("View the administrative structure", S.STANDARD),
    "geography.manage": ("Create, rename and retire administrative units", S.STANDARD),
    "access.manage_assignments": ("Grant and revoke role assignments", S.STANDARD),
    "audit.view": ("Read audit and data-access records", S.SENSITIVE),
    "system.view_status": ("View technical system status", S.STANDARD),
    # Registry (Modules 1-2)
    "registry.view": ("View citizen and household records", S.PERSONAL),
    "registry.manage": ("Register citizens, manage households and residency", S.PERSONAL),
    "registry.view_identifiers": ("See full identity numbers (otherwise masked)", S.SENSITIVE),
    "registry.verify": ("Record identity/residence verification and life events", S.PERSONAL),
    "registry.request_correction": ("Request a correction to a citizen record", S.PERSONAL),
    "registry.approve_correction": ("Approve or reject record corrections", S.PERSONAL),
    "registry.resolve_duplicates": ("Review and merge duplicate records", S.PERSONAL),
    "registry.link_accounts": ("Link citizen self-service accounts to records", S.PERSONAL),
    # Services, documents, cases (Modules 3, 8)
    "services.view": ("View service requests", S.PERSONAL),
    "services.process": ("Act on service request workflow steps", S.PERSONAL),
    "services.submit_on_behalf": ("Submit a service request for a citizen", S.PERSONAL),
    "services.configure": ("Configure service types and workflows", S.STANDARD),
    "cases.view": ("View complaints and cases", S.PERSONAL),
    "cases.manage": ("Handle, assign, escalate and resolve cases", S.PERSONAL),
    "cases.view_sensitive": ("View sensitive cases (e.g. social protection)", S.SENSITIVE),
    # Sector modules (Modules 4-7, 9, 10, 14)
    "health.view": ("View health insurance verification records", S.SENSITIVE),
    "health.verify_mutuelle": ("Record Mutuelle coverage verification", S.SENSITIVE),
    "education.view": ("View education records and schools", S.PERSONAL),
    "education.verify": ("Record enrolment verification", S.PERSONAL),
    "social.view": ("View social protection referrals", S.SENSITIVE),
    "social.manage": ("Create and update social protection referrals", S.SENSITIVE),
    "payments.view": ("View payment references", S.PERSONAL),
    "payments.verify": ("Verify payment references and receipts", S.PERSONAL),
    "infrastructure.view": ("View infrastructure assets and issues", S.STANDARD),
    "infrastructure.manage": ("Register assets and manage infrastructure issues", S.STANDARD),
    "community.view": ("View community meetings and projects", S.STANDARD),
    "community.manage": ("Organise meetings, attendance and community projects", S.STANDARD),
    # Communication & reporting (Modules 12-13)
    "notifications.announce": ("Publish announcements in own area", S.STANDARD),
    "notifications.announce_emergency": ("Publish emergency announcements", S.STANDARD),
    "reports.view": ("View aggregated statistics for own area", S.STANDARD),
    "reports.export": ("Export aggregated statistics", S.STANDARD),
    "integrations.view_logs": ("View external integration logs", S.STANDARD),
}

LOCAL_BASE = [
    "geography.view", "registry.view", "registry.manage", "registry.request_correction",
    "registry.link_accounts", "services.view", "services.process", "services.submit_on_behalf",
    "cases.view", "cases.manage", "education.view", "payments.view", "infrastructure.view",
    "infrastructure.manage", "community.view", "community.manage", "notifications.announce", "reports.view",
]
CELL_EXTRA = [
    "registry.verify", "registry.approve_correction", "health.view", "health.verify_mutuelle",
    "education.verify", "social.view", "social.manage", "cases.view_sensitive", "payments.verify",
]
SECTOR_EXTRA = ["registry.view_identifiers", "registry.resolve_duplicates", "reports.export"]

ROLES = [
    # code, name, level, requires_mfa, capabilities
    ("national_administrator", "National administrator", L.NATIONAL, True,
     ["geography.view", "geography.manage", "access.manage_assignments", "services.configure",
      "infrastructure.view", "community.view", "notifications.announce", "notifications.announce_emergency",
      "reports.view", "reports.export", "integrations.view_logs"]),
    ("national_registry_officer", "National registry officer", L.NATIONAL, True,
     ["geography.view", "registry.view", "registry.view_identifiers", "registry.verify",
      "registry.resolve_duplicates", "registry.approve_correction"]),
    ("district_administrator", "District administrator", L.DISTRICT, True,
     ["geography.view", "access.manage_assignments", "registry.view", "registry.resolve_duplicates",
      "services.view", "services.process", "cases.view", "cases.manage", "education.view", "payments.view",
      "infrastructure.view", "infrastructure.manage", "community.view", "notifications.announce",
      "notifications.announce_emergency", "reports.view", "reports.export"]),
    ("sector_executive", "Sector executive secretary", L.SECTOR, True, LOCAL_BASE + CELL_EXTRA + SECTOR_EXTRA),
    ("cell_executive", "Cell executive secretary", L.CELL, False, LOCAL_BASE + CELL_EXTRA),
    ("village_leader", "Village leader (Umukuru w'Umudugudu)", L.VILLAGE, False, LOCAL_BASE),
    ("auditor", "Auditor", L.NATIONAL, True,
     ["geography.view", "audit.view", "registry.view", "services.view", "cases.view", "reports.view",
      "integrations.view_logs"]),
    # Deliberately has no access to citizen or audit data.
    ("technical_administrator", "Technical administrator", L.NATIONAL, True,
     ["system.view_status", "integrations.view_logs"]),
]


@transaction.atomic
def bootstrap_access() -> None:
    caps = {}
    for code, (description, sensitivity) in CAPABILITIES.items():
        caps[code], _ = Capability.objects.update_or_create(
            code=code, defaults={"description": description, "sensitivity": sensitivity}
        )
    for code, name, level, requires_mfa, cap_codes in ROLES:
        role, _ = Role.objects.update_or_create(
            code=code,
            defaults={"name": name, "level": level, "requires_mfa": requires_mfa,
                      "account_type": AccountType.STAFF, "is_active": True},
        )
        role.capabilities.set([caps[c] for c in sorted(set(cap_codes))])
