from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models.functions import Lower

from apps.core.ids import uuid7
from apps.core.roles import Role


class RoleChoices(models.TextChoices):
    SUPER_ADMIN = Role.SUPER_ADMIN, "Super admin"
    SHOP_ADMIN = Role.SHOP_ADMIN, "Do'kon admini"
    AGENT = Role.AGENT, "Agent"
    DRIVER = Role.DRIVER, "Haydovchi"
    CUSTOMER = Role.CUSTOMER, "Mijoz"


class Language(models.TextChoices):
    UZ = "uz", "O'zbekcha"
    RU = "ru", "Русский"
    EN = "en", "English"


class AccountManager(UserManager):
    def get_by_natural_key(self, username):
        return self.get(username__iexact=username)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        extra_fields.setdefault("shop", None)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    first_name = None
    last_name = None
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=20, choices=RoleChoices.choices)
    shop = models.ForeignKey(
        "shops.Shop", on_delete=models.PROTECT, null=True, blank=True, related_name="users"
    )
    phone = models.CharField(max_length=13, blank=True)
    must_change_password = models.BooleanField(default=False)
    token_version = models.PositiveIntegerField(default=0)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True)
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.UZ)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AccountManager()

    REQUIRED_FIELDS: list[str] = []

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
            models.CheckConstraint(
                condition=(
                    models.Q(role=Role.SUPER_ADMIN, shop__isnull=True)
                    | (~models.Q(role=Role.SUPER_ADMIN) & models.Q(shop__isnull=False))
                ),
                name="user_role_shop_consistency",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=[c.value for c in RoleChoices]),
                name="user_role_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["shop", "role"], name="user_shop_role_idx"),
            # Every incoming bot message looks the sender up by chat id.
            models.Index(
                fields=["telegram_chat_id"],
                condition=models.Q(telegram_chat_id__isnull=False),
                name="user_telegram_chat_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.username

    def bump_token_version(self) -> None:
        """Invalidate every token issued so far (call inside the same transaction as the change)."""
        self.token_version = models.F("token_version") + 1
        self.save(update_fields=["token_version", "updated_at"])
        self.refresh_from_db(fields=["token_version"])


class DevicePlatform(models.TextChoices):
    IOS = "ios", "iOS"
    ANDROID = "android", "Android"


class MobileDevice(models.Model):
    """One installed copy of the mobile app signed in as a user.

    Every mobile token carries the device row id ("dev") and its `generation` ("dgen"). Bumping the
    generation (new login, logout, remote revoke, refresh-token reuse) kills the whole token family of
    that device at once, while other devices and the web session stay signed in.
    """

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mobile_devices")
    device_id = models.UUIDField(help_text="Random id the app generates once per install.")
    name = models.CharField(max_length=100, blank=True)
    platform = models.CharField(max_length=10, choices=DevicePlatform.choices)
    app_version = models.CharField(max_length=20, blank=True)
    generation = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=20, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "device_id"], name="mobile_device_user_device_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} / {self.name or self.device_id}"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
