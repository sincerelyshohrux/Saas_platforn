import logging
import uuid

from celery import shared_task
from django.core.cache import cache

from apps.accounts.models import User
from apps.core.roles import Role

from . import graph

logger = logging.getLogger(__name__)

PUBLISH_LOCK = "ig:publish:lock"


@shared_task(ignore_result=True, acks_late=True)
def process_comment(value: dict, account_id: str) -> None:
    from .services import handle_comment

    handle_comment(value, account_id)


@shared_task(ignore_result=True)
def refresh_token() -> bool:
    """Weekly: the long-lived token lives 60 days; refreshing well before keeps the automation running."""
    if not graph.is_configured():
        return False
    try:
        graph.refresh_token()
    except graph.InstagramError as exc:
        logger.warning("instagram token refresh failed: %s", exc.code)
        return False
    return True


@shared_task(ignore_result=True)
def weekly_report() -> int:
    """Monday 09:00 Tashkent: leads and Instagram numbers to every owner with a linked Telegram."""
    from django.utils import timezone

    from apps.analytics.pipeline import tashkent_date
    from apps.telegram_bot.language import chat_language
    from apps.telegram_bot.switch import bot_enabled
    from apps.telegram_bot.tasks import send_message

    from . import report

    if not bot_enabled():
        return 0
    owners = list(
        User.objects.filter(
            role=Role.SUPER_ADMIN, is_active=True, telegram_chat_id__isnull=False
        ).values_list("telegram_chat_id", "language")
    )
    if not owners or not cache.add(f"ig:weekly:{tashkent_date(timezone.now())}", 1, 2 * 24 * 3600):
        return 0
    data = report.build()
    for chat_id, language in owners:
        send_message.delay(chat_id, report.render(data, chat_language(chat_id) or language))
    return len(owners)


@shared_task(ignore_result=True)
def publish_posts() -> int:
    """Every 2 minutes: start approved posts that are due, publish containers Meta has processed."""

    from . import posts

    if not graph.is_configured():
        return 0
    owner = uuid.uuid4().hex
    if not cache.add(PUBLISH_LOCK, owner, 110):
        return 0  # the previous run is still talking to Meta
    try:
        return posts.start_due() + posts.finish_ready()
    finally:
        # A slow run may have outlived its lock; never release the one a newer run has taken since.
        if cache.get(PUBLISH_LOCK) == owner:
            cache.delete(PUBLISH_LOCK)
