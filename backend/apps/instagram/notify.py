# ruff: noqa: E501 - message templates read better unwrapped
"""Telegram alert to the owners when a scheduled Reel went live or failed (uz / ru / en)."""

from functools import partial
from html import escape

from django.db import transaction

from apps.accounts.models import User
from apps.core.roles import Role

from .models import PostStatus, ScheduledPost

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "published": "✅ <b>Instagram'ga joylandi</b>",
        "failed": "⚠️ <b>Instagram'ga joylab bo'lmadi</b>",
        "reason": "Sabab",
        "footer": "Ko'rish: Super admin → Postlar.",
    },
    "ru": {
        "published": "✅ <b>Опубликовано в Instagram</b>",
        "failed": "⚠️ <b>Не удалось опубликовать в Instagram</b>",
        "reason": "Причина",
        "footer": "Открыть: Суперадмин → Посты.",
    },
    "en": {
        "published": "✅ <b>Posted to Instagram</b>",
        "failed": "⚠️ <b>Instagram post failed</b>",
        "reason": "Reason",
        "footer": "Open: Super admin → Posts.",
    },
}


def post_text(post: ScheduledPost, lang: str) -> str:
    words = TEXTS.get(lang, TEXTS["uz"])
    ok = post.status == PostStatus.PUBLISHED
    lines = [words["published" if ok else "failed"], escape(post.title)]
    if ok and post.permalink:
        lines.append(escape(post.permalink))
    if not ok and post.error:
        lines.append(f"{words['reason']}: {escape(post.error)}")
    lines.append(words["footer"])
    return "\n".join(lines)


def post_result(post: ScheduledPost) -> int:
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
        body = post_text(post, chat_language(chat_id) or language)
        transaction.on_commit(partial(send_message.delay, chat_id, body))
        count += 1
    return count
