"""On/off switches for the bot.

* Platform (super admin): maintenance switch. Off → the bot answers every message with a short
  "paused" note and does nothing else, no notification is sent, the Mini App API refuses.
* Shop (shop admin): off → that shop's order alerts, Mini App, invites and staff linking stop.
  Platform messages about the shop's own account (subscription reminders, payment results) still go.
"""

from django.core.cache import cache
from django.db import transaction

from apps.audit.services import record
from apps.core.errors import AccessDenied, BusinessError
from apps.shops.models import PlatformPricing, Shop

CACHE_KEY = "tg:bot_enabled"
CACHE_SECONDS = 60

MSG_BOT_PAUSED = "Telegram bot texnik ishlar sababli vaqtincha to'xtatilgan."
MSG_SHOP_PAUSED = "Do'kon Telegram botini vaqtincha o'chirgan."


def bot_enabled() -> bool:
    value = cache.get(CACHE_KEY)
    if value is None:
        value = PlatformPricing.objects.filter(pk=1).values_list("telegram_bot_enabled", flat=True).first()
        value = True if value is None else bool(value)
        cache.set(CACHE_KEY, value, CACHE_SECONDS)
    return value


def shop_bot_enabled(shop: Shop) -> bool:
    return shop.telegram_enabled and bot_enabled()


def require_enabled(shop: Shop, error=AccessDenied) -> None:
    """Raise the API error matching whichever switch is off (platform first)."""
    if not bot_enabled():
        raise _error(error, "bot_paused", MSG_BOT_PAUSED)
    if not shop.telegram_enabled:
        raise _error(error, "shop_bot_paused", MSG_SHOP_PAUSED)


def _error(error, code: str, message: str):
    if error is BusinessError:
        return BusinessError(code, message, status_code=409)
    return error(code, message)


@transaction.atomic
def set_bot_enabled(enabled: bool, actor, request=None) -> bool:
    row = PlatformPricing.objects.select_for_update().get_or_create(pk=1)[0]
    if row.telegram_bot_enabled != enabled:
        row.telegram_bot_enabled = enabled
        row.save(update_fields=["telegram_bot_enabled", "updated_at"])
        record("platform.telegram_bot", user=actor, obj=row, new={"enabled": enabled}, request=request)
    cache.delete(CACHE_KEY)  # readers fall back to the database until the commit refreshes the cache
    transaction.on_commit(lambda: cache.set(CACHE_KEY, enabled, CACHE_SECONDS))
    return enabled


@transaction.atomic
def set_shop_enabled(shop: Shop, enabled: bool, actor, request=None) -> bool:
    shop = Shop.objects.select_for_update().get(pk=shop.pk)
    if shop.telegram_enabled != enabled:
        shop.telegram_enabled = enabled
        shop.save(update_fields=["telegram_enabled", "updated_at"])
        record("shop.telegram", user=actor, shop=shop, obj=shop, new={"enabled": enabled}, request=request)
    return enabled
