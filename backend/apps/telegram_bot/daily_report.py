"""Evening summary for the shop owner in Telegram: today's sales, debts that need a call, stock that runs out.

Plain database figures, no AI. Stock forecast: what is left ÷ the average sold per day over the last
`SALES_WINDOW_DAYS` days (cancelled orders excluded).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, Sum
from django.db.models.functions import Coalesce

from apps.core.dates import day_end_exclusive, day_start

from .texts import money, text

ZERO = Decimal("0.00")
SUM_FIELD = DecimalField(max_digits=20, decimal_places=2)
QTY_FIELD = DecimalField(max_digits=20, decimal_places=3)
SALES_WINDOW_DAYS = 14
RUNS_OUT_WITHIN_DAYS = 3
MAX_LINES = 5


@dataclass
class StockLine:
    name: str
    unit: str
    stock: Decimal
    days_left: Decimal | None  # None = already sold out


@dataclass
class DailyReport:
    day: date
    orders: int = 0
    revenue: Decimal = ZERO
    paid: Decimal = ZERO
    collected: Decimal = ZERO  # debt payments taken today (separately from new orders)
    overdue_count: int = 0
    overdue_total: Decimal = ZERO
    overdue_top: list[tuple[str, Decimal, int]] = field(default_factory=list)  # name, balance, days late
    due_tomorrow_count: int = 0
    due_tomorrow_total: Decimal = ZERO
    stock: list[StockLine] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (
            self.orders or self.collected or self.overdue_count or self.due_tomorrow_count or self.stock
        )


def _sales(report: DailyReport, shop_id) -> None:
    from apps.orders.models import Order, OrderStatus

    totals = (
        Order.objects.filter(
            shop_id=shop_id,
            created_at__gte=day_start(report.day),
            created_at__lt=day_end_exclusive(report.day),
        )
        .exclude(status=OrderStatus.CANCELLED)
        .aggregate(
            count=Count("id"),
            revenue=Coalesce(Sum("total"), ZERO, output_field=SUM_FIELD),
            paid=Coalesce(Sum("paid_amount"), ZERO, output_field=SUM_FIELD),
        )
    )
    report.orders, report.revenue, report.paid = totals["count"], totals["revenue"], totals["paid"]


def _collected(report: DailyReport, shop_id) -> None:
    from apps.debts.models import DebtEntry, DebtKind

    total = DebtEntry.objects.filter(
        shop_id=shop_id,
        kind=DebtKind.MANUAL_PAYMENT,
        created_at__gte=day_start(report.day),
        created_at__lt=day_end_exclusive(report.day),
    ).aggregate(total=Coalesce(Sum("amount"), ZERO, output_field=SUM_FIELD))["total"]
    report.collected = -total  # payments are stored as negative amounts


def _debts(report: DailyReport, shop_id) -> None:
    from apps.customers.models import Customer

    owing = Customer.objects.filter(shop_id=shop_id, is_active=True, balance__gt=0)
    overdue = owing.filter(debt_due_date__lt=report.day)
    totals = overdue.aggregate(
        count=Count("id"), total=Coalesce(Sum("balance"), ZERO, output_field=SUM_FIELD)
    )
    report.overdue_count, report.overdue_total = totals["count"], totals["total"]
    report.overdue_top = [
        (name, balance, (report.day - due).days)
        for name, balance, due in overdue.order_by("-balance", "name").values_list(
            "name", "balance", "debt_due_date"
        )[:3]
    ]
    tomorrow = owing.filter(debt_due_date=report.day + timedelta(days=1)).aggregate(
        count=Count("id"), total=Coalesce(Sum("balance"), ZERO, output_field=SUM_FIELD)
    )
    report.due_tomorrow_count, report.due_tomorrow_total = tomorrow["count"], tomorrow["total"]


def _stock(report: DailyReport, shop_id) -> None:
    from apps.catalog.models import Product
    from apps.orders.models import OrderItem, OrderStatus

    start = report.day - timedelta(days=SALES_WINDOW_DAYS - 1)
    sold = dict(
        OrderItem.objects.filter(
            shop_id=shop_id,
            order__created_at__gte=day_start(start),
            order__created_at__lt=day_end_exclusive(report.day),
        )
        .exclude(order__status=OrderStatus.CANCELLED)
        .values_list("product_id")
        .annotate(quantity=Coalesce(Sum("quantity"), Decimal("0"), output_field=QTY_FIELD))
        .values_list("product_id", "quantity")
    )
    if not sold:
        return
    lines = []
    products = Product.objects.filter(shop_id=shop_id, is_active=True, pk__in=sold)
    for product in products.only("name", "unit", "stock"):
        per_day = sold[product.pk] / SALES_WINDOW_DAYS
        if per_day <= 0:
            continue
        if product.stock <= 0:
            lines.append(StockLine(product.name, product.unit, product.stock, None))
            continue
        days_left = product.stock / per_day
        if days_left <= RUNS_OUT_WITHIN_DAYS:
            lines.append(StockLine(product.name, product.unit, product.stock, days_left))
    lines.sort(key=lambda line: (line.days_left is not None, line.days_left or 0, line.name))
    report.stock = lines[:MAX_LINES]


def build(shop_id, day: date) -> DailyReport:
    report = DailyReport(day=day)
    _sales(report, shop_id)
    _collected(report, shop_id)
    _debts(report, shop_id)
    _stock(report, shop_id)
    return report


def _quantity(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.001")).normalize(), "f")


def render(report: DailyReport, shop_name: str, lang: str) -> str:
    parts = [text(lang, "daily_title", shop=shop_name, date=report.day.strftime("%d.%m.%Y"))]
    if report.orders:
        parts.append(
            text(
                lang,
                "daily_sales",
                count=report.orders,
                revenue=money(report.revenue),
                paid=money(report.paid),
                credit=money(max(report.revenue - report.paid, ZERO)),
            )
        )
    else:
        parts.append(text(lang, "daily_no_sales"))
    if report.collected > 0:
        parts.append(text(lang, "daily_collected", amount=money(report.collected)))
    if report.overdue_count:
        lines = [text(lang, "daily_overdue", count=report.overdue_count, total=money(report.overdue_total))]
        lines += [
            text(lang, "daily_overdue_line", name=name, amount=money(balance), days=days)
            for name, balance, days in report.overdue_top
        ]
        parts.append("\n".join(lines))
    if report.due_tomorrow_count:
        parts.append(
            text(
                lang,
                "daily_due_tomorrow",
                count=report.due_tomorrow_count,
                total=money(report.due_tomorrow_total),
            )
        )
    if report.stock:
        lines = [text(lang, "daily_stock")]
        for line in report.stock:
            if line.days_left is None:
                lines.append(text(lang, "daily_stock_out", name=line.name))
            else:
                lines.append(
                    text(
                        lang,
                        "daily_stock_line",
                        name=line.name,
                        stock=_quantity(line.stock),
                        unit=line.unit,
                        days=max(1, round(line.days_left)),
                    )
                )
        parts.append("\n".join(lines))
    return "\n\n".join(parts)
