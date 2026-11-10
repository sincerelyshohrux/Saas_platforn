"""Read side of analytics: everything is answered from the pre-aggregated daily tables."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.core.dates import TASHKENT, day_end_exclusive, day_start

from .models import DailyCustomerStat, DailyProductStat, DailyShopStat

ZERO = Decimal("0.00")
SUM_FIELD = DecimalField(max_digits=20, decimal_places=2)
QTY_FIELD = DecimalField(max_digits=20, decimal_places=3)


def today() -> date:
    return timezone.localdate(timezone=TASHKENT)


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _previous_month(day: date) -> tuple[int, int]:
    return (day.year - 1, 12) if day.month == 1 else (day.year, day.month - 1)


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # inclusive
    prev_start: date
    prev_end: date
    month: str


def month_period(month: str | None, *, now: date | None = None) -> Period:
    """Month-over-month comparison rule (§7.9).

    Current month: days 1..today vs the same days of the previous month (clamped to its length).
    Any other month: the full month vs the full previous month.
    """
    now = now or today()
    if month:
        year, number = (int(part) for part in month.split("-"))
    else:
        year, number = now.year, now.month
    start = date(year, number, 1)
    prev_year, prev_month = _previous_month(start)
    prev_start = date(prev_year, prev_month, 1)
    if (year, number) == (now.year, now.month):
        end = now
        prev_end = min(
            date(prev_year, prev_month, 1) + timedelta(days=now.day - 1), _month_end(prev_year, prev_month)
        )
    else:
        end = _month_end(year, number)
        prev_end = _month_end(prev_year, prev_month)
    return Period(start, end, prev_start, prev_end, f"{year:04d}-{number:02d}")


def change_pct(current: Decimal | int, previous: Decimal | int) -> float | None:
    if not previous:
        return None
    return round(float((Decimal(current) - Decimal(previous)) * 100 / Decimal(previous)), 1)


def _totals(queryset) -> dict:
    return queryset.aggregate(
        orders_count=Coalesce(Sum("orders_count"), 0),
        revenue=Coalesce(Sum("revenue"), ZERO, output_field=SUM_FIELD),
        cost=Coalesce(Sum("cost"), ZERO, output_field=SUM_FIELD),
        profit=Coalesce(Sum("profit"), ZERO, output_field=SUM_FIELD),
        returns_value=Coalesce(Sum("returns_value"), ZERO, output_field=SUM_FIELD),
        items_sold=Coalesce(Sum("items_sold"), Decimal("0"), output_field=QTY_FIELD),
    )


def summary(shop_id, month: str | None) -> dict:
    period = month_period(month)
    stats = DailyShopStat.objects.filter(shop_id=shop_id)
    current = _totals(stats.filter(date__range=(period.start, period.end)))
    previous = _totals(stats.filter(date__range=(period.prev_start, period.prev_end)))
    orders = current["orders_count"]
    return {
        "month": period.month,
        "date_from": period.start,
        "date_to": period.end,
        **current,
        "average_order": (current["revenue"] / orders).quantize(ZERO) if orders else ZERO,
        "prev_orders_count": previous["orders_count"],
        "prev_revenue": previous["revenue"],
        "prev_profit": previous["profit"],
        "orders_change_pct": change_pct(orders, previous["orders_count"]),
        "revenue_change_pct": change_pct(current["revenue"], previous["revenue"]),
        "profit_change_pct": change_pct(current["profit"], previous["profit"]),
    }


def daily(shop_id, date_from: date, date_to: date) -> list[dict]:
    rows = {
        row.date: row
        for row in DailyShopStat.objects.filter(shop_id=shop_id, date__range=(date_from, date_to))
    }
    result, day = [], date_from
    while day <= date_to:
        row = rows.get(day)
        result.append(
            {
                "date": day,
                "orders_count": row.orders_count if row else 0,
                "revenue": row.revenue if row else ZERO,
                "profit": row.profit if row else ZERO,
            }
        )
        day += timedelta(days=1)
    return result


def _months_back(count: int, *, now: date | None = None) -> list[date]:
    now = now or today()
    year, month = now.year, now.month
    months = []
    for _ in range(count):
        months.append(date(year, month, 1))
        year, month = _previous_month(date(year, month, 1))
    return list(reversed(months))


def monthly(shop_id, months: int) -> list[dict]:
    buckets = _months_back(months)
    rows = {
        row["month"]: row
        for row in DailyShopStat.objects.filter(shop_id=shop_id, date__gte=buckets[0])
        .annotate(month=TruncMonth("date"))
        .values("month")
        .annotate(
            orders_count=Sum("orders_count"),
            revenue=Sum("revenue"),
            profit=Sum("profit"),
        )
    }
    return [
        {
            "month": start.strftime("%Y-%m"),
            "orders_count": rows[start]["orders_count"] if start in rows else 0,
            "revenue": rows[start]["revenue"] if start in rows else ZERO,
            "profit": rows[start]["profit"] if start in rows else ZERO,
        }
        for start in buckets
    ]


def top_products(shop_id, month: str | None, limit: int) -> list[dict]:
    period = month_period(month)
    rows = (
        DailyProductStat.objects.filter(shop_id=shop_id, date__range=(period.start, period.end))
        .values("product_id", "product__code", "product__name", "product__unit")
        .annotate(
            quantity=Sum("quantity"),
            bonus_quantity=Sum("bonus_quantity"),
            revenue=Sum("revenue"),
            profit=Sum("profit"),
        )
        .order_by("-revenue", "product__code")[:limit]
    )
    return [
        {
            "product_id": row["product_id"],
            "code": row["product__code"],
            "name": row["product__name"],
            "unit": row["product__unit"],
            "quantity": row["quantity"],
            "bonus_quantity": row["bonus_quantity"],
            "revenue": row["revenue"],
            "profit": row["profit"],
        }
        for row in rows
    ]


def top_customers(shop_id, month: str | None, limit: int) -> list[dict]:
    period = month_period(month)
    rows = (
        DailyCustomerStat.objects.filter(shop_id=shop_id, date__range=(period.start, period.end))
        .values("customer_id", "customer__name", "customer__phone", "customer__balance")
        .annotate(orders_count=Sum("orders_count"), revenue=Sum("revenue"), profit=Sum("profit"))
        .order_by("-revenue", "customer__name")[:limit]
    )
    return [
        {
            "customer_id": row["customer_id"],
            "name": row["customer__name"],
            "phone": row["customer__phone"],
            "balance": row["customer__balance"],
            "orders_count": row["orders_count"],
            "revenue": row["revenue"],
            "profit": row["profit"],
        }
        for row in rows
    ]


def sources(shop_id, month: str | None) -> list[dict]:
    """Orders by channel (admin / agent / telegram) for the month — order totals, returns not deducted."""
    from apps.orders.models import Order, OrderSource, OrderStatus

    period = month_period(month)
    rows = {
        row["source"]: row
        for row in Order.objects.filter(
            shop_id=shop_id,
            created_at__gte=day_start(period.start),
            created_at__lt=day_end_exclusive(period.end),
        )
        .exclude(status=OrderStatus.CANCELLED)
        .values("source")
        .annotate(orders_count=Count("id"), total=Coalesce(Sum("total"), ZERO, output_field=SUM_FIELD))
    }
    return [
        {
            "source": source,
            "orders_count": rows[source]["orders_count"] if source in rows else 0,
            "total": rows[source]["total"] if source in rows else ZERO,
        }
        for source in OrderSource.values
    ]


# ---------------------------------------------------------------------------------------------- platform


def platform_overview() -> dict:
    from apps.shops.models import Shop, SubscriptionPayment

    period = month_period(None)
    shops = Shop.objects.all()
    stats = DailyShopStat.objects.all()
    current = _totals(stats.filter(date__range=(period.start, period.end)))
    previous = _totals(stats.filter(date__range=(period.prev_start, period.prev_end)))
    by_day = {
        row["date"]: row["gmv"]
        for row in stats.filter(date__range=(period.start, period.end))
        .values("date")
        .annotate(gmv=Sum("revenue"))
    }
    daily_rows, day = [], period.start
    while day <= period.end:
        daily_rows.append({"date": day, "gmv": by_day.get(day, ZERO)})
        day += timedelta(days=1)
    top = (
        stats.filter(date__range=(period.start, period.end))
        .values("shop_id", "shop__name")
        .annotate(gmv=Sum("revenue"), orders=Sum("orders_count"))
        .order_by("-gmv")[:10]
    )
    first_month = _months_back(12)[0]
    new_by_month = {
        row["month"].date() if hasattr(row["month"], "date") else row["month"]: row["count"]
        for row in shops.filter(created_at__gte=day_start(first_month))
        .annotate(month=TruncMonth("created_at", tzinfo=TASHKENT))
        .values("month")
        .annotate(count=Count("id"))
    }
    subscription_revenue = SubscriptionPayment.objects.filter(
        paid_at__gte=day_start(period.start), paid_at__lt=day_end_exclusive(period.end)
    ).aggregate(total=Coalesce(Sum("amount"), ZERO, output_field=SUM_FIELD))["total"]
    now = timezone.now()
    return {
        "month": period.month,
        "shops_total": shops.count(),
        "shops_active": shops.filter(is_active=True).count(),
        "shops_blocked": shops.filter(is_active=False).count(),
        "shops_new_this_month": shops.filter(created_at__gte=day_start(period.start)).count(),
        "shops_expired": shops.filter(plan_expires_at__lte=now).count(),
        "gmv": current["revenue"],
        "gmv_change_pct": change_pct(current["revenue"], previous["revenue"]),
        "orders": current["orders_count"],
        "orders_change_pct": change_pct(current["orders_count"], previous["orders_count"]),
        "subscription_revenue": subscription_revenue,
        "daily": daily_rows,
        "top_shops": [
            {
                "shop_id": row["shop_id"],
                "shop_name": row["shop__name"],
                "gmv": row["gmv"],
                "orders": row["orders"],
            }
            for row in top
        ],
        "monthly_new_shops": [
            {"month": start.strftime("%Y-%m"), "count": new_by_month.get(start, 0)}
            for start in _months_back(12)
        ],
    }


def expiring_shops(days: int) -> list[dict]:
    import math

    from apps.shops.models import Shop

    now = timezone.now()
    rows = Shop.objects.filter(
        plan_expires_at__gt=now, plan_expires_at__lte=now + timedelta(days=days)
    ).order_by("plan_expires_at")
    return [
        {
            "shop_id": shop.id,
            "shop_name": shop.name,
            "plan_expires_at": shop.plan_expires_at,
            "days_left": max(0, math.ceil((shop.plan_expires_at - now).total_seconds() / 86400)),
            "is_active": shop.is_active,
        }
        for shop in rows
    ]
