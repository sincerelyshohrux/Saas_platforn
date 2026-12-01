# ruff: noqa: E501 - message templates read better unwrapped
"""Keyword comment → lead + one private reply (Direct) + a short public answer under the comment."""

import logging
import re
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.leads.models import OPEN_STATUSES, BusinessType, Lead, LeadSource
from apps.leads.notify import notify_owners

from . import graph
from .models import InstagramComment

logger = logging.getLogger(__name__)

# One Direct per person per week: a second "BOT" from the same account is recorded, not answered again.
REPEAT_WINDOW = timedelta(days=7)

DM_TEXT = (
    "Assalomu alaykum! @karvon_tech'dan 👋\n"
    "«{keyword}» deb yozganingiz uchun rahmat. Biznesingizga qanday tizim kerakligini bepul aytib beramiz.\n\n"
    "1. Ism va raqamingizni shu formaga qoldiring, o'zimiz qo'ng'iroq qilamiz: {url}\n"
    "2. Yoki shu yerda yozing: qanday biznes va mijozlar sizdan eng ko'p nimani so'raydi?"
)
# Rotated so the public answers under a post are not one identical line repeated.
PUBLIC_REPLIES = (
    "Rahmat! Direct'ga yozdik 📩",
    "Direct'ni tekshiring, javob yubordik 📩",
    "Yozdik! Direct'da batafsil 👌",
)


def keywords() -> list[str]:
    return [word.strip().upper() for word in settings.INSTAGRAM_KEYWORDS.split(",") if word.strip()]


def find_keyword(text: str) -> str | None:
    """The first configured keyword present as a whole word, any case: "bot kerak!" → "BOT"."""
    words = set(re.findall(r"[\w']+", (text or "").upper()))
    return next((word for word in keywords() if word in words), None)


def form_url() -> str:
    site = settings.PUBLIC_SITE_URL
    if not site:
        parts = urlsplit(settings.TELEGRAM_MINIAPP_URL)
        site = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
    return f"{site.rstrip('/')}/?src=instagram#ariza"


def _lead_for(username: str, text: str) -> tuple[Lead, bool]:
    since = timezone.now() - REPEAT_WINDOW
    lead = (
        Lead.objects.filter(instagram_username=username, status__in=OPEN_STATUSES, created_at__gte=since)
        .order_by("-created_at")
        .first()
    )
    if lead is not None:
        return lead, False
    lead = Lead.objects.create(
        name=f"@{username}",
        phone="",
        instagram_username=username,
        business_type=BusinessType.OTHER,
        message=text[:500],
        source=LeadSource.INSTAGRAM,
    )
    notify_owners(lead)
    return lead, True


def handle_comment(value: dict, account_id: str) -> InstagramComment | None:
    """Webhook `comments` change → stored comment (None when it is not ours to answer)."""
    sender = value.get("from") or {}
    comment_id = str(value.get("id") or "")
    username = str(sender.get("username") or "")
    from_id = str(sender.get("id") or "")
    text = str(value.get("text") or "")
    if not comment_id or not username or from_id == str(account_id) or value.get("parent_id"):
        return None  # our own answers and replies inside threads never trigger anything
    keyword = find_keyword(text)
    if keyword is None:
        return None
    if InstagramComment.objects.filter(comment_id=comment_id).exists():
        return None  # Meta re-delivered the webhook

    answered_before = InstagramComment.objects.filter(
        username=username, dm_sent=True, created_at__gte=timezone.now() - REPEAT_WINDOW
    ).exists()
    try:
        with transaction.atomic():
            lead, _ = _lead_for(username, text)
            comment = InstagramComment.objects.create(
                comment_id=comment_id,
                media_id=str((value.get("media") or {}).get("id") or ""),
                from_id=from_id,
                username=username,
                text=text[:500],
                keyword=keyword,
                lead=lead,
            )
    except IntegrityError:
        return None  # a parallel delivery of the same webhook won the race
    if answered_before:
        return comment

    errors = []
    try:
        graph.private_reply(comment_id, DM_TEXT.format(keyword=keyword, url=form_url()))
        comment.dm_sent = True
    except graph.InstagramError as exc:
        errors.append(f"dm {exc.code}: {exc.message}")
    try:
        reply = PUBLIC_REPLIES[InstagramComment.objects.count() % len(PUBLIC_REPLIES)]
        graph.reply_to_comment(comment_id, reply)
        comment.replied = True
    except graph.InstagramError as exc:
        errors.append(f"reply {exc.code}: {exc.message}")
    comment.error = "; ".join(errors)[:300]
    comment.save(update_fields=["dm_sent", "replied", "error", "updated_at"])
    if errors:
        logger.warning("instagram answer failed for a comment: %s", comment.error)
    return comment
