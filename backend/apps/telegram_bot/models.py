from django.conf import settings
from django.db import models

from apps.core.models import TenantModel, TimeStampedModel


class TelegramLinkToken(TimeStampedModel):
    """One-time deep link that attaches a staff member's Telegram chat (notifications, live location).

    Only the SHA-256 of the token is stored; the token itself exists only in the link shown once.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "used_at"], name="tg_link_user_used_idx")]


class CustomerInvite(TenantModel):
    """One-time invite that binds ONE Telegram account to ONE existing customer of the shop."""

    customer = models.ForeignKey("customers.Customer", on_delete=models.CASCADE, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    used_by_telegram_id = models.BigIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        indexes = [models.Index(fields=["customer", "used_at"], name="tg_invite_customer_used_idx")]


class TelegramChat(TimeStampedModel):
    """Bot language picked in a private chat (the chat id is the Telegram user's id)."""

    class Language(models.TextChoices):
        UZ = "uz", "O'zbekcha"
        RU = "ru", "Русский"
        EN = "en", "English"

    chat_id = models.BigIntegerField(unique=True)
    language = models.CharField(max_length=2, choices=Language.choices)
