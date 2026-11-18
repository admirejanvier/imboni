"""Phase 12: cross-cutting security and compliance regression tests."""
import pytest

from apps.audit.models import DataAccessLog
from apps.core.models import RetentionPolicy, bootstrap_retention

from .conftest import PURPOSE

pytestmark = pytest.mark.django_db

# Every endpoint that lists personal data must demand a purpose and log the access.
PERSONAL_LIST_ENDPOINTS = [
    "/api/v1/registry/citizens/",
    "/api/v1/registry/households/",
    "/api/v1/services/requests/",
    "/api/v1/cases/",
    "/api/v1/social/referrals/",
    "/api/v1/payments/references/",
]


@pytest.fixture
def sector_officer(roles, geo, officer):
    return officer("sector_executive", geo.sectors[1])


@pytest.mark.parametrize("url", PERSONAL_LIST_ENDPOINTS)
def test_personal_lists_require_purpose_and_are_logged(api, sector_officer, url):
    api.force_authenticate(sector_officer)
    assert api.get(url).status_code == 400, f"{url} accepted a request without a purpose"
    assert api.get(url, **PURPOSE).status_code == 200
    assert DataAccessLog.objects.filter(actor=sector_officer, purpose="service_delivery").exists()


@pytest.mark.parametrize("payload", ["' OR 1=1 --", "%' ; DROP TABLE registry_citizen; --", "\x00", "a" * 5000])
def test_hostile_search_input_is_harmless(api, sector_officer, make_citizen, geo, payload):
    make_citizen(geo.villages[(1, 1, 1)])
    api.force_authenticate(sector_officer)
    r = api.get("/api/v1/registry/citizens/", {"search": payload}, **PURPOSE)
    assert r.status_code in (200, 400)  # never a 500
    if r.status_code == 200 and payload.replace("\x00", "").strip():
        assert r.json()["count"] == 0  # injection text matches nobody (a stripped-empty search lists all in scope)


def test_mass_assignment_cannot_escalate_citizen_account(api, geo):
    from apps.accounts.models import User

    r = api.post("/api/v1/portal/register/", {
        "username": "sneaky", "password": "a-long-synthetic-pass", "phone": "0788000111",
        "national_id": "1199080011112222", "given_name": "S", "family_name": "T", "date_of_birth": "1990-01-01",
        "village_code": geo.village_b.code, "is_staff": True, "is_superuser": True, "account_type": "staff",
    }, format="json")
    assert r.status_code == 201
    u = User.objects.get(username="sneaky")
    assert (u.account_type, u.is_staff, u.is_superuser) == ("citizen", False, False)


def test_registration_is_rate_limited(api, geo):
    codes = []
    for i in range(11):
        codes.append(api.post("/api/v1/portal/register/", {"username": f"bot{i:03d}"}, format="json").status_code)
    assert codes[-1] == 429


def test_errors_do_not_leak_internals(api, sector_officer):
    api.force_authenticate(sector_officer)
    r = api.get("/api/v1/registry/citizens/not-a-uuid/", **PURPOSE)
    assert r.status_code == 404
    assert "Traceback" not in r.content.decode()


def test_retention_policies_are_seeded_as_drafts(db):
    bootstrap_retention()
    assert RetentionPolicy.objects.count() >= 5
    assert not RetentionPolicy.objects.filter(is_draft=False).exists()


def test_prod_settings_are_hardened(monkeypatch):
    import importlib

    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "imboni.example.invalid")
    prod = importlib.import_module("config.settings.prod")
    importlib.reload(prod)
    assert prod.DEBUG is False
    assert prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE and prod.SECURE_SSL_REDIRECT
    assert prod.SECURE_HSTS_SECONDS >= 31536000
    assert prod.SESSION_COOKIE_NAME.startswith("__Host-")


def test_citizen_data_not_exposed_in_admin_console():
    from django.contrib import admin

    from apps.registry.models import Citizen, CitizenIdentifier, Household

    for model in (Citizen, CitizenIdentifier, Household):
        assert model not in admin.site._registry
