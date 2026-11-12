"""Read-only, shop-scoped tools for the assistant.

Every tool takes the caller's `shop_id` (never from the question) and returns plain JSON: money and
quantities as strings, dates as ISO strings. The same functions back the "quick question" buttons
today and will be offered to an LLM as tools once a provider is configured — so they must stay
read-only and must never take a shop id from user input.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, DecimalField, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.analytics import services as analytics
from apps.core.dates import TASHKENT, day_end_exclusive, day_start
from apps.core.search import text_contains

ZERO = Decimal("0.00")
SUM_FIELD = DecimalField(max_digits=20, decimal_places=2)
MAX_LIMIT = 20


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal | UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value


def _limit(value: Any, default: int = 5) -> int:
    try:
        return max(1, min(int(value), MAX_LIMIT))
    except (TypeError, ValueError):
        return default


def sales_summary(shop_id, month: str | None = None) -> dict:
    """This month's (or YYYY-MM) orders, revenue, profit and change vs the previous month."""
    data = analytics.summary(shop_id, month)
    keys = (
        "month",
        "orders_count",
        "revenue",
        "profit",
        "average_order",
        "returns_value",
        "orders_change_pct",
        "revenue_change_pct",
        "profit_change_pct",
    )
    return _plain({key: data[key] for key in keys})


def orders_today(shop_id) -> dict:
    """Today's orders (Tashkent time) by status, with the total of non-cancelled ones."""
    from apps.orders.models import Order, OrderStatus

    day = timezone.localdate(timezone=TASHKENT)
    orders = Order.objects.filter(
        shop_id=shop_id, created_at__gte=day_start(day), created_at__lt=day_end_exclusive(day)
    )
    by_status = dict(orders.values_list("status").annotate(count=Count("id")).values_list("status", "count"))
    live = orders.exclude(status=OrderStatus.CANCELLED).aggregate(
        count=Count("id"),
        total=Coalesce(Sum("total"), ZERO, output_field=SUM_FIELD),
        paid=Coalesce(Sum("paid_amount"), ZERO, output_field=SUM_FIELD),
    )
    return _plain(
        {
            "date": day,
            "count": live["count"],
            "total": live["total"],
            "paid": live["paid"],
            "by_status": {status: by_status.get(status, 0) for status in OrderStatus.values},
        }
    )


def top_debtors(shop_id, limit: int = 5) -> dict:
    """Customers who owe the most (balance > 0), plus the shop's total receivable."""
    from apps.customers.models import Customer

    owing = Customer.objects.filter(shop_id=shop_id, balance__gt=0)
    totals = owing.aggregate(count=Count("id"), total=Coalesce(Sum("balance"), ZERO, output_field=SUM_FIELD))
    rows = owing.order_by("-balance", "name").values("id", "name", "phone", "balance")[: _limit(limit)]
    return _plain({"count": totals["count"], "total": totals["total"], "items": list(rows)})


def top_products(shop_id, month: str | None = None, limit: int = 5) -> dict:
    """Best-selling products of the month by revenue."""
    period = analytics.month_period(month)
    rows = analytics.top_products(shop_id, month, _limit(limit))
    items = [
        {key: row[key] for key in ("product_id", "code", "name", "unit", "quantity", "revenue", "profit")}
        for row in rows
    ]
    return _plain({"month": period.month, "items": items})


def low_stock(shop_id, limit: int = 10) -> dict:
    """Active products at or below their minimum stock (or sold out)."""
    from apps.catalog.models import Product

    short = Product.objects.filter(shop_id=shop_id, is_active=True).filter(
        Q(stock__lte=F("min_stock"), min_stock__gt=0) | Q(stock__lte=0)
    )
    rows = short.order_by("stock", "name").values("id", "code", "name", "unit", "stock", "min_stock")
    return _plain({"count": short.count(), "items": list(rows[: _limit(limit, 10)])})


def agent_stats(shop_id, month: str | None = None) -> dict:
    """Orders taken by each agent this month (cancelled excluded), best first."""
    from apps.core.roles import Role
    from apps.orders.models import Order, OrderStatus

    period = analytics.month_period(month)
    rows = (
        Order.objects.filter(
            shop_id=shop_id,
            created_by__role=Role.AGENT,
            created_at__gte=day_start(period.start),
            created_at__lt=day_end_exclusive(period.end),
        )
        .exclude(status=OrderStatus.CANCELLED)
        .values("created_by_id", "created_by__full_name", "created_by__username")
        .annotate(count=Count("id"), total=Coalesce(Sum("total"), ZERO, output_field=SUM_FIELD))
        .order_by("-total")
    )
    items = [
        {
            "agent_id": row["created_by_id"],
            "name": row["created_by__full_name"] or row["created_by__username"],
            "count": row["count"],
            "total": row["total"],
        }
        for row in rows
    ]
    return _plain({"month": period.month, "items": items})


def customer_balance(shop_id, query: str = "") -> dict:
    """Find customers by name or phone and show what they owe (> 0) or have prepaid (< 0)."""
    from apps.customers.models import Customer

    text = (query or "").strip()[:100]
    if len(text) < 2:
        return {"query": text, "items": []}
    digits = "".join(ch for ch in text if ch.isdigit())
    match = text_contains("name", text)
    if len(digits) >= 4:
        match |= Q(phone__contains=digits)
    rows = (
        Customer.objects.filter(shop_id=shop_id)
        .filter(match)
        .order_by("-is_active", "name")
        .values("id", "name", "phone", "balance", "is_active")[:5]
    )
    return _plain({"query": text, "items": list(rows)})


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    # JSON-schema "properties" for the arguments an LLM may pass (shop id is never one of them).
    parameters: dict
    run: Callable[..., dict]


MONTH_PARAM = {"month": {"type": "string", "pattern": r"^\d{4}-\d{2}$", "description": "YYYY-MM"}}
LIMIT_PARAM = {"limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT}}

TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool("sales_summary", sales_summary.__doc__ or "", MONTH_PARAM, sales_summary),
        Tool("orders_today", orders_today.__doc__ or "", {}, orders_today),
        Tool("top_debtors", top_debtors.__doc__ or "", LIMIT_PARAM, top_debtors),
        Tool("top_products", top_products.__doc__ or "", {**MONTH_PARAM, **LIMIT_PARAM}, top_products),
        Tool("low_stock", low_stock.__doc__ or "", LIMIT_PARAM, low_stock),
        Tool("agent_stats", agent_stats.__doc__ or "", MONTH_PARAM, agent_stats),
        Tool(
            "customer_balance",
            customer_balance.__doc__ or "",
            {"query": {"type": "string", "description": "Customer name or phone"}},
            customer_balance,
        ),
    )
}

# Buttons that work with no LLM: each is one tool called with default arguments.
QUICK_INTENTS = ("sales_summary", "orders_today", "top_debtors", "low_stock", "top_products", "agent_stats")


def run_tool(shop_id, name: str, arguments: dict | None = None) -> dict:
    tool = TOOLS[name]
    allowed = {key: value for key, value in (arguments or {}).items() if key in tool.parameters}
    return tool.run(shop_id, **allowed)
