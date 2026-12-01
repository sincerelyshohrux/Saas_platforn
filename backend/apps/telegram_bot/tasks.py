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
from .language import chat_language, chat_languages
from .switch import bot_enabled
from .texts import money, text

logger = logging.getLogger(__name__)

REMINDER_DAYS = (7, 3, 1)


@shared_task(bind=True, rate_limit="25/s", max_retries=5, acks_late=True, ignore_result=True)
def send_message(self, chat_id: int, body: str, markup: dict | None = None, system: bool = False) -> None:
    if not system and not bot_enabled():
        return  # platform switch is off: notifications are dropped, not queued for later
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
    """Every linked shop admin gets the full receipt of every new order (admin, agent or Mini App),
    with the customer's phone and a map link, so the order can be delivered from the message."""
    from apps.orders.models import Order

    order = Order.objects.select_related("shop").filter(pk=order_id).first()
    if order is None or not order.shop.is_active or not order.shop.telegram_enabled:
        return
    admins = list(_admins_with_chat(order.shop_id))
    chosen = chat_languages(admin.telegram_chat_id for admin in admins)
    for admin in admins:
        lang = chosen.get(admin.telegram_chat_id) or admin.language
        send_receipt.delay(str(order.id), admin.telegram_chat_id, lang, "shop")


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
                        chat_language(admin.telegram_chat_id) or admin.language,
                        "subscription",
                        shop=shop.name,
                        days=days,
                        date=target.strftime("%d.%m.%Y"),
                    ),
                )
                sent += 1
    return sent


RECEIPT_LINES = 25  # longer orders list the first lines; the PDF always has every line


def map_url(latitude, longitude) -> str:
    return f"https://maps.google.com/?q={latitude},{longitude}"


def _lines_and_totals(order, items, lang: str) -> list[str]:
    from apps.orders.receipt import quantity

    parts = []
    for item in items[:RECEIPT_LINES]:
        amount = quantity(item.quantity, item.unit)
        if item.is_bonus:
            parts.append(text(lang, "receipt_bonus", name=item.product_name, quantity=amount))
        else:
            parts.append(
                text(
                    lang,
                    "receipt_line",
                    name=item.product_name,
                    quantity=amount,
                    price=money(item.unit_price),
                    total=money(item.line_total),
                )
            )
    if len(items) > RECEIPT_LINES:
        parts.append(text(lang, "receipt_more", count=len(items) - RECEIPT_LINES))
    parts += ["", text(lang, "receipt_total", total=money(order.total))]
    if order.paid_amount:
        parts.append(text(lang, "receipt_paid", paid=money(order.paid_amount)))
    if order.debt_amount > 0:
        parts.append(text(lang, "receipt_credit", debt=money(order.debt_amount)))
    return parts


def _balance_line(order, lang: str, prefix: str) -> str:
    balance = order.new_balance  # positive = the customer owes the shop
    if balance > 0:
        return text(lang, f"{prefix}debt", amount=money(balance))
    if balance < 0:
        return text(lang, f"{prefix}advance", amount=money(-balance))
    return text(lang, f"{prefix}clear")


def receipt_text(order, items, lang: str) -> str:
    """The customer's receipt."""
    created = timezone.localtime(order.created_at).strftime("%d.%m.%Y %H:%M")
    parts = [text(lang, "receipt_title", number=order.number, shop=order.shop.name, date=created), ""]
    parts += _lines_and_totals(order, items, lang)
    parts.append(_balance_line(order, lang, "receipt_"))
    return "\n".join(parts)


def shop_receipt_text(order, items, lang: str) -> str:
    """The shop admin's copy: who ordered, how to reach them and where to deliver, then the receipt."""
    customer = order.customer
    parts = [
        text(
            lang,
            "new_order",
            number=order.number,
            customer=customer.name,
            total=money(order.total),
            source=text(lang, f"source_{order.source}"),
        )
    ]
    if order.source == "agent":
        author = order.created_by.full_name or order.created_by.username
        parts.append(text(lang, "new_order_by", author=author))
    if customer.phone:
        parts.append(text(lang, "new_order_phone", phone=customer.phone))
    address = order.address or customer.address
    if address:
        parts.append(text(lang, "new_order_address", address=address))
    if order.latitude is not None:
        parts.append(text(lang, "new_order_location"))
        parts.append(text(lang, "new_order_map", url=map_url(order.latitude, order.longitude)))
    elif customer.latitude is not None:
        parts.append(text(lang, "new_order_map", url=map_url(customer.latitude, customer.longitude)))
    else:
        parts.append(text(lang, "new_order_no_location"))
    parts.append("")
    parts += _lines_and_totals(order, items, lang)
    parts.append(_balance_line(order, lang, "receipt_shop_"))
    return "\n".join(parts)


@shared_task(bind=True, rate_limit="25/s", max_retries=5, acks_late=True, ignore_result=True)
def send_receipt(self, order_id: str, chat_id: int, lang: str, audience: str = "customer") -> None:
    """One chat's copy of a new order: the text receipt, then the PDF. A retry after the text went out
    sends only the PDF. `audience` is "customer" or "shop" (the admin's version with phone and map)."""
    from apps.orders.models import Order
    from apps.orders.receipt import build_receipt

    if not bot_enabled():
        return
    order = Order.objects.select_related("customer", "shop", "created_by").filter(pk=order_id).first()
    if order is None or not order.shop.is_active or not order.shop.telegram_enabled:
        return
    try:
        sent_key = f"tg:receipt:{order.id}:{chat_id}"
        if not cache.get(sent_key):
            items = list(order.items.order_by("is_bonus", "position"))
            build = shop_receipt_text if audience == "shop" else receipt_text
            call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": build(order, items, lang),
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            cache.set(sent_key, 1, 24 * 3600)
        call(
            "sendDocument",
            {
                "chat_id": chat_id,
                "caption": text(lang, "receipt_pdf", number=order.number),
                "parse_mode": "HTML",
            },
            files={"document": (f"chek-{order.number}.pdf", build_receipt(order), "application/pdf")},
            timeout=30,
        )
    except TelegramError as exc:
        if exc.retry_after:
            raise self.retry(countdown=int(exc.retry_after) + 1, exc=exc) from None
        if exc.code == 0 or exc.code >= 500:
            raise self.retry(countdown=30, exc=exc) from None
        if exc.code == 403 and audience == "shop":
            User.objects.filter(telegram_chat_id=chat_id).update(telegram_chat_id=None)
            return
        logger.warning("telegram receipt refused: %s", exc.code)


@shared_task(ignore_result=True)
def send_order_receipt(order_id: str) -> None:
    """The customer's copy, for every order of a customer linked to Telegram (Mini App, agent or admin)."""
    from apps.orders.models import Order

    order = Order.objects.select_related("customer").filter(pk=order_id).first()
    if order is None or not order.customer.telegram_id or not order.customer.is_active:
        return
    chat_id = order.customer.telegram_id
    send_receipt.delay(str(order.id), chat_id, chat_language(chat_id) or "uz", "customer")


OVERDUE_EVERY_DAYS = 7  # an overdue debt is reminded once a week…
OVERDUE_MAX_DAYS = 63  # …for nine weeks; after that the shop calls the customer itself


def debt_reminder_kind(due, today) -> tuple[str, int] | None:
    """Which reminder (if any) a debt due on `due` gets today: the day before, the day itself, then
    weekly while overdue. Returns (text key, days overdue)."""
    days = (due - today).days
    if days == 1:
        return "debt_reminder_tomorrow", 0
    if days == 0:
        return "debt_reminder_today", 0
    late = -days
    if 0 < late <= OVERDUE_MAX_DAYS and late % OVERDUE_EVERY_DAYS == 0:
        return "debt_reminder_overdue", late
    return None


def debt_reminder_text(customer, key: str, late: int, lang: str) -> str:
    shop = customer.shop
    body = text(
        lang,
        key,
        shop=shop.name,
        amount=money(customer.balance),
        date=customer.debt_due_date.strftime("%d.%m.%Y"),
        days=late,
    )
    if shop.phone:
        body += "\n" + text(lang, "debt_reminder_contact", phone=shop.phone)
    return body


@shared_task(ignore_result=True)
def debt_reminders() -> int:
    """Daily: linked customers of shops with reminders on get their debt and due date in Telegram.

    One message per customer per day at most (`debt_reminded_on` is claimed with a conditional UPDATE,
    so an overlapping run cannot send twice)."""
    from django.db.models import Q

    from apps.customers.models import Customer

    if not bot_enabled():
        return 0
    today = timezone.localdate()
    now = timezone.now()
    customers = (
        Customer.objects.filter(
            Q(shop__plan_expires_at__isnull=True) | Q(shop__plan_expires_at__gt=now),
            shop__is_active=True,
            shop__telegram_enabled=True,
            shop__debt_reminders_enabled=True,
            is_active=True,
            balance__gt=0,
            telegram_id__isnull=False,
            debt_due_date__range=(today - timedelta(days=OVERDUE_MAX_DAYS), today + timedelta(days=1)),
        )
        .exclude(debt_reminded_on=today)
        .select_related("shop")
        .order_by("pk")
    )
    sent = 0
    for customer in customers.iterator(chunk_size=500):
        reminder = debt_reminder_kind(customer.debt_due_date, today)
        if reminder is None:
            continue
        claimed = (
            Customer.objects.filter(pk=customer.pk, balance__gt=0)
            .exclude(debt_reminded_on=today)
            .update(debt_reminded_on=today)
        )
        if not claimed:
            continue
        key, late = reminder
        lang = chat_language(customer.telegram_id) or "uz"
        send_message.delay(customer.telegram_id, debt_reminder_text(customer, key, late, lang))
        sent += 1
    return sent


@shared_task(ignore_result=True)
def daily_reports() -> int:
    """20:00 Tashkent: the end-of-day summary to linked admins of shops that keep it on.

    Once per shop per day (cache claim), and nothing is sent on a day with nothing to say."""
    from django.db.models import Q

    from apps.shops.models import Shop

    from . import daily_report

    if not bot_enabled():
        return 0
    now = timezone.now()
    today = tashkent_date(now)
    shops = Shop.objects.filter(
        Q(plan_expires_at__isnull=True) | Q(plan_expires_at__gt=now),
        is_active=True,
        telegram_enabled=True,
        daily_report_enabled=True,
    ).order_by("pk")
    sent = 0
    for shop in shops.iterator(chunk_size=200):
        admins = list(_admins_with_chat(shop.id))
        if not admins or not cache.add(f"tg:daily:{shop.id}:{today}", 1, 2 * 24 * 3600):
            continue
        report = daily_report.build(shop.id, today)
        if report.is_empty:
            continue
        chosen = chat_languages(admin.telegram_chat_id for admin in admins)
        for admin in admins:
            lang = chosen.get(admin.telegram_chat_id) or admin.language
            send_message.delay(admin.telegram_chat_id, daily_report.render(report, shop.name, lang))
            sent += 1
    return sent


TRIP_STOPS_IN_MESSAGE = 20


def _app_origin() -> str:
    """The dashboard's public origin, taken from the Mini App URL (both are served by the same frontend)."""
    from urllib.parse import urlsplit

    from django.conf import settings

    parts = urlsplit(settings.TELEGRAM_MINIAPP_URL or "")
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


def trip_text(trip, stops, lang: str) -> str:
    parts = [
        text(lang, "trip_assigned", number=trip.number, date=trip.date.strftime("%d.%m.%Y"), count=len(stops))
    ]
    if trip.vehicle:
        parts.append(text(lang, "trip_vehicle", vehicle=f"{trip.vehicle.name} {trip.vehicle.plate_number}"))
    for stop in stops[:TRIP_STOPS_IN_MESSAGE]:
        customer = stop.customer
        parts += [
            "",
            text(
                lang,
                "trip_stop",
                sequence=stop.sequence,
                customer=customer.name,
                order=stop.order.number,
                total=money(stop.order.total),
            ),
        ]
        if customer.phone:
            parts.append(text(lang, "new_order_phone", phone=customer.phone))
        if stop.order.address or customer.address:
            parts.append(text(lang, "new_order_address", address=stop.order.address or customer.address))
        if stop.latitude is not None:
            parts.append(text(lang, "new_order_map", url=map_url(stop.latitude, stop.longitude)))
        else:
            parts.append(text(lang, "new_order_no_location"))
    if len(stops) > TRIP_STOPS_IN_MESSAGE:
        parts.append(text(lang, "trip_more", count=len(stops) - TRIP_STOPS_IN_MESSAGE))
    origin = _app_origin()
    if origin:
        # Drivers have their own app; agents and the shop admin open "My deliveries" in the dashboard.
        path = "/driver/trips" if trip.driver.role == Role.DRIVER else "/shop/my-trips"
        parts += ["", text(lang, "trip_open", url=f"{origin}{path}/{trip.id}")]
    return "\n".join(parts)


@shared_task(ignore_result=True)
def notify_trip_assigned(trip_id: str) -> None:
    """The courier (driver, agent or shop admin) gets the trip's stops with phones and map links."""
    from apps.delivery.models import DeliveryTrip, TripStatus

    trip = DeliveryTrip.objects.select_related("driver", "vehicle", "shop").filter(pk=trip_id).first()
    if trip is None or trip.status != TripStatus.PLANNED or not trip.shop.telegram_enabled:
        return
    chat_id = trip.driver.telegram_chat_id
    if not chat_id or not trip.driver.is_active:
        return
    stops = list(trip.stops.filter(is_active=True).select_related("order", "customer").order_by("sequence"))
    lang = chat_language(chat_id) or trip.driver.language
    send_message.delay(chat_id, trip_text(trip, stops, lang))
