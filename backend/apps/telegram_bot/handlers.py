"""Processing of one Telegram update (webhook or dev polling).

Only private chats are handled, and only messages whose sender is the chat itself (Telegram guarantees
`from` for updates it delivers; the webhook is authenticated by its secret token).
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import F as models_F

from apps.accounts.models import User
from apps.audit.services import record
from apps.core.roles import Role
from apps.customers.models import Customer
from apps.debts.services import lock_customer
from apps.shops.models import Shop

from . import links
from .texts import lang_of, text

logger = logging.getLogger(__name__)

FIELD_ROLES = (Role.DRIVER, Role.AGENT)
STAFF_ROLES = (Role.SHOP_ADMIN, Role.AGENT, Role.DRIVER)


def reply(chat_id: int, body: str, markup: dict | None = None) -> None:
    """Queue a message after the current transaction commits (never inside a rolled-back change)."""
    from .tasks import send_message

    transaction.on_commit(lambda: send_message.delay(chat_id, body, markup))


def miniapp_url(shop) -> str | None:
    base = settings.TELEGRAM_MINIAPP_URL
    if not base:
        return None
    joiner = "&" if "?" in base else "?"
    return f"{base}{joiner}shop={shop.slug}"


def shop_button(shop, lang: str) -> dict | None:
    url = miniapp_url(shop)
    if url is None:
        return None
    return {"text": f"{text(lang, 'open_shop')} — {shop.name}"[:64], "web_app": {"url": url}}


def handle_update(update: dict) -> None:
    update_id = update.get("update_id")
    if isinstance(update_id, int) and not cache.add(f"tg:update:{update_id}", 1, 24 * 3600):
        return  # Telegram re-delivered an update we already processed
    edited = "edited_message" in update
    message = update.get("edited_message") if edited else update.get("message")
    if not isinstance(message, dict):
        return
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or sender.get("is_bot") or sender.get("id") != chat.get("id"):
        return
    chat_id = chat["id"]
    lang = lang_of(sender.get("language_code"))
    if isinstance(message.get("location"), dict):
        _location(chat_id, lang, message, edited=edited)
        return
    if edited:
        return
    body = (message.get("text") or "").strip()
    if body.startswith("/start"):
        payload = body[len("/start") :].strip()
        if payload.startswith(links.STAFF_PREFIX):
            _link_staff(chat_id, lang, payload[len(links.STAFF_PREFIX) :])
            return
        if payload.startswith(links.INVITE_PREFIX):
            _accept_invite(chat_id, lang, sender, payload[len(links.INVITE_PREFIX) :])
            return
    _welcome(chat_id, lang)


# ---------------------------------------------------------------------------------------------- staff


@transaction.atomic
def _link_staff(chat_id: int, lang: str, token: str) -> None:
    row = links.consume_staff_token(token)
    user = row.user if row else None
    if user is None or not user.is_active or user.role not in STAFF_ROLES or not user.shop.is_active:
        reply(chat_id, text(lang, "link_invalid"))
        return
    # One chat = one staff account: a chat re-linked to another account stops receiving the old one's alerts.
    User.objects.filter(telegram_chat_id=chat_id).exclude(pk=user.pk).update(telegram_chat_id=None)
    user.telegram_chat_id = chat_id
    user.save(update_fields=["telegram_chat_id", "updated_at"])
    record("telegram.linked", user=user, obj=user)
    lang = user.language or lang
    hint = "staff_admin_hint" if user.role == Role.SHOP_ADMIN else "staff_field_hint"
    reply(
        chat_id,
        text(lang, "staff_linked", name=user.full_name or user.username, shop=user.shop.name)
        + "\n\n"
        + text(lang, hint),
    )


def _location(chat_id: int, lang: str, message: dict, *, edited: bool) -> None:
    from apps.agents.services import record_location

    user = (
        User.objects.select_related("shop")
        .filter(telegram_chat_id=chat_id, is_active=True, role__in=FIELD_ROLES, shop__is_active=True)
        .first()
    )
    if user is None:
        if not edited:
            reply(chat_id, text(lang, "location_denied"))
        return
    location = message["location"]
    try:
        latitude = Decimal(str(location["latitude"])).quantize(Decimal("0.000001"))
        longitude = Decimal(str(location["longitude"])).quantize(Decimal("0.000001"))
    except (KeyError, ArithmeticError, ValueError):
        return
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return
    accuracy = int(min(max(location.get("horizontal_accuracy") or 0, 0), 1500))
    moment = message.get("edit_date") or message.get("date")
    recorded_at = datetime.fromtimestamp(moment, tz=UTC) if isinstance(moment, int) else None
    record_location(user, latitude, longitude, accuracy, recorded_at)
    if not edited:
        key = "location_ok" if location.get("live_period") else "location_saved"
        reply(chat_id, text(user.language or lang, key))


# ---------------------------------------------------------------------------------------------- customers


@transaction.atomic
def _accept_invite(chat_id: int, lang: str, sender: dict, token: str) -> None:
    invite = links.find_invite(token)
    if invite is None:
        reply(chat_id, text(lang, "link_invalid"))
        return
    customer = lock_customer(invite.shop_id, invite.customer_id)
    shop = Shop.objects.get(pk=customer.shop_id)
    if not customer.is_active or not shop.is_active:
        reply(chat_id, text(lang, "link_invalid"))
        return
    telegram_id = sender["id"]
    taken = (
        Customer.objects.filter(shop_id=customer.shop_id, telegram_id=telegram_id)
        .exclude(pk=customer.pk)
        .exists()
    )
    if taken:
        reply(chat_id, text(lang, "invite_taken"))  # invite stays unused: the admin decides
        return
    previous = customer.telegram_id
    if previous is not None and previous != telegram_id and customer.user_id:
        # The customer is moving to another Telegram account: the old Mini App session ends now.
        User.objects.filter(pk=customer.user_id).update(token_version=models_F("token_version") + 1)
    customer.telegram_id = telegram_id
    customer.telegram_username = (sender.get("username") or "")[:64]
    customer.save(update_fields=["telegram_id", "telegram_username", "updated_at"])
    invite.used_at = datetime.now(tz=UTC)
    invite.used_by_telegram_id = telegram_id
    invite.save(update_fields=["used_at", "used_by_telegram_id", "updated_at"])
    record(
        "customer.telegram_linked",
        shop=customer.shop_id,
        obj=customer,
        old={"telegram_id": previous},
        new={"telegram_id": telegram_id, "telegram_username": customer.telegram_username},
    )
    button = shop_button(shop, lang)
    markup = {"inline_keyboard": [[button]]} if button else None
    reply(chat_id, text(lang, "invite_ok", name=customer.name, shop=shop.name), markup)
    url = miniapp_url(shop)
    if url:
        transaction.on_commit(lambda: _set_menu_button(chat_id, url, lang))


def _set_menu_button(chat_id: int, url: str, lang: str) -> None:
    from .bot_api import TelegramError, call

    try:
        call(
            "setChatMenuButton",
            {"chat_id": chat_id, "menu_button": {"type": "web_app", "text": "🛒", "web_app": {"url": url}}},
        )
    except TelegramError as exc:
        logger.warning("setChatMenuButton failed: %s", exc.code)


def _welcome(chat_id: int, lang: str) -> None:
    customers = (
        Customer.objects.select_related("shop")
        .filter(telegram_id=chat_id, is_active=True, shop__is_active=True)
        .order_by("shop__name")[:10]
    )
    buttons = [button for customer in customers if (button := shop_button(customer.shop, lang))]
    if buttons:
        reply(chat_id, text(lang, "shops"), {"inline_keyboard": [[button] for button in buttons]})
        return
    reply(chat_id, text(lang, "welcome"))
