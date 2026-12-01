# ruff: noqa: E501 - message templates read better unwrapped
"""Telegram alert to the platform owners about a new lead (uz / ru / en, HTML: user input is escaped)."""

from functools import partial
from html import escape

from django.db import transaction

from apps.accounts.models import User
from apps.core.roles import Role

from .models import Lead

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "title": "🔥 <b>Yangi ariza</b>",
        "business": "Biznes",
        "source": "Manba",
        "footer": "Ko'rish: Super admin → Arizalar.",
        "trade": "Savdo, ulgurji",
        "cafe": "Kafe, restoran",
        "salon": "Salon",
        "clinic": "Klinika",
        "other": "Boshqa",
        "site": "Sayt",
        "instagram": "Instagram",
        "telegram": "Telegram",
    },
    "ru": {
        "title": "🔥 <b>Новая заявка</b>",
        "business": "Бизнес",
        "source": "Источник",
        "footer": "Открыть: Суперадмин → Заявки.",
        "trade": "Торговля, опт",
        "cafe": "Кафе, ресторан",
        "salon": "Салон",
        "clinic": "Клиника",
        "other": "Другое",
        "site": "Сайт",
        "instagram": "Instagram",
        "telegram": "Telegram",
    },
    "en": {
        "title": "🔥 <b>New trial request</b>",
        "business": "Business",
        "source": "Source",
        "footer": "Open: Super admin → Leads.",
        "trade": "Trade, wholesale",
        "cafe": "Cafe, restaurant",
        "salon": "Salon",
        "clinic": "Clinic",
        "other": "Other",
        "site": "Website",
        "instagram": "Instagram",
        "telegram": "Telegram",
    },
}


def contact_of(lead: Lead) -> str:
    """Phone, or the Instagram profile link for a lead that came from a keyword comment."""
    if lead.phone:
        return lead.phone
    return f"instagram.com/{escape(lead.instagram_username)}"


def lead_text(lead: Lead, lang: str) -> str:
    words = TEXTS.get(lang, TEXTS["uz"])
    business = words[lead.business_type]
    if lead.business_name:
        business = f"{business} · {escape(lead.business_name)}"
    lines = [
        words["title"],
        f"{escape(lead.name)} · {contact_of(lead)}",
        f"{words['business']}: {business}",
        f"{words['source']}: {words[lead.source]}",
    ]
    if lead.message:
        lines.append(f"💬 {escape(lead.message)}")
    lines.append(words["footer"])
    return "\n".join(lines)


def notify_owners(lead: Lead) -> int:
    """Queue the alert (after commit) for every active owner with a linked Telegram. Returns how many."""
    from apps.telegram_bot.language import chat_language
    from apps.telegram_bot.switch import bot_enabled
    from apps.telegram_bot.tasks import send_message

    if not bot_enabled():
        return 0
    owners = User.objects.filter(
        role=Role.SUPER_ADMIN, is_active=True, telegram_chat_id__isnull=False
    ).values_list("telegram_chat_id", "language")
    count = 0
    for chat_id, language in owners:
        body = lead_text(lead, chat_language(chat_id) or language)
        transaction.on_commit(partial(send_message.delay, chat_id, body))
        count += 1
    return count
