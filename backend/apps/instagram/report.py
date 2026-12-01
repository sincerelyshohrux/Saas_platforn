# ruff: noqa: E501 - message templates read better unwrapped
"""Monday report for the platform owners: leads of the past week and the Instagram account's growth."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db.models import Count
from django.utils import timezone

from apps.analytics.pipeline import tashkent_date
from apps.leads.models import Lead, LeadStatus

from . import graph
from .models import InstagramComment, InstagramSnapshot

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "title": "📈 <b>Haftalik hisobot</b> · {start} – {end}",
        "leads": "📝 Yangi arizalar: <b>{count}</b>",
        "by_source": "   sayt {site} · Instagram {instagram} · Telegram {telegram}",
        "won": "🤝 Mijoz bo'ldi: <b>{count}</b>",
        "waiting": "⏳ Javob kutayotgan yangi arizalar: <b>{count}</b>",
        "followers": "👥 Instagram obunachilari: <b>{count}</b> ({delta})",
        "media": "🎬 Postlar: {count}",
        "comments": "💬 Kalit so'zli izohlar: {count} · Direct yuborildi: {sent}",
        "no_change": "o'zgarmadi",
    },
    "ru": {
        "title": "📈 <b>Недельный отчёт</b> · {start} – {end}",
        "leads": "📝 Новые заявки: <b>{count}</b>",
        "by_source": "   сайт {site} · Instagram {instagram} · Telegram {telegram}",
        "won": "🤝 Стали клиентами: <b>{count}</b>",
        "waiting": "⏳ Новые заявки без ответа: <b>{count}</b>",
        "followers": "👥 Подписчики Instagram: <b>{count}</b> ({delta})",
        "media": "🎬 Публикации: {count}",
        "comments": "💬 Комментарии с ключевым словом: {count} · Отправлено в Direct: {sent}",
        "no_change": "без изменений",
    },
    "en": {
        "title": "📈 <b>Weekly report</b> · {start} – {end}",
        "leads": "📝 New leads: <b>{count}</b>",
        "by_source": "   website {site} · Instagram {instagram} · Telegram {telegram}",
        "won": "🤝 Became customers: <b>{count}</b>",
        "waiting": "⏳ New leads still waiting: <b>{count}</b>",
        "followers": "👥 Instagram followers: <b>{count}</b> ({delta})",
        "media": "🎬 Posts: {count}",
        "comments": "💬 Keyword comments: {count} · Direct sent: {sent}",
        "no_change": "no change",
    },
}


@dataclass
class WeeklyReport:
    start: date
    end: date
    leads: int = 0
    by_source: dict[str, int] = field(default_factory=dict)
    won: int = 0
    waiting: int = 0
    followers: int | None = None
    followers_delta: int | None = None
    media_count: int | None = None
    comments: int = 0
    dms_sent: int = 0


def build(now=None) -> WeeklyReport:
    now = now or timezone.now()
    today = tashkent_date(now)
    since = now - timedelta(days=7)
    report = WeeklyReport(start=today - timedelta(days=7), end=today)
    week = Lead.objects.filter(created_at__gte=since)
    report.leads = week.count()
    report.by_source = dict(week.values("source").annotate(n=Count("id")).values_list("source", "n"))
    report.won = Lead.objects.filter(status=LeadStatus.WON, updated_at__gte=since).count()
    report.waiting = Lead.objects.filter(status=LeadStatus.NEW).count()
    comments = InstagramComment.objects.filter(created_at__gte=since)
    report.comments = comments.count()
    report.dms_sent = comments.filter(dm_sent=True).count()
    if graph.is_configured():
        try:
            stats = graph.account_stats()
        except graph.InstagramError:
            stats = {}
        if "followers_count" in stats:
            report.followers = int(stats["followers_count"])
            report.media_count = int(stats.get("media_count") or 0)
            previous = InstagramSnapshot.objects.filter(date__lt=today).order_by("-date").first()
            if previous is not None:
                report.followers_delta = report.followers - previous.followers
            InstagramSnapshot.objects.update_or_create(
                date=today, defaults={"followers": report.followers, "media_count": report.media_count}
            )
    return report


def render(report: WeeklyReport, lang: str) -> str:
    words = TEXTS.get(lang, TEXTS["uz"])
    lines = [
        words["title"].format(start=report.start.strftime("%d.%m"), end=report.end.strftime("%d.%m")),
        words["leads"].format(count=report.leads),
    ]
    if report.leads:
        lines.append(
            words["by_source"].format(
                site=report.by_source.get("site", 0) + report.by_source.get("other", 0),
                instagram=report.by_source.get("instagram", 0),
                telegram=report.by_source.get("telegram", 0),
            )
        )
    lines += [words["won"].format(count=report.won), words["waiting"].format(count=report.waiting)]
    if report.followers is not None:
        delta = report.followers_delta
        shown = words["no_change"] if not delta else f"{delta:+d}"
        lines.append(words["followers"].format(count=report.followers, delta=shown))
        lines.append(words["media"].format(count=report.media_count))
    if report.comments:
        lines.append(words["comments"].format(count=report.comments, sent=report.dms_sent))
    return "\n".join(lines)
