import pytest
from django.conf import settings
from django.db import connection


@pytest.mark.django_db
def test_database_is_postgresql():
    assert connection.vendor == "postgresql"
    with connection.cursor() as cursor:
        cursor.execute("SHOW server_version")
        major = int(cursor.fetchone()[0].split(".")[0])
    assert major >= 16


@pytest.mark.django_db
def test_health_endpoint_reports_database_ok(api):
    response = api.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_custom_user_model_is_active():
    assert settings.AUTH_USER_MODEL == "accounts.User"


def test_production_password_hasher_is_argon2():
    from config.settings import base

    assert base.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")


def test_base_settings_use_secure_cookies_by_default():
    from config.settings import base

    assert base.SESSION_COOKIE_HTTPONLY is True
    assert base.X_FRAME_OPTIONS == "DENY"
