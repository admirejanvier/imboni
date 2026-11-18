import time

import pyotp
import pytest
from django.core.management import call_command

from apps.access import policy
from apps.accounts import mfa
from apps.accounts.models import MfaDevice, MfaRecoveryCode
from apps.audit.models import AuditLog

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
VERIFY = "/api/v1/auth/mfa/verify/"
SETUP = "/api/v1/auth/mfa/setup/"
CONFIRM = "/api/v1/auth/mfa/confirm/"
ME = "/api/v1/auth/me/"
DISTRICTS = "/api/v1/geography/districts/"


def enrol(user) -> pyotp.TOTP:
    """Enrol and confirm a device using the current time-step. Returns the TOTP generator."""
    _, secret, _ = mfa.start_enrolment(user)
    totp = pyotp.TOTP(secret)
    assert mfa.confirm_enrolment(user, totp.now()) is not None
    return totp


def next_code(totp: pyotp.TOTP) -> str:
    """A code for the next time-step (accepted, and never the one used at enrolment)."""
    return totp.at(time.time() + 30)


# --- policy ------------------------------------------------------------------------
def test_privileged_role_inactive_without_mfa(geo, make_user, grant):
    admin = make_user(mfa_verified=False)
    grant(admin, "national_administrator")
    assert not policy.has_capability(admin, "geography.manage", None)
    admin.mfa_verified = True
    assert policy.has_capability(admin, "geography.manage", None)


def test_non_privileged_role_works_without_mfa(geo, make_user, grant):
    leader = make_user(mfa_verified=False)
    grant(leader, "village_leader", geo.village_b)
    assert policy.has_capability(leader, "geography.view", geo.village_b)


def test_user_object_without_mfa_attribute_fails_closed(geo, make_user, grant):
    from apps.accounts.models import User

    admin = make_user()
    grant(admin, "national_administrator")
    fresh = User.objects.get(pk=admin.pk)  # no mfa_verified attribute
    assert not policy.holds_capability(fresh, "geography.view")


# --- enrolment ------------------------------------------------------------------------
def test_enrolment_flow_activates_privileged_role(api, geo, make_user, grant):
    officer = make_user("district_officer")
    grant(officer, "district_administrator", geo.district_a)

    body = api.post(LOGIN, {"username": "district_officer", "password": PASSWORD}, format="json").json()
    assert body["mfa"]["action_needed"] == "enrol"
    assert body["role_assignments"][0]["active_in_session"] is False
    assert api.get(DISTRICTS).status_code == 403  # privileged role inactive

    setup = api.post(SETUP).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/Imboni:district_officer")
    totp = pyotp.TOTP(setup["secret"])

    assert api.post(CONFIRM, {"code": "000000"}, format="json").status_code == 400
    confirmed = api.post(CONFIRM, {"code": totp.now()}, format="json")
    assert confirmed.status_code == 200
    assert len(confirmed.json()["recovery_codes"]) == 10

    me = api.get(ME).json()
    assert me["mfa"] == {"enrolled": True, "verified_in_session": True, "required_by_roles": True,
                         "action_needed": None}
    assert api.get(DISTRICTS).status_code == 200
    assert AuditLog.objects.filter(action="auth.mfa.enrol_confirmed", outcome="success").exists()


def test_setup_refused_when_already_enrolled(api, make_user):
    user = make_user("enrolled")
    enrol(user)
    api.force_authenticate(user)
    assert api.post(SETUP).status_code == 409


def test_secret_is_encrypted_and_recovery_codes_hashed(make_user):
    user = make_user()
    _, secret, _ = mfa.start_enrolment(user)
    codes = mfa.confirm_enrolment(user, pyotp.TOTP(secret).now())
    device = MfaDevice.objects.get(user=user)
    assert secret not in device.encrypted_secret
    stored = set(MfaRecoveryCode.objects.filter(user=user).values_list("code_hash", flat=True))
    assert not stored & set(codes)


# --- two-step login ---------------------------------------------------------------------
def test_login_with_mfa_requires_second_step(api, geo, make_user, grant):
    admin = make_user("natadmin")
    grant(admin, "national_administrator")
    totp = enrol(admin)

    step1 = api.post(LOGIN, {"username": "natadmin", "password": PASSWORD}, format="json")
    assert step1.json() == {"mfa_required": True}
    assert api.get(ME).status_code == 401  # not logged in yet

    assert api.post(VERIFY, {"code": "123456"}, format="json").status_code == 400
    step2 = api.post(VERIFY, {"code": next_code(totp)}, format="json")
    assert step2.status_code == 200
    assert step2.json()["mfa"]["verified_in_session"] is True
    assert api.get(DISTRICTS).status_code == 200


def test_code_cannot_be_replayed(api, make_user):
    user = make_user("replay")
    totp = enrol(user)
    code = next_code(totp)

    api.post(LOGIN, {"username": "replay", "password": PASSWORD}, format="json")
    assert api.post(VERIFY, {"code": code}, format="json").status_code == 200
    api.post("/api/v1/auth/logout/")

    api.post(LOGIN, {"username": "replay", "password": PASSWORD}, format="json")
    assert api.post(VERIFY, {"code": code}, format="json").status_code == 400


def test_recovery_code_works_once(api, make_user):
    user = make_user("recover")
    _, secret, _ = mfa.start_enrolment(user)
    codes = mfa.confirm_enrolment(user, pyotp.TOTP(secret).now())

    api.post(LOGIN, {"username": "recover", "password": PASSWORD}, format="json")
    assert api.post(VERIFY, {"code": codes[0].lower()}, format="json").status_code == 200
    api.post("/api/v1/auth/logout/")

    api.post(LOGIN, {"username": "recover", "password": PASSWORD}, format="json")
    assert api.post(VERIFY, {"code": codes[0]}, format="json").status_code == 400
    assert AuditLog.objects.filter(action="auth.mfa.verify", details__method="recovery_code").exists()


def test_too_many_wrong_codes_discard_pending_login(api, make_user, settings):
    settings.MFA_MAX_ATTEMPTS = 3
    user = make_user("guesser")
    totp = enrol(user)
    api.post(LOGIN, {"username": "guesser", "password": PASSWORD}, format="json")
    for _ in range(3):
        assert api.post(VERIFY, {"code": "000000"}, format="json").status_code == 400
    response = api.post(VERIFY, {"code": next_code(totp)}, format="json")
    assert response.status_code == 400
    assert "Start again" in response.json()["detail"]


def test_pending_login_expires(api, make_user, settings):
    settings.MFA_PENDING_SECONDS = -1
    user = make_user("slow")
    totp = enrol(user)
    api.post(LOGIN, {"username": "slow", "password": PASSWORD}, format="json")
    assert api.post(VERIFY, {"code": next_code(totp)}, format="json").status_code == 400


def test_verify_without_password_step_is_rejected(api):
    assert api.post(VERIFY, {"code": "123456"}, format="json").status_code == 400


def test_reset_command_removes_device_and_is_audited(make_user):
    user = make_user("lostphone")
    enrol(user)
    call_command("reset_mfa", "lostphone", "--reason", "Phone lost, ticket 42")
    user.refresh_from_db()
    assert not MfaDevice.objects.filter(user=user).exists()
    assert not MfaRecoveryCode.objects.filter(user=user).exists()
    assert AuditLog.objects.filter(action="auth.mfa.reset", details__reason="Phone lost, ticket 42").exists()
