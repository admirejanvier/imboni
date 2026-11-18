"""Database append-only triggers, trigram search, device tokens, admin MFA, importer, retention."""
import datetime

import pyotp
import pytest
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from apps.accounts import mfa
from apps.audit.models import AuditLog
from apps.core.models import RetentionPolicy
from apps.geography.models import District, Village
from apps.notifications.models import Notification

from .conftest import PASSWORD, PURPOSE

pytestmark = pytest.mark.django_db


# --- append-only at database level ---------------------------------------------------------------------
@pytest.mark.parametrize("sql", [
    "UPDATE audit_auditlog SET action = 'tampered'",
    "DELETE FROM audit_auditlog",
])
def test_database_refuses_audit_tampering_even_with_raw_sql(sql):
    AuditLog.objects.create(action="original")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as c:
        c.execute(sql)
    assert AuditLog.objects.get().action == "original"


def test_trigram_index_exists():
    with connection.cursor() as c:
        c.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'citizen_search_name_trgm'")
        assert "gin_trgm_ops" in c.fetchone()[0]


# --- mobile device tokens ---------------------------------------------------------------------------------
def test_token_login_and_revoke(api, roles, geo, officer):
    leader = officer("village_leader", geo.village_b, username="mobileleader")
    r = api.post("/api/v1/auth/token/", {"username": "mobileleader", "password": PASSWORD,
                                         "device_name": "Test phone"}, format="json")
    assert r.status_code == 201, r.json()
    token = r.json()["token"]
    assert token.startswith("imb_")

    from rest_framework.test import APIClient

    mobile = APIClient()
    mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert mobile.get("/api/v1/auth/me/").json()["username"] == "mobileleader"
    assert mobile.get("/api/v1/registry/citizens/", **PURPOSE).status_code == 200
    assert mobile.post("/api/v1/auth/token/revoke/").status_code == 204
    assert mobile.get("/api/v1/auth/me/").status_code == 401
    assert leader.device_tokens.get().token_hash != token  # only the hash is stored


def test_token_requires_mfa_code_when_enrolled(api, roles, geo, officer):
    admin = officer("district_administrator", geo.district_a, username="mobileadmin")
    _, secret, _ = mfa.start_enrolment(admin)
    totp = pyotp.TOTP(secret)
    mfa.confirm_enrolment(admin, totp.now())
    base = {"username": "mobileadmin", "password": PASSWORD, "device_name": "Tablet"}
    assert api.post("/api/v1/auth/token/", base, format="json").json()["mfa_required"] is True
    ok = api.post("/api/v1/auth/token/", {**base, "code": totp.at(datetime.datetime.now().timestamp() + 30)},
                  format="json")
    assert ok.status_code == 201 and ok.json()["mfa_verified"] is True


def test_token_without_mfa_keeps_privileged_role_inactive(api, roles, geo, officer):
    officer("district_administrator", geo.district_a, username="nomfa")
    token = api.post("/api/v1/auth/token/", {"username": "nomfa", "password": PASSWORD, "device_name": "x"},
                     format="json").json()["token"]
    from rest_framework.test import APIClient

    mobile = APIClient()
    mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert mobile.get("/api/v1/geography/districts/").status_code == 403


def test_expired_token_rejected(api, roles, geo, officer):
    user = officer("village_leader", geo.village_b, username="old")
    token = api.post("/api/v1/auth/token/", {"username": "old", "password": PASSWORD, "device_name": "x"},
                     format="json").json()["token"]
    user.device_tokens.update(expires_at=timezone.now() - datetime.timedelta(seconds=1))
    from rest_framework.test import APIClient

    mobile = APIClient()
    mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert mobile.get("/api/v1/auth/me/").status_code == 401


# --- admin console requires MFA-verified session ---------------------------------------------------------------
def test_admin_console_requires_mfa(client, make_user):
    staff = make_user("consoleuser", is_staff=True, is_superuser=True)
    client.force_login(staff)
    assert client.get("/admin/").status_code == 302  # not MFA-verified -> sent to login
    session = client.session
    mfa.mark_session_verified(session)
    session.save()
    assert client.get("/admin/").status_code == 200


# --- geography import -------------------------------------------------------------------------------------------
CSV_HEADER = ("province_code,province_name,district_code,district_name,sector_code,sector_name,"
              "cell_code,cell_name,village_code,village_name\n")


def _csv(tmp_path, body):
    p = tmp_path / "units.csv"
    p.write_text(CSV_HEADER + body, encoding="utf-8")
    return str(p)


def test_import_dry_run_then_commit(tmp_path):
    path = _csv(tmp_path, "8,Imported Province,81,Imp District,8101,Imp Sector,810101,Imp Cell,81010101,Imp Village A\n"
                          "8,Imported Province,81,Imp District,8101,Imp Sector,810101,Imp Cell,81010102,Imp Village B\n")
    call_command("import_geography", path)
    assert not District.objects.filter(code="81").exists()  # dry run wrote nothing
    call_command("import_geography", path, "--commit", "--legal-reference", "Test list v1")
    assert Village.objects.filter(code__startswith="810101").count() == 2
    call_command("import_geography", path, "--commit", "--legal-reference", "Test list v1")  # idempotent
    assert Village.objects.filter(code__startswith="810101").count() == 2


def test_import_conflict_aborts_everything(tmp_path):
    call_command("import_geography", _csv(tmp_path, "8,P,81,D,8101,S,810101,C,81010101,V\n"), "--commit",
                 "--legal-reference", "v1")
    bad = _csv(tmp_path, "8,P,81,D,8101,S,810101,C,81010102,New village\n"
                         "8,P,81,D RENAMED,8101,S,810101,C,81010103,Other\n")
    with pytest.raises(CommandError):
        call_command("import_geography", bad, "--commit", "--legal-reference", "v2")
    assert not Village.objects.filter(code="81010102").exists()  # all-or-nothing


# --- retention ----------------------------------------------------------------------------------------------------
def test_retention_skips_drafts_and_deletes_when_final(make_user):
    user = make_user()
    old = Notification.objects.create(recipient=user, title="old", body="b")
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - datetime.timedelta(days=400))
    Notification.objects.create(recipient=user, title="new", body="b")
    RetentionPolicy.objects.create(resource="notifications.notification", retention_days=365,
                                   action_after="delete", legal_basis="test", is_draft=True)
    call_command("apply_retention", "--commit")
    assert Notification.objects.count() == 2  # draft policy not applied
    RetentionPolicy.objects.update(is_draft=False)
    call_command("apply_retention")  # dry run
    assert Notification.objects.count() == 2
    call_command("apply_retention", "--commit")
    assert list(Notification.objects.values_list("title", flat=True)) == ["new"]
