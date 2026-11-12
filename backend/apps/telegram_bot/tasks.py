"""Outgoing Telegram messages (Celery). Rate-limited below Telegram's ~30 msg/s global limit;
429 → retried after `retry_after`; 403 (user blocked the bot) → the staff chat link is removed."""

import logging
from datetime import timedelta

from celery import shared_task
from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import User
from apps.analytics.pipeline import tashkent_date
from apps.core.roles import Role

from .bot_api import TelegramError, call
from .texts import money, text

logger = logging.getLogger(__name__)

REMINDER_DAYS = (7, 3, 1)


@shared_task(bind=True, rate_limit="25/s", max_retries=5, acks_late=True, ignore_result=True)
def send_message(self, chat_id: int, body: str, markup: dict | None = None) -> None:
    payload = {"chat_id": chat_id, "text": body, "parse_mode": "HTML", "disable_web_page_preview": True}
    if markup:
        payload["reply_markup"] = markup
    try:
        call("sendMessage", payload)
    except TelegramError as exc:
        if exc.retry_after:
            raise self.retry(countdown=int(exc.retry_after) + 1, exc=exc) from None
        if exc.code == 403:
            # Blocked the bot / deleted the account: stop sending to this chat.
            User.objects.filter(telegram_chat_id=chat_id).update(telegram_chat_id=None)
            return
        if exc.code == 0 or exc.code >= 500:
            raise self.retry(countdown=30, exc=exc) from None
        logger.warning("telegram sendMessage refused: %s", exc.code)


def _admins_with_chat(shop_id):
    return User.objects.filter(
        shop_id=shop_id, role=Role.SHOP_ADMIN, is_active=True, telegram_chat_id__isnull=False
    )


@shared_task(ignore_result=True)
def notify_new_order(order_id: str) -> None:
    from apps.orders.models import Order

    order = Order.objects.select_related("customer", "created_by", "shop").filter(pk=order_id).first()
    if order is None or not order.shop.is_active:
        return
    author = order.created_by.full_name or order.created_by.username
    for admin in _admins_with_chat(order.shop_id).exclude(pk=order.created_by_id):
        lang = admin.language
        parts = [
            text(
                lang,
                "new_order",
                number=order.number,
                customer=order.customer.name,
                total=money(order.total),
                source=text(lang, f"source_{order.source}"),
            )
        ]
        if order.source == "agent":
            parts.append(text(lang, "new_order_by", author=author))
        if order.latitude is not None:
            parts.append(text(lang, "new_order_location"))
        send_message.delay(admin.telegram_chat_id, "\n".join(parts))


@shared_task(ignore_result=True)
def subscription_reminders() -> int:
    """Daily: remind linked shop admins 7, 3 and 1 days before the subscription ends (once per day/shop)."""
    from apps.shops.models import Shop

    today = tashkent_date(timezone.now())
    sent = 0
    for days in REMINDER_DAYS:
        target = today + timedelta(days=days)
        shops = Shop.objects.filter(is_active=True, plan_expires_at__isnull=False)
        for shop in shops.filter(
            plan_expires_at__date__range=(target - timedelta(days=1), target + timedelta(days=1))
        ):
            if tashkent_date(shop.plan_expires_at) != target:
                continue
            if not cache.add(f"tg:reminder:{shop.id}:{today}:{days}", 1, 2 * 24 * 3600):
                continue
            for admin in _admins_with_chat(shop.id):
                send_message.delay(
                    admin.telegram_chat_id,
                    text(
                        admin.language,
                        "subscription",
                        shop=shop.name,
                        days=days,
                        date=target.strftime("%d.%m.%Y"),
                    ),
                )
                sent += 1
    return sent
