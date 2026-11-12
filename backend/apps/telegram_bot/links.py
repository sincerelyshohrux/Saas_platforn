"""One-time deep links: staff chat linking (`lnk_…`) and customer invites (`inv_…`).

Tokens are 32 random URL-safe characters (fits Telegram's 64-char `start` payload, alphabet A-Za-z0-9_-);
only their SHA-256 is stored, and a token works once, before it expires.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record
from apps.core.errors import BusinessError

from .models import CustomerInvite, TelegramLinkToken

STAFF_PREFIX = "lnk_"
INVITE_PREFIX = "inv_"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(24)


def bot_username() -> str:
    username = settings.TELEGRAM_BOT_USERNAME
    if not username:
        raise BusinessError("telegram_not_configured", "Telegram bot sozlanmagan.")
    return username


def deep_link(payload: str) -> str:
    return f"https://t.me/{bot_username()}?start={payload}"


@transaction.atomic
def create_staff_link(user, request=None) -> tuple[str, object]:
    bot = bot_username()
    TelegramLinkToken.objects.filter(user=user, used_at__isnull=True).delete()
    token = _new_token()
    expires_at = timezone.now() + timedelta(minutes=settings.TELEGRAM_LINK_TTL_MINUTES)
    TelegramLinkToken.objects.create(user=user, token_hash=hash_token(token), expires_at=expires_at)
    record("telegram.link_created", user=user, obj=user, request=request)
    return f"https://t.me/{bot}?start={STAFF_PREFIX}{token}", expires_at


def consume_staff_token(token: str):
    """Return the locked, still-valid link row (marked used) or None. Call inside a transaction."""
    row = (
        TelegramLinkToken.objects.select_for_update(of=("self",))
        .select_related("user", "user__shop")
        .filter(token_hash=hash_token(token), used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
    if row is not None:
        row.used_at = timezone.now()
        row.save(update_fields=["used_at", "updated_at"])
    return row


@transaction.atomic
def create_invite(customer, actor, request=None) -> tuple[str, object]:
    bot = bot_username()
    CustomerInvite.objects.filter(customer=customer, used_at__isnull=True).delete()
    token = _new_token()
    expires_at = timezone.now() + timedelta(days=settings.TELEGRAM_INVITE_TTL_DAYS)
    CustomerInvite.objects.create(
        shop_id=customer.shop_id,
        customer=customer,
        token_hash=hash_token(token),
        expires_at=expires_at,
        created_by=actor,
    )
    record("customer.telegram_invite_created", user=actor, obj=customer, request=request)
    return f"https://t.me/{bot}?start={INVITE_PREFIX}{token}", expires_at


def find_invite(token: str):
    """The locked, unused, unexpired invite for this token, or None. Call inside a transaction."""
    return (
        CustomerInvite.objects.select_for_update()
        .filter(token_hash=hash_token(token), used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
