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
from .language import CALLBACK_PREFIX, chat_language, picker_markup, set_chat_language
from .switch import bot_enabled
from .texts import TEXTS, lang_of, text

logger = logging.getLogger(__name__)

START_PAYLOAD_TTL = 3600  # an invite/link opened before choosing a language waits this long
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
    if not bot_enabled():
        _paused_notice(update)
        return
    if isinstance(update.get("callback_query"), dict):
        _callback(update["callback_query"])
        return
    edited = "edited_message" in update
    message = update.get("edited_message") if edited else update.get("message")
    if not isinstance(message, dict):
        return
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or sender.get("is_bot") or sender.get("id") != chat.get("id"):
        return
    chat_id = chat["id"]
    chosen = chat_language(chat_id)
    lang = chosen or lang_of(sender.get("language_code"))
    if isinstance(message.get("location"), dict):
        _location(chat_id, lang, message, edited=edited, chosen=bool(chosen))
        return
    if edited:
        return
    body = (message.get("text") or "").strip()
    if body.startswith("/lang"):
        _ask_language(chat_id)
        return
    if body.startswith("/start"):
        payload = body[len("/start") :].strip()
        if needs_language(chosen):
            # First visit: pick the language first; an invite/link in the /start waits for the choice.
            _ask_language(chat_id, payload)
            return
        _start(chat_id, lang, sender, payload, chosen=bool(chosen))
        return
    _welcome(chat_id, lang)


def needs_language(chosen: str | None) -> bool:
    return chosen is None


def _start(chat_id: int, lang: str, sender: dict, payload: str, *, chosen: bool) -> None:
    if payload.startswith(links.STAFF_PREFIX):
        _link_staff(chat_id, lang, payload[len(links.STAFF_PREFIX) :], chosen=chosen)
    elif payload.startswith(links.INVITE_PREFIX):
        _accept_invite(chat_id, lang, sender, payload[len(links.INVITE_PREFIX) :])
    else:
        _welcome(chat_id, lang)


# ---------------------------------------------------------------------------------------------- language


def _ask_language(chat_id: int, payload: str = "") -> None:
    if payload:
        cache.set(f"tg:start:{chat_id}", payload[:128], START_PAYLOAD_TTL)
    reply(chat_id, text("uz", "choose_language"), picker_markup())


def _callback(query: dict) -> None:
    sender = query.get("from") or {}
    message = query.get("message") or {}
    chat = message.get("chat") or {}
    if chat.get("type") != "private" or sender.get("is_bot") or sender.get("id") != chat.get("id"):
        return
    chat_id = chat["id"]
    data = str(query.get("data") or "")
    _bot_call_later("answerCallbackQuery", {"callback_query_id": query.get("id")})
    language = data[len(CALLBACK_PREFIX) :] if data.startswith(CALLBACK_PREFIX) else None
    if language not in TEXTS:
        return
    set_chat_language(chat_id, language)
    if isinstance(message.get("message_id"), int):
        _bot_call_later(
            "editMessageText",
            {"chat_id": chat_id, "message_id": message["message_id"], "text": text(language, "language_set")},
        )
    payload = cache.get(f"tg:start:{chat_id}") or ""
    cache.delete(f"tg:start:{chat_id}")
    _start(chat_id, language, sender, payload, chosen=True)


def _bot_call_later(method: str, payload: dict) -> None:
    """Small UI calls (button spinner, edit the picker): best effort after commit, never fail the update."""
    from .bot_api import TelegramError, call

    def run():
        try:
            call(method, payload)
        except TelegramError as exc:
            logger.warning("%s failed: %s", method, exc.code)

    transaction.on_commit(run)


# ---------------------------------------------------------------------------------------------- staff


@transaction.atomic
def _link_staff(chat_id: int, lang: str, token: str, *, chosen: bool = False) -> None:
    row = links.consume_staff_token(token)
    user = row.user if row else None
    if user is not None and user.is_active and user.role == Role.SUPER_ADMIN:
        _link_owner(chat_id, lang if chosen else (user.language or lang), user)
        return
    if user is None or not user.is_active or user.role not in STAFF_ROLES or not user.shop.is_active:
        reply(chat_id, text(lang, "link_invalid"))
        return
    lang = lang if chosen else (user.language or lang)  # a language picked in the bot wins
    if not user.shop.telegram_enabled:
        reply(chat_id, text(lang, "shop_paused"))
        return
    # One chat = one staff account: a chat re-linked to another account stops receiving the old one's alerts.
    User.objects.filter(telegram_chat_id=chat_id).exclude(pk=user.pk).update(telegram_chat_id=None)
    user.telegram_chat_id = chat_id
    user.save(update_fields=["telegram_chat_id", "updated_at"])
    record("telegram.linked", user=user, obj=user)
    hint = "staff_admin_hint" if user.role == Role.SHOP_ADMIN else "staff_field_hint"
    reply(
        chat_id,
        text(lang, "staff_linked", name=user.full_name or user.username, shop=user.shop.name)
        + "\n\n"
        + text(lang, hint),
    )


def _link_owner(chat_id: int, lang: str, user: User) -> None:
    User.objects.filter(telegram_chat_id=chat_id).exclude(pk=user.pk).update(telegram_chat_id=None)
    user.telegram_chat_id = chat_id
    user.save(update_fields=["telegram_chat_id", "updated_at"])
    record("telegram.linked", user=user, obj=user)
    reply(chat_id, text(lang, "owner_linked", name=user.full_name or user.username))


def _location(chat_id: int, lang: str, message: dict, *, edited: bool, chosen: bool = False) -> None:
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
    lang = lang if chosen else (user.language or lang)
    if not user.shop.telegram_enabled:
        if not edited:
            reply(chat_id, text(lang, "shop_paused"))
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
        reply(chat_id, text(lang, key))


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
    if not shop.telegram_enabled:
        reply(
            chat_id, text(lang, "shop_paused")
        )  # invite stays unused: it works once the shop turns the bot on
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


def _paused_notice(update: dict) -> None:
    """Platform switch is off: one short note per chat every 10 minutes, nothing else is processed."""
    from .tasks import send_message

    message = update.get("message")
    if not isinstance(message, dict):
        return
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or sender.get("is_bot") or not isinstance(chat.get("id"), int):
        return
    if cache.add(f"tg:paused:{chat['id']}", 1, 600):
        body = text(chat_language(chat["id"]) or lang_of(sender.get("language_code")), "bot_paused")
        transaction.on_commit(lambda: send_message.delay(chat["id"], body, None, system=True))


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
        .filter(telegram_id=chat_id, is_active=True, shop__is_active=True, shop__telegram_enabled=True)
        .order_by("shop__name")[:10]
    )
    buttons = [button for customer in customers if (button := shop_button(customer.shop, lang))]
    if buttons:
        reply(chat_id, text(lang, "shops"), {"inline_keyboard": [[button] for button in buttons]})
        return
    reply(chat_id, text(lang, "welcome"))
