import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.accounts.models import AccountType, User
from apps.audit.models import AuditLog

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
ME = "/api/v1/auth/me/"


def test_password_is_hashed(make_user):
    user = make_user()
    assert user.password != PASSWORD
    assert user.check_password(PASSWORD)


def test_login_returns_profile_with_scoped_roles(api, geo, make_user, grant):
    user = make_user("leader")
    grant(user, "village_leader", geo.village_b)
    response = api.post(LOGIN, {"username": "leader", "password": PASSWORD}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "leader"
    assert "password" not in body
    [assignment] = body["role_assignments"]
    assert assignment["role"] == "village_leader"
    assert assignment["scope"] == {"level": "village", "code": "92010101", "name": "Village B111"}
    assert AuditLog.objects.filter(action="auth.login", outcome="success", actor=user).exists()


def test_failed_login_is_generic_and_audited(api, make_user):
    make_user("realuser")
    wrong_password = api.post(LOGIN, {"username": "realuser", "password": "nope"}, format="json")
    unknown_user = api.post(LOGIN, {"username": "ghost", "password": "nope"}, format="json")
    assert wrong_password.status_code == unknown_user.status_code == 400
    assert wrong_password.json() == unknown_user.json()
    assert AuditLog.objects.filter(action="auth.login", outcome="failure").count() == 2


def test_inactive_user_cannot_log_in(api, make_user):
    make_user("gone", is_active=False)
    assert api.post(LOGIN, {"username": "gone", "password": PASSWORD}, format="json").status_code == 400


def test_login_is_rate_limited(api, make_user):
    make_user("target")
    codes = [api.post(LOGIN, {"username": "target", "password": "bad"}, format="json").status_code
             for _ in range(6)]
    assert codes[:5] == [400] * 5
    assert codes[5] == 429


def test_login_requires_csrf_token():
    client = APIClient(enforce_csrf_checks=True)
    response = client.post(LOGIN, {"username": "x", "password": "y"}, format="json")
    assert response.status_code == 403


def test_csrf_flow_allows_login(make_user):
    make_user("csrfuser")
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/v1/auth/csrf/")
    token = client.cookies["csrftoken"].value
    response = client.post(LOGIN, {"username": "csrfuser", "password": PASSWORD}, format="json",
                           HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200


def test_me_requires_authentication(api):
    assert api.get(ME).status_code == 401


def test_logout_ends_session(api, make_user):
    user = make_user()
    api.force_authenticate(user=None)
    api.login(username=user.username, password=PASSWORD)
    assert api.get(ME).status_code == 200
    assert api.post("/api/v1/auth/logout/").status_code == 204
    assert api.get(ME).status_code == 401


def test_citizen_accounts_cannot_get_admin_console_access(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.bulk_create([User(username="c1", account_type=AccountType.CITIZEN, is_staff=True)])


def test_audit_log_is_append_only(api, make_user):
    make_user("auditme")
    api.post(LOGIN, {"username": "auditme", "password": PASSWORD}, format="json")
    entry = AuditLog.objects.first()
    entry.action = "tampered"
    with pytest.raises(ValidationError):
        entry.save()
    with pytest.raises(ValidationError):
        entry.delete()


# --- geography API permissions -------------------------------------------------------
def test_geography_api_denies_users_without_capability(api, geo, make_user):
    api.force_authenticate(make_user())
    assert api.get("/api/v1/geography/districts/").status_code == 403


def test_geography_api_denies_technical_administrator(api, geo, make_user, grant):
    tech = make_user()
    grant(tech, "technical_administrator")
    api.force_authenticate(tech)
    assert api.get("/api/v1/geography/districts/").status_code == 403


def test_geography_api_lists_and_filters(api, geo, make_user, grant):
    leader = make_user()
    grant(leader, "village_leader", geo.village_b)
    api.force_authenticate(leader)

    districts = api.get("/api/v1/geography/districts/").json()
    assert {d["code"] for d in districts["results"]} == {"91", "92"}
    assert "id" in districts["results"][0] and "pk" not in districts["results"][0]

    sectors = api.get("/api/v1/geography/sectors/", {"district": "91"}).json()
    assert {s["code"] for s in sectors["results"]} == {"9101", "9102"}

    detail = api.get("/api/v1/geography/villages/92010101/")
    assert detail.status_code == 200
    assert detail.json()["cell"] == "920101"


def test_geography_api_hides_retired_units_unless_requested(api, geo, make_user, grant):
    import datetime

    from apps.geography.services import retire_unit

    retire_unit(geo.village_b, effective_date=datetime.date.today())
    leader = make_user()
    grant(leader, "village_leader", geo.villages[(1, 1, 1)])
    api.force_authenticate(leader)
    active = api.get("/api/v1/geography/villages/", {"cell": "920101"}).json()["results"]
    everything = api.get("/api/v1/geography/villages/", {"cell": "920101", "include_retired": "true"}).json()
    assert active == []
    assert [v["code"] for v in everything["results"]] == ["92010101"]
