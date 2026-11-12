"""Agents: accounts managed by the shop admin, GPS pings, live map, routes and monthly statistics."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, DecimalField, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.passwords import generate_temp_password
from apps.accounts.services import blacklist_all_refresh_tokens
from apps.analytics.models import DailyAgentStat
from apps.analytics.services import change_pct, month_period
from apps.audit.services import record
from apps.core.dates import TASHKENT, day_end_exclusive, day_start
from apps.core.roles import Role

from . import partitions
from .models import AgentLastLocation, AgentLocation

MIN_PING_SECONDS = 30
ROUTE_MAX_ACCURACY = 200  # metres; worse points are kept but not drawn
ROUTE_MAX_POINTS = 3000
ONLINE_SECONDS = 5 * 60
ZERO = Decimal("0.00")
SUM_FIELD = DecimalField(max_digits=20, decimal_places=2)


def agents_of(shop_id, role: str = Role.AGENT):
    return User.objects.filter(shop_id=shop_id, role=role)


# ---------------------------------------------------------------------------------------------- accounts


@transaction.atomic
def create_agent(actor: User, data: dict, request=None, role: str = Role.AGENT) -> tuple[User, str]:
    """Agents and drivers: created by the shop admin with a one-time password."""
    temp_password = generate_temp_password()
    agent = User(
        username=data["username"],
        full_name=data.get("full_name", ""),
        phone=data.get("phone", ""),
        role=role,
        shop_id=actor.shop_id,
        must_change_password=True,
    )
    agent.set_password(temp_password)
    try:
        with transaction.atomic():
            agent.save()
    except IntegrityError as exc:
        raise ValidationError({"username": ["Bu login band."]}) from exc
    record(
        f"{role.lower()}.created", user=actor, obj=agent, new={"username": agent.username}, request=request
    )
    return agent, temp_password


@transaction.atomic
def update_agent(agent: User, data: dict, actor: User, request=None) -> User:
    agent = User.objects.select_for_update(no_key=True).get(pk=agent.pk)
    old = {name: getattr(agent, name) for name in data}
    for name, value in data.items():
        setattr(agent, name, value)
    agent.save(update_fields=[*data.keys(), "updated_at"])
    changed = {name: value for name, value in old.items() if getattr(agent, name) != value}
    if changed:
        record(
            f"{agent.role.lower()}.updated",
            user=actor,
            obj=agent,
            old=changed,
            new={name: getattr(agent, name) for name in changed},
            request=request,
        )
    return agent


@transaction.atomic
def toggle_agent(agent: User, actor: User, request=None) -> User:
    """Block / unblock. Blocking ends every session of the agent immediately."""
    agent = User.objects.select_for_update(no_key=True).get(pk=agent.pk)
    agent.is_active = not agent.is_active
    agent.save(update_fields=["is_active", "updated_at"])
    if not agent.is_active:
        agent.bump_token_version()
        blacklist_all_refresh_tokens(agent)
    record(
        f"{agent.role.lower()}.{'unblocked' if agent.is_active else 'blocked'}",
        user=actor,
        obj=agent,
        new={"username": agent.username, "is_active": agent.is_active},
        request=request,
    )
    return agent


# ---------------------------------------------------------------------------------------------- GPS


def _clean_time(recorded_at: datetime | None) -> datetime:
    """Device time is accepted only if it is recent (offline buffer) and not in the future."""
    now = timezone.now()
    if (
        recorded_at is None
        or recorded_at > now + timedelta(minutes=2)
        or recorded_at < now - timedelta(hours=24)
    ):
        return now
    return recorded_at


def record_location(user: User, latitude, longitude, accuracy: int, recorded_at=None) -> bool:
    """Store one GPS point. Returns False when ignored (less than 30 s after the previous ping)."""
    if not cache.add(f"agent:ping:{user.id}", 1, MIN_PING_SECONDS):
        return False
    moment = _clean_time(recorded_at)
    point = AgentLocation(
        shop_id=user.shop_id,
        agent_id=user.id,
        latitude=latitude,
        longitude=longitude,
        accuracy=accuracy,
        recorded_at=moment,
    )
    try:
        with transaction.atomic():
            point.save(force_insert=True)
    except IntegrityError:
        # No partition for this month yet (beat was down): create it and retry once.
        month = partitions.month_of(moment)
        with transaction.atomic():
            partitions.ensure_partition(month.year, month.month)
            point.save(force_insert=True)
    last = AgentLastLocation.objects.filter(agent_id=user.id).first()
    if last is None or last.recorded_at <= moment:
        AgentLastLocation.objects.update_or_create(
            agent_id=user.id,
            defaults={
                "shop_id": user.shop_id,
                "latitude": latitude,
                "longitude": longitude,
                "accuracy": accuracy,
                "recorded_at": moment,
            },
        )
    return True


def live_locations(shop_id) -> list[dict]:
    now = timezone.now()
    rows = AgentLastLocation.objects.filter(
        shop_id=shop_id, agent__is_active=True, agent__role=Role.AGENT
    ).select_related("agent")
    return [
        {
            "agent_id": row.agent_id,
            "name": row.agent.full_name or row.agent.username,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "accuracy": row.accuracy,
            "recorded_at": row.recorded_at,
            "online": (now - row.recorded_at).total_seconds() <= ONLINE_SECONDS,
        }
        for row in rows.order_by("agent__full_name", "agent__username")
    ]


def route(shop_id, agent: User, day: date) -> list[dict]:
    points = AgentLocation.objects.filter(
        shop_id=shop_id,
        agent_id=agent.id,
        recorded_at__gte=day_start(day),
        recorded_at__lt=day_end_exclusive(day),
    ).order_by("recorded_at")[:ROUTE_MAX_POINTS]
    return [
        {
            "latitude": point.latitude,
            "longitude": point.longitude,
            "accuracy": point.accuracy,
            "recorded_at": point.recorded_at,
            "accurate": point.accuracy <= ROUTE_MAX_ACCURACY,
        }
        for point in points
    ]


# ---------------------------------------------------------------------------------------------- figures


def _today_orders(shop_id) -> dict:
    from apps.orders.models import Order, OrderStatus

    today = timezone.localdate(timezone=TASHKENT)
    rows = (
        Order.objects.filter(
            shop_id=shop_id, created_at__gte=day_start(today), created_at__lt=day_end_exclusive(today)
        )
        .exclude(status=OrderStatus.CANCELLED)
        .values("created_by_id")
        .annotate(count=Count("id"), total=Coalesce(Sum("total"), ZERO, output_field=SUM_FIELD))
    )
    return {row["created_by_id"]: row for row in rows}


def active_agents(shop_id) -> list[dict]:
    """Unblocked agents with today's orders and when they were last seen on the map."""
    now = timezone.now()
    today = _today_orders(shop_id)
    agents = (
        agents_of(shop_id)
        .filter(is_active=True)
        .select_related("last_location")
        .order_by("full_name", "username")
    )
    result = []
    for agent in agents:
        last = getattr(agent, "last_location", None)
        orders = today.get(agent.id)
        result.append(
            {
                "agent_id": agent.id,
                "name": agent.full_name or agent.username,
                "username": agent.username,
                "phone": agent.phone,
                "orders_today": orders["count"] if orders else 0,
                "total_today": orders["total"] if orders else ZERO,
                "last_seen_at": last.recorded_at if last else None,
                "online": bool(last and (now - last.recorded_at).total_seconds() <= ONLINE_SECONDS),
            }
        )
    return result


def _agent_totals(shop_id, start: date, end: date) -> dict:
    rows = (
        DailyAgentStat.objects.filter(shop_id=shop_id, date__range=(start, end))
        .values("agent_id")
        .annotate(orders_count=Sum("orders_count"), revenue=Sum("revenue"), profit=Sum("profit"))
    )
    return {row["agent_id"]: row for row in rows}


def monthly_stats(shop_id, month: str | None) -> list[dict]:
    """Every agent of the shop with this month's figures vs the comparison period (§7.9 rule)."""
    period = month_period(month)
    current = _agent_totals(shop_id, period.start, period.end)
    previous = _agent_totals(shop_id, period.prev_start, period.prev_end)
    empty = {"orders_count": 0, "revenue": ZERO, "profit": ZERO}
    result = []
    for agent in agents_of(shop_id).order_by("full_name", "username"):
        now_row, prev_row = current.get(agent.id, empty), previous.get(agent.id, empty)
        if not agent.is_active and not now_row["orders_count"] and not prev_row["orders_count"]:
            continue
        result.append(
            {
                "agent_id": agent.id,
                "name": agent.full_name or agent.username,
                "is_active": agent.is_active,
                "orders_count": now_row["orders_count"],
                "revenue": now_row["revenue"],
                "profit": now_row["profit"],
                "prev_orders_count": prev_row["orders_count"],
                "prev_revenue": prev_row["revenue"],
                "prev_profit": prev_row["profit"],
                "revenue_change_pct": change_pct(now_row["revenue"], prev_row["revenue"]),
                "profit_change_pct": change_pct(now_row["profit"], prev_row["profit"]),
            }
        )
    result.sort(key=lambda row: (-row["revenue"], row["name"]))
    return result


def agent_report(shop_id, agent: User, month: str | None) -> dict:
    period = month_period(month)
    stats = next((row for row in monthly_stats(shop_id, month) if row["agent_id"] == agent.id), None)
    by_day = {
        row.date: row
        for row in DailyAgentStat.objects.filter(
            shop_id=shop_id, agent_id=agent.id, date__range=(period.start, period.end)
        )
    }
    daily, day = [], period.start
    while day <= period.end:
        row = by_day.get(day)
        daily.append(
            {
                "date": day,
                "orders_count": row.orders_count if row else 0,
                "revenue": row.revenue if row else ZERO,
                "profit": row.profit if row else ZERO,
            }
        )
        day += timedelta(days=1)
    return {
        "agent_id": agent.id,
        "name": agent.full_name or agent.username,
        "month": period.month,
        "orders_count": stats["orders_count"] if stats else 0,
        "revenue": stats["revenue"] if stats else ZERO,
        "profit": stats["profit"] if stats else ZERO,
        "prev_revenue": stats["prev_revenue"] if stats else ZERO,
        "revenue_change_pct": stats["revenue_change_pct"] if stats else None,
        "daily": daily,
    }
