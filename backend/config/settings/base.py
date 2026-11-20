"""
Base settings shared by every Imboni environment.

Environment-specific values (secrets, database credentials, hosts) come from
environment variables or a local, uncommitted ``backend/.env`` file.
"""
import os
import sys
from pathlib import Path

import environ

# Windows development machines: Smart App Control may block the unsigned DLL
# shipped in psycopg-binary. Putting PostgreSQL's own (signed) libpq on PATH
# lets psycopg fall back to its pure-Python implementation. Set PG_BIN_DIR if
# PostgreSQL is installed elsewhere. No effect on Linux servers/containers.
if sys.platform == "win32":
    _pg_bin = os.environ.get("PG_BIN_DIR", r"C:\Program Files\PostgreSQL\18\bin")
    if os.path.isdir(_pg_bin) and _pg_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _pg_bin + os.pathsep + os.environ.get("PATH", "")

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/

env = environ.Env()
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(_env_file)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    # Imboni apps (order matters only for readability)
    "apps.core",
    "apps.geography",
    "apps.accounts",
    "apps.access",
    "apps.audit",
    "apps.registry",
    "apps.notifications",
    "apps.cases",
    "apps.services",
    "apps.integrations",
    "apps.health",
    "apps.education",
    "apps.social",
    "apps.payments",
    "apps.infrastructure",
    "apps.community",
    "apps.portal",
    "apps.reports",
]

# Approved external integrations: {"system": "dotted.path.ProviderClass"}.
# Empty by design: each entry requires an institutional agreement and the
# institution's real API documentation (see apps/integrations/providers.py).
IMBONI_INTEGRATIONS: dict[str, str] = {}

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database: PostgreSQL only -------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
        "CONN_HEALTH_CHECKS": True,
        "TEST": {"NAME": env("DB_TEST_NAME", default="test_imboni")},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Identity ------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Sessions & cookies ----------------------------------------------------------
SESSION_COOKIE_AGE = 8 * 60 * 60  # one working day
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES", default=True)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# --- Localisation ----------------------------------------------------------------
LANGUAGE_CODE = "en"
TIME_ZONE = "Africa/Kigali"
USE_I18N = True
USE_TZ = True

# Where the Next.js frontend is served (same origin as the API in production via the gateway).
FRONTEND_URL = env("FRONTEND_URL", default="/")

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded documents. Never served by a public URL: downloads go through the
# permission-checked API. Production: replace with encrypted object storage.
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# --- Notifications (no SMS gateway is integrated; see apps/notifications/backends.py)
NOTIFICATION_SMS_BACKEND = "apps.notifications.backends.SimulatedSmsBackend"
NOTIFICATION_EMAIL_BACKEND = "apps.notifications.backends.DjangoEmailBackend"
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@imboni.invalid")

# --- REST API --------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # Token first so unauthenticated API clients get 401 + WWW-Authenticate (mobile re-login signal);
        # it steps aside when no Bearer header is present.
        "apps.accounts.authentication.DeviceTokenAuthentication",
        "apps.accounts.authentication.MfaAwareSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/minute",
        "user": "600/minute",
        "login": "5/minute",
        "mfa": "5/minute",
        "register": "10/hour",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Imboni API",
    "DESCRIPTION": (
        "Integrated citizen administration and public-service coordination platform (proposed; not an "
        "officially approved government system). Personal-data endpoints require the X-Imboni-Purpose header."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
}

# --- Multi-factor authentication -------------------------------------------------
MFA_ENCRYPTION_KEY = env("MFA_ENCRYPTION_KEY")
MFA_ISSUER = "Imboni"
MFA_PENDING_SECONDS = 300  # time allowed between password step and code step
MFA_MAX_ATTEMPTS = 5  # wrong codes before the pending login is discarded

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
