"""Shared fixtures. All data here is synthetic."""
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.access.bootstrap import bootstrap_access
from apps.access.models import Role, RoleAssignment
from apps.accounts.models import AccountType, User
from apps.geography.models import Cell, District, Province, Sector, Village

PASSWORD = "correct-horse-battery-staple"


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()  # resets throttling counters between tests
    yield
    cache.clear()


@pytest.fixture
def roles(db):
    bootstrap_access()
    return {r.code: r for r in Role.objects.all()}


@pytest.fixture
def geo(db):
    """
    Two districts. District A has two sectors; each sector has two cells; each
    cell has two villages (8 villages in district A, 1 in district B).
    """
    province = Province.objects.create(code="9", name="Test Province")
    d_a = District.objects.create(code="91", name="District A", province=province)
    d_b = District.objects.create(code="92", name="District B", province=province)
    sectors, cells, villages = {}, {}, {}
    for s in (1, 2):
        sector = Sector.objects.create(code=f"91{s:02d}", name=f"Sector A{s}", district=d_a)
        sectors[s] = sector
        for c in (1, 2):
            cell = Cell.objects.create(code=f"{sector.code}{c:02d}", name=f"Cell A{s}{c}", sector=sector)
            cells[(s, c)] = cell
            for v in (1, 2):
                villages[(s, c, v)] = Village.objects.create(
                    code=f"{cell.code}{v:02d}", name=f"Village A{s}{c}{v}", cell=cell
                )
    s_b = Sector.objects.create(code="9201", name="Sector B1", district=d_b)
    c_b = Cell.objects.create(code="920101", name="Cell B11", sector=s_b)
    v_b = Village.objects.create(code="92010101", name="Village B111", cell=c_b)
    return SimpleNamespace(
        province=province, district_a=d_a, district_b=d_b,
        sectors=sectors, cells=cells, villages=villages,
        sector_b=s_b, cell_b=c_b, village_b=v_b,
    )


@pytest.fixture
def make_user(db):
    counter = {"n": 0}

    def _make(username=None, account_type=AccountType.STAFF, mfa_verified=True, **extra):
        """
        ``mfa_verified=True`` simulates a session that has passed MFA, so policy
        tests can exercise privileged roles. MFA behaviour itself is tested in
        test_mfa.py with real sessions.
        """
        counter["n"] += 1
        user = User.objects.create_user(
            username=username or f"user{counter['n']}", password=PASSWORD, account_type=account_type, **extra
        )
        user.mfa_verified = mfa_verified
        return user

    return _make


@pytest.fixture
def grant(roles):
    """Directly create an assignment (bypasses assigner checks; for test setup only)."""

    def _grant(user, role_code, unit=None, **extra):
        assignment = RoleAssignment(user=user, role=roles[role_code], **extra)
        assignment.set_scope(unit)
        assignment.full_clean()
        assignment.save()
        return assignment

    return _grant


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def make_citizen(db):
    """Create a synthetic citizen directly through the registry service (system actor)."""
    from apps.registry.services import register_citizen

    counter = {"n": 0}

    def _make(village, given_name=None, family_name="Testperson", **extra):
        counter["n"] += 1
        citizen, _ = register_citizen(actor=None, village=village,
                                      given_name=given_name or f"Synthetic{counter['n']}",
                                      family_name=family_name, **extra)
        return citizen

    return _make


@pytest.fixture
def officer(make_user, grant):
    """Create a staff user holding ``role`` in ``unit``."""

    def _officer(role, unit=None, **user_extra):
        user = make_user(**user_extra)
        grant(user, role, unit)
        return user

    return _officer


PURPOSE = {"HTTP_X_IMBONI_PURPOSE": "service_delivery"}
