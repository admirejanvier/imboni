import datetime

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.access import policy
from apps.access.models import RoleAssignment
from apps.access.services import assign_role, revoke_assignment
from apps.accounts.models import AccountType
from apps.audit.models import AuditLog
from apps.geography.models import Village

pytestmark = pytest.mark.django_db

VILLAGE_PATHS = {
    "province": "cell__sector__district__province",
    "district": "cell__sector__district",
    "sector": "cell__sector",
    "cell": "cell",
    "village": "pk",
}


# --- has_capability: area containment ------------------------------------------
def test_village_leader_covers_only_own_village(geo, make_user, grant):
    leader = make_user()
    own = geo.villages[(1, 1, 1)]
    grant(leader, "village_leader", own)
    assert policy.has_capability(leader, "geography.view", own)
    assert not policy.has_capability(leader, "geography.view", geo.villages[(1, 1, 2)])  # sibling
    assert not policy.has_capability(leader, "geography.view", geo.cells[(1, 1)])  # parent
    assert not policy.has_capability(leader, "geography.view", None)  # national


def test_sector_executive_covers_descendants_only(geo, make_user, grant):
    officer = make_user()
    grant(officer, "sector_executive", geo.sectors[1])
    assert policy.has_capability(officer, "geography.view", geo.villages[(1, 2, 2)])
    assert policy.has_capability(officer, "geography.view", geo.cells[(1, 2)])
    assert not policy.has_capability(officer, "geography.view", geo.villages[(2, 1, 1)])
    assert not policy.has_capability(officer, "geography.view", geo.district_a)


def test_national_role_covers_everything(geo, make_user, grant):
    admin = make_user()
    grant(admin, "national_administrator")
    assert policy.has_capability(admin, "geography.manage", None)
    assert policy.has_capability(admin, "geography.manage", geo.village_b)


def test_capability_not_in_role_is_denied(geo, make_user, grant):
    leader = make_user()
    grant(leader, "village_leader", geo.village_b)
    assert not policy.has_capability(leader, "geography.manage", geo.village_b)


def test_superuser_flag_grants_no_data_access(geo, make_user):
    root = make_user(is_superuser=True, is_staff=True)
    assert not policy.holds_capability(root, "geography.view")
    assert not policy.has_capability(root, "audit.view", None)


def test_technical_administrator_cannot_read_audit_or_data(make_user, grant):
    tech = make_user()
    grant(tech, "technical_administrator")
    assert policy.holds_capability(tech, "system.view_status")
    assert not policy.holds_capability(tech, "audit.view")
    assert not policy.holds_capability(tech, "geography.view")


def test_revoked_expired_future_and_inactive_assignments_grant_nothing(geo, make_user, grant):
    now = timezone.now()
    village = geo.village_b

    revoked = make_user()
    grant(revoked, "village_leader", village, revoked_at=now)

    expired = make_user()
    grant(expired, "village_leader", village, valid_from=now - datetime.timedelta(days=10),
          valid_until=now - datetime.timedelta(days=1))

    future = make_user()
    grant(future, "village_leader", village, valid_from=now + datetime.timedelta(days=1))

    inactive = make_user()
    grant(inactive, "village_leader", village)
    inactive.is_active = False
    inactive.save()

    for user in (revoked, expired, future, inactive):
        assert not policy.has_capability(user, "geography.view", village), user.username


# --- scope_filter ----------------------------------------------------------------
def test_scope_filter_by_level(geo, make_user, grant):
    qs = Village.objects.all()

    nobody = make_user()
    assert policy.scope_filter(nobody, "geography.view", qs, VILLAGE_PATHS).count() == 0

    leader = make_user()
    grant(leader, "village_leader", geo.villages[(1, 1, 1)])
    assert list(policy.scope_filter(leader, "geography.view", qs, VILLAGE_PATHS)) == [geo.villages[(1, 1, 1)]]

    sector = make_user()
    grant(sector, "sector_executive", geo.sectors[2])
    assert policy.scope_filter(sector, "geography.view", qs, VILLAGE_PATHS).count() == 4

    district = make_user()
    grant(district, "district_administrator", geo.district_a)
    assert policy.scope_filter(district, "geography.view", qs, VILLAGE_PATHS).count() == 8

    national = make_user()
    grant(national, "national_administrator")
    assert policy.scope_filter(national, "geography.view", qs, VILLAGE_PATHS).count() == 9


def test_scope_filter_unions_multiple_assignments(geo, make_user, grant):
    user = make_user()
    grant(user, "village_leader", geo.villages[(1, 1, 1)])
    grant(user, "cell_executive", geo.cell_b)
    result = policy.scope_filter(user, "geography.view", Village.objects.all(), VILLAGE_PATHS)
    assert set(result) == {geo.villages[(1, 1, 1)], geo.village_b}


def test_scope_filter_ignores_levels_wider_than_model(geo, make_user, grant):
    # A cell officer has no district-level path for villages-of-cell style lookups
    officer = make_user()
    grant(officer, "cell_executive", geo.cells[(1, 1)])
    paths = {"province": "cell__sector__district__province", "district": "cell__sector__district"}
    assert policy.scope_filter(officer, "geography.view", Village.objects.all(), paths).count() == 0


# --- assignment integrity ----------------------------------------------------------
def test_database_rejects_mismatched_scope_shape(geo, make_user, roles):
    user = make_user()
    with pytest.raises(IntegrityError), transaction.atomic():
        RoleAssignment.objects.create(
            user=user, role=roles["village_leader"], level="village", district=geo.district_a
        )


def test_role_must_be_held_at_its_level(geo, make_user, roles):
    user = make_user()
    with pytest.raises(ValidationError):
        assign_role(assigned_by=None, user=user, role=roles["village_leader"], unit=geo.sectors[1])


def test_citizen_cannot_hold_staff_role(geo, make_user, roles):
    citizen = make_user(account_type=AccountType.CITIZEN)
    with pytest.raises(ValidationError):
        assign_role(assigned_by=None, user=citizen, role=roles["village_leader"], unit=geo.village_b)


def test_cannot_assign_in_retired_unit(geo, make_user, roles):
    from apps.geography.services import retire_unit

    retire_unit(geo.village_b, effective_date=datetime.date.today())
    with pytest.raises(ValidationError):
        assign_role(assigned_by=None, user=make_user(), role=roles["village_leader"], unit=geo.village_b)


# --- assign / revoke services ------------------------------------------------------
def test_district_admin_assigns_within_district_only(geo, make_user, grant, roles):
    district_admin = make_user()
    grant(district_admin, "district_administrator", geo.district_a)
    target = make_user()

    assignment = assign_role(assigned_by=district_admin, user=target, role=roles["village_leader"],
                             unit=geo.villages[(2, 2, 2)], reference="Letter 12/2026")
    assert assignment.assigned_by == district_admin
    assert AuditLog.objects.filter(action="access.assign_role", outcome="success", actor=district_admin).exists()

    with pytest.raises(PermissionDenied):
        assign_role(assigned_by=district_admin, user=target, role=roles["village_leader"], unit=geo.village_b)
    with pytest.raises(PermissionDenied):
        assign_role(assigned_by=district_admin, user=target, role=roles["auditor"], unit=None)
    assert AuditLog.objects.filter(action="access.assign_role", outcome="denied").count() == 2


def test_self_assignment_is_denied(make_user, grant, roles):
    admin = make_user()
    grant(admin, "national_administrator")
    with pytest.raises(PermissionDenied):
        assign_role(assigned_by=admin, user=admin, role=roles["auditor"])


def test_revocation_requires_reason_and_ends_access(geo, make_user, grant):
    admin = make_user()
    grant(admin, "national_administrator")
    leader = make_user()
    assignment = grant(leader, "village_leader", geo.village_b)

    with pytest.raises(ValueError):
        revoke_assignment(revoked_by=admin, assignment=assignment, reason="  ")
    revoke_assignment(revoked_by=admin, assignment=assignment, reason="Term ended")
    assert not policy.has_capability(leader, "geography.view", geo.village_b)
    assert AuditLog.objects.filter(action="access.revoke_role", actor=admin).exists()
