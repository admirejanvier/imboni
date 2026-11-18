"""Test settings: same PostgreSQL engine as production, faster hashing."""
from .base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

# Fast hasher for tests only. Production uses Argon2 (see base.py).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

import tempfile  # noqa: E402

MEDIA_ROOT = tempfile.mkdtemp(prefix="imboni-test-media-")
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
