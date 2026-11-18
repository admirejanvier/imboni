"""
Custom user model (defined before the first migration, as Django requires).

A user is an identity that can sign in. What a user may *do* is decided by
role assignments in ``apps.access``, not by flags on this model. In particular
``is_superuser`` / ``is_staff`` only govern the Django admin console and are
never consulted by the Imboni access policy (see ADR 0003).
"""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.models import PublicIdModel


class AccountType(models.TextChoices):
    STAFF = "staff", "Staff (administrative officer, auditor or technical administrator)"
    CITIZEN = "citizen", "Citizen"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, username, password, **extra):
        if not username:
            raise ValueError("A username is required.")
        email = self.normalize_email(extra.pop("email", ""))
        user = self.model(username=self.model.normalize_username(username), email=email, **extra)
        user.set_password(password)  # None -> unusable password
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, username, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(username, password, **extra)

    def create_superuser(self, username, password=None, **extra):
        extra["is_staff"] = True
        extra["is_superuser"] = True
        extra["account_type"] = AccountType.STAFF
        return self._create_user(username, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, PublicIdModel):
    username = models.CharField(max_length=150, unique=True, validators=[UnicodeUsernameValidator()])
    display_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=20, blank=True)
    account_type = models.CharField(max_length=10, choices=AccountType.choices, default=AccountType.STAFF)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(
        default=False, help_text="Can sign in to the Django admin console. Grants no data access."
    )
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"), condition=~Q(email=""), name="user_unique_email_ci"
            ),
            models.CheckConstraint(
                condition=~Q(account_type=AccountType.CITIZEN) | Q(is_staff=False, is_superuser=False),
                name="user_citizen_has_no_admin_console_access",
            ),
        ]

    def __str__(self):
        return self.username

    def get_full_name(self):
        return self.display_name or self.username

    def get_short_name(self):
        return self.display_name or self.username

    @property
    def is_citizen(self) -> bool:
        return self.account_type == AccountType.CITIZEN

    @property
    def has_confirmed_mfa(self) -> bool:
        # Always query: the cached reverse relation can be stale (e.g. a cached
        # "no device" after enrolment), and this property guards security decisions.
        return MfaDevice.objects.filter(user_id=self.pk, confirmed_at__isnull=False).exists()


class MfaDevice(models.Model):
    """
    A TOTP authenticator (RFC 6238). One per user. The shared secret is stored
    encrypted with MFA_ENCRYPTION_KEY (see apps/accounts/mfa.py).
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="mfa_device")
    encrypted_secret = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_counter = models.BigIntegerField(
        default=0, help_text="Highest TOTP time-step accepted; older codes are rejected (replay protection)."
    )

    def __str__(self):
        return f"MFA device for {self.user} ({'confirmed' if self.confirmed_at else 'pending'})"


class DeviceToken(models.Model):
    """
    Bearer token for the mobile app (cookies + CSRF suit browsers, not apps).
    Only a SHA-256 hash is stored; the token is shown once. Tokens expire,
    can be revoked, and carry whether MFA was passed when they were issued.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="device_tokens")
    name = models.CharField(max_length=100, help_text="Device label chosen by the user.")
    token_hash = models.CharField(max_length=64, unique=True)
    mfa_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class MfaRecoveryCode(models.Model):
    """Single-use recovery code. Only a SHA-256 hash is stored."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mfa_recovery_codes")
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "code_hash"], name="mfa_recovery_code_unique")]
