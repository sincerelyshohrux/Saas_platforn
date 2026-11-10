"""Dirty-day pipeline: orders mark days dirty, a task recomputes them idempotently.

- mark_dirty(shop_id, day) is called inside the order transaction (create/edit/cancel/return);
- process_dirty_days() locks queued rows with SKIP LOCKED, rebuilds each (shop, day) and removes the row;
- recompute_day() deletes and re-inserts the day's rows, so running it twice gives the same result.
"""

from __future__ import annotations

import zlib
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import connection, transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.dates import TASHKENT, day_end_exclusive, day_start

from .models import DailyAgentStat, DailyCustomerStat, DailyProductStat, DailyShopStat, StatsDirtyDay

ZERO = Decimal("0")
MONEY_FIELD = DecimalField(max_digits=20, decimal_places=2)
COST_FIELD = DecimalField(max_digits=26, decimal_places=5)


def tashkent_date(moment) -> date:
    return timezone.localtime(moment, TASHKENT).date()


def mark_dirty(shop_id, day: date) -> None:
    """Queue (shop, day) for recompute. UPSERT, not "do nothing": if a worker is recomputing this day
    right now it holds the row lock, so this waits and then re-inserts the row after the worker deletes
    it — a change committed after the worker's snapshot is therefore never lost."""
    StatsDirtyDay.objects.bulk_create(
        [StatsDirtyDay(shop_id=shop_id, date=day, marked_at=timezone.now())],
        update_conflicts=True,
        unique_fields=["shop", "date"],
        update_fields=["marked_at"],
    )
    if getattr(settings, "STATS_RECOMPUTE_ON_COMMIT", False):
        from .tasks import process_dirty_days

        transaction.on_commit(process_dirty_days.delay)


class _Bucket:
    __slots__ = ("orders", "revenue", "cost", "quantity", "bonus_quantity", "returns_value")

    def __init__(self):
        self.orders: set = set()
        self.revenue = ZERO
        self.cost = ZERO
        self.quantity = ZERO
        self.bonus_quantity = ZERO
        self.returns_value = ZERO


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


def _lock_shop_day(shop_id, day: date) -> None:
    """Serialise recomputes of the same (shop, day) (transaction-scoped PostgreSQL advisory lock)."""
    key = zlib.crc32(f"stats:{shop_id}:{day.isoformat()}".encode())
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [7301, key - 2**31])


@transaction.atomic
def recompute_day(shop_id, day: date) -> DailyShopStat:
    """Rebuild every statistics row of one shop for one Tashkent day."""
    from apps.orders.models import OrderItem, OrderReturnItem, OrderStatus, ReturnMode

    _lock_shop_day(shop_id, day)
    start, end = day_start(day), day_end_exclusive(day)
    shop_bucket = _Bucket()
    by_agent: dict = defaultdict(_Bucket)
    by_product: dict = defaultdict(_Bucket)
    by_customer: dict = defaultdict(_Bucket)

    # Sales: orders created that day and not cancelled.
    sales = (
        OrderItem.objects.filter(shop_id=shop_id, order__created_at__gte=start, order__created_at__lt=end)
        .exclude(order__status=OrderStatus.CANCELLED)
        .values("order_id", "order__created_by_id", "order__customer_id", "product_id", "is_bonus")
        .annotate(
            qty_sum=Sum("quantity"),
            revenue_sum=Coalesce(Sum("line_total"), ZERO, output_field=MONEY_FIELD),
            cost_sum=Coalesce(
                Sum(ExpressionWrapper(F("quantity") * F("unit_cost"), output_field=COST_FIELD)),
                ZERO,
                output_field=COST_FIELD,
            ),
        )
    )
    for row in sales:
        targets = (
            shop_bucket,
            by_agent[row["order__created_by_id"]],
            by_product[row["product_id"]],
            by_customer[row["order__customer_id"]],
        )
        for bucket in targets:
            bucket.orders.add(row["order_id"])
            bucket.cost += row["cost_sum"]
            if row["is_bonus"]:
                bucket.bonus_quantity += row["qty_sum"]
            else:
                bucket.revenue += row["revenue_sum"]
                bucket.quantity += row["qty_sum"]

    # Returns made that day (of orders from any day).
    returns = (
        OrderReturnItem.objects.filter(
            order_return__shop_id=shop_id,
            order_return__created_at__gte=start,
            order_return__created_at__lt=end,
        )
        .values(
            "order_return__order__created_by_id",
            "order_return__order__customer_id",
            "order_item__product_id",
            "is_bonus",
            "mode",
        )
        .annotate(
            qty_sum=Sum("quantity"),
            value_sum=Coalesce(Sum("value"), ZERO, output_field=MONEY_FIELD),
            cost_sum=Coalesce(
                Sum(ExpressionWrapper(F("quantity") * F("order_item__unit_cost"), output_field=COST_FIELD)),
                ZERO,
                output_field=COST_FIELD,
            ),
        )
    )
    for row in returns:
        targets = (
            shop_bucket,
            by_agent[row["order_return__order__created_by_id"]],
            by_product[row["order_item__product_id"]],
            by_customer[row["order_return__order__customer_id"]],
        )
        for bucket in targets:
            if not row["is_bonus"]:
                bucket.revenue -= row["value_sum"]
                bucket.returns_value += row["value_sum"]
                bucket.cost -= row["cost_sum"]
                bucket.quantity -= row["qty_sum"]
            elif row["mode"] == ReturnMode.CHARGE:
                bucket.revenue += row["value_sum"]  # excess bonus paid for = income
                bucket.returns_value -= row["value_sum"]
            else:
                bucket.cost -= row["cost_sum"]  # bonus goods came back
                bucket.bonus_quantity -= row["qty_sum"]

    def figures(bucket: _Bucket) -> dict:
        revenue, cost = _q2(bucket.revenue), _q2(bucket.cost)
        return {
            "orders_count": len(bucket.orders),
            "revenue": revenue,
            "cost": cost,
            "profit": revenue - cost,
        }

    common = {"shop_id": shop_id, "date": day}
    for model in (DailyShopStat, DailyAgentStat, DailyProductStat, DailyCustomerStat):
        model.objects.filter(**common).delete()
    stat = DailyShopStat.objects.create(
        **common,
        **figures(shop_bucket),
        items_sold=shop_bucket.quantity,
        returns_value=_q2(shop_bucket.returns_value),
    )
    DailyAgentStat.objects.bulk_create(
        [DailyAgentStat(**common, agent_id=key, **figures(b)) for key, b in by_agent.items()]
    )
    DailyProductStat.objects.bulk_create(
        [
            DailyProductStat(
                **common, product_id=key, quantity=b.quantity, bonus_quantity=b.bonus_quantity, **figures(b)
            )
            for key, b in by_product.items()
        ]
    )
    DailyCustomerStat.objects.bulk_create(
        [DailyCustomerStat(**common, customer_id=key, **figures(b)) for key, b in by_customer.items()]
    )
    return stat


def process_dirty_days(limit: int = 500) -> int:
    """Recompute queued days, ONE day per short transaction.

    Concurrent workers skip rows another worker holds (SKIP LOCKED). A worker only touches the queue
    and the stats tables, never order/stock/balance rows, so it can never wait on an order transaction.
    """
    done = 0
    while done < limit:
        with transaction.atomic():
            row = StatsDirtyDay.objects.select_for_update(skip_locked=True).order_by("created_at").first()
            if row is None:
                break
            recompute_day(row.shop_id, row.date)
            row.delete()
            done += 1
    return done


def mark_recent_days(days: int = 3) -> int:
    """Safety net: re-queue the last `days` days of every shop that sold or took returns in them."""
    from apps.orders.models import Order, OrderReturn

    today = timezone.localdate(timezone=TASHKENT)
    since = day_start(today - timedelta(days=days - 1))
    pairs = set()
    for model in (Order, OrderReturn):
        for shop_id, created_at in model.objects.filter(created_at__gte=since).values_list(
            "shop_id", "created_at"
        ):
            pairs.add((shop_id, tashkent_date(created_at)))
    StatsDirtyDay.objects.bulk_create(
        [StatsDirtyDay(shop_id=shop_id, date=day) for shop_id, day in pairs], ignore_conflicts=True
    )
    return len(pairs)


def rebuild(shop_ids=None, date_from: date | None = None, date_to: date | None = None) -> int:
    """Backfill: recompute every day that has orders or returns (optionally limited)."""
    from apps.orders.models import Order, OrderReturn

    days = set()
    for model in (Order, OrderReturn):
        queryset = model.objects.all()
        if shop_ids:
            queryset = queryset.filter(shop_id__in=shop_ids)
        if date_from:
            queryset = queryset.filter(created_at__gte=day_start(date_from))
        if date_to:
            queryset = queryset.filter(created_at__lt=day_end_exclusive(date_to))
        for shop_id, created_at in queryset.values_list("shop_id", "created_at"):
            days.add((shop_id, tashkent_date(created_at)))
    for shop_id, day in sorted(days, key=lambda pair: (str(pair[0]), pair[1])):
        recompute_day(shop_id, day)
    return len(days)
