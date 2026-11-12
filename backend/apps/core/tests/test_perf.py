"""Speed check on a large shop (opt-in: it seeds ~150k rows).

    PERF=1 .venv/bin/python -m pytest apps/core/tests/test_perf.py -s -p no:randomly

Seeds one big shop with bulk inserts (customers, products, a year of orders with items, ledgers,
audit log, daily stats), refreshes PostgreSQL statistics, then times every main screen's API call
in-process (Django + database, no network): median and slowest of several runs, plus SQL query count.
Runs in the throwaway test database — the development data is not touched.
"""

import os
import random
import statistics
import time
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.tests.factories import AgentFactory, SuperAdminFactory, UserFactory
from apps.analytics.models import DailyCustomerStat, DailyProductStat, DailyShopStat
from apps.audit.models import AuditLog
from apps.catalog.models import Category, Product
from apps.customers.models import Customer
from apps.debts.models import DebtEntry, DebtKind
from apps.inventory.models import MovementKind, StockMovement
from apps.orders.models import Order, OrderItem, OrderSource, OrderStatus
from apps.shops.tests.factories import ShopFactory

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(os.environ.get("PERF") != "1", reason="speed check: run with PERF=1"),
]

CUSTOMERS = 3000
PRODUCTS = 1500
ORDERS = 20000
ITEMS_PER_ORDER = 3
LEDGER_ROWS = 20000
AUDIT_ROWS = 20000
SHOPS = 300
RUNS = 7
BUDGET_MS = 300  # median per request; anything slower is listed as a failure

SHOP_SCREENS = [
    ("Bosh sahifa: savdo", "/api/v1/analytics/summary/"),
    ("Analitika: 12 oy", "/api/v1/analytics/monthly/?months=12"),
    ("Analitika: top mahsulot", "/api/v1/analytics/top-products/"),
    ("Analitika: top mijoz", "/api/v1/analytics/customers-top/"),
    ("Buyurtmalar ro'yxati", "/api/v1/orders/"),
    ("Buyurtmalar: holat filtri", "/api/v1/orders/?status=new"),
    ("Buyurtmalar: qidiruv", "/api/v1/orders/?search=Mijoz 12"),
    ("Mijozlar ro'yxati", "/api/v1/customers/"),
    ("Mijozlar: qidiruv", "/api/v1/customers/?search=G'ayrat"),
    ("Mahsulotlar ro'yxati", "/api/v1/products/"),
    ("Mahsulotlar: qidiruv", "/api/v1/products/?search=Mahsulot 77"),
    ("Mahsulot avtoto'ldirish", "/api/v1/products/search/?q=P01"),
    ("Ombor statistikasi", "/api/v1/products/stats/"),
    ("Ombor harakatlari", "/api/v1/stock/movements/"),
    ("Qarzdorlar", "/api/v1/debts/"),
    ("Qarz statistikasi", "/api/v1/debts/stats/"),
    ("Xarita: mijozlar", "/api/v1/map/customers/"),
    ("AI: qarzdorlar", None),
]
ADMIN_SCREENS = [
    ("Platforma paneli", "/api/v1/admin/overview/"),
    ("Do'konlar ro'yxati", "/api/v1/admin/shops/"),
    ("Do'kon profili", "SHOP_PROFILE"),
    ("Audit jurnali", "/api/v1/admin/audit-logs/"),
    ("Audit: do'kon bo'yicha", "SHOP_AUDIT"),
]


def _spread(rows, field, days=365):
    """bulk_create stamps "now": move rows back randomly over the last `days` days (one UPDATE)."""
    table = rows.model._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {table} SET {field} = now() - (random() * %s) * interval '1 day' WHERE shop_id = %s",  # noqa: S608
            [days, str(rows.shop_id)],
        )


class _Rows:
    def __init__(self, model, shop_id):
        self.model, self.shop_id = model, shop_id


def seed():
    rng = random.Random(42)
    shop = ShopFactory(name="Katta ulgurji", latitude=D("41.3"), longitude=D("69.24"))
    admin = UserFactory(shop=shop)
    agents = [AgentFactory(shop=shop) for _ in range(15)]
    authors = [admin, *agents]

    categories = Category.objects.bulk_create(Category(shop=shop, name=f"Kategoriya {i}") for i in range(40))
    products = Product.objects.bulk_create(
        Product(
            shop=shop,
            code=f"P{i:05d}",
            name=f"Mahsulot {i}",
            category=rng.choice(categories),
            price=D(rng.randrange(1000, 200000)),
            cost_price=D(rng.randrange(500, 150000)),
            stock=D(rng.randrange(0, 2000)),
            min_stock=D(rng.choice([0, 10, 50])),
        )
        for i in range(PRODUCTS)
    )
    names = ["Gʻayrat", "Oʻrinboy", "Dilshod", "Nodira", "Sardor", "Mijoz"]
    customers = Customer.objects.bulk_create(
        Customer(
            shop=shop,
            name=f"{rng.choice(names)} {i}",
            phone=f"+99890{i:07d}",
            balance=D(rng.choice([0, 0, rng.randrange(1000, 900000), -rng.randrange(1000, 90000)])),
            latitude=D("41.30") + D(rng.randrange(0, 9999)) / D(100000),
            longitude=D("69.20") + D(rng.randrange(0, 9999)) / D(100000),
            created_by=admin,
        )
        for i in range(CUSTOMERS)
    )

    statuses = [
        OrderStatus.NEW,
        OrderStatus.CONFIRMED,
        OrderStatus.DELIVERED,
        OrderStatus.DELIVERED,
        OrderStatus.CANCELLED,
    ]
    orders = []
    for number in range(1, ORDERS + 1):
        author = rng.choice(authors)
        total = D(rng.randrange(10000, 3000000))
        paid = min(total, D(rng.choice([0, rng.randrange(0, 3000000)])))
        orders.append(
            Order(
                shop=shop,
                number=number,
                customer=rng.choice(customers),
                created_by=author,
                source=OrderSource.ADMIN if author is admin else OrderSource.AGENT,
                status=rng.choice(statuses),
                total=total,
                paid_amount=paid,
                debt_amount=total - paid,
                previous_balance=D(0),
                new_balance=total - paid,
            )
        )
    orders = Order.objects.bulk_create(orders, batch_size=2000)
    _spread(_Rows(Order, shop.id), "created_at")
    items = []
    for order in orders:
        for position, product in enumerate(rng.sample(products, ITEMS_PER_ORDER)):
            quantity = D(rng.randrange(1, 20))
            items.append(
                OrderItem(
                    order=order,
                    shop=shop,
                    product=product,
                    product_code=product.code,
                    product_name=product.name,
                    unit=product.unit,
                    quantity=quantity,
                    unit_price=product.price,
                    unit_cost=product.cost_price,
                    line_total=product.price * quantity,
                    position=position,
                )
            )
    OrderItem.objects.bulk_create(items, batch_size=5000)

    DebtEntry.objects.bulk_create(
        (
            DebtEntry(
                shop=shop,
                customer=rng.choice(customers),
                kind=rng.choice([DebtKind.SALE, DebtKind.PAYMENT, DebtKind.MANUAL_PAYMENT]),
                amount=D(rng.choice([-1, 1]) * rng.randrange(1000, 500000)),
                balance_after=D(0),
                created_by=admin,
            )
            for _ in range(LEDGER_ROWS)
        ),
        batch_size=5000,
    )
    StockMovement.objects.bulk_create(
        (
            StockMovement(
                shop=shop,
                product=rng.choice(products),
                kind=rng.choice([MovementKind.IN, MovementKind.SALE]),
                quantity=D(rng.choice([-1, 1]) * rng.randrange(1, 200)),
                balance_after=D(0),
                created_by=admin,
            )
            for _ in range(LEDGER_ROWS)
        ),
        batch_size=5000,
    )
    AuditLog.objects.bulk_create(
        (
            AuditLog(
                shop=shop, user=rng.choice(authors), action=rng.choice(["order.created", "debt.payment"])
            )
            for _ in range(AUDIT_ROWS)
        ),
        batch_size=5000,
    )
    _spread(_Rows(AuditLog, shop.id), "created_at")

    # A year of pre-aggregated analytics (what the dashboards actually read).
    today = timezone.localdate()
    days = [today - timedelta(days=offset) for offset in range(365)]
    DailyShopStat.objects.bulk_create(
        DailyShopStat(
            shop=shop, date=day, orders_count=55, revenue=D("8000000"), cost=D("6000000"), profit=D("2000000")
        )
        for day in days
    )
    DailyProductStat.objects.bulk_create(
        (
            DailyProductStat(
                shop=shop,
                date=day,
                product=product,
                quantity=D(5),
                revenue=D(50000),
                cost=D(40000),
                profit=D(10000),
            )
            for day in days
            for product in rng.sample(products, 30)
        ),
        batch_size=5000,
    )
    DailyCustomerStat.objects.bulk_create(
        (
            DailyCustomerStat(
                shop=shop,
                date=day,
                customer=customer,
                orders_count=1,
                revenue=D(90000),
                cost=D(70000),
                profit=D(20000),
            )
            for day in days
            for customer in rng.sample(customers, 40)
        ),
        batch_size=5000,
    )
    for _ in range(SHOPS):
        UserFactory(shop=ShopFactory())
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE")
    return shop, admin


def timed(client, url) -> tuple[float, float, int, int]:
    durations, queries, status = [], 0, 0
    for run in range(RUNS + 1):
        cache.clear()  # cold every time: cached endpoints are measured at their real cost
        with CaptureQueriesContext(connection) as captured:
            started = time.perf_counter()
            response = (
                client.post(url[1], url[2], format="json") if isinstance(url, tuple) else client.get(url)
            )
            elapsed = (time.perf_counter() - started) * 1000
        status, queries = response.status_code, len(captured)
        if run:  # first run warms Python/DB caches
            durations.append(elapsed)
    return statistics.median(durations), max(durations), queries, status


def test_speed_on_a_large_shop(auth_client):
    started = time.perf_counter()
    shop, admin = seed()
    seeded = time.perf_counter() - started
    owner = auth_client(SuperAdminFactory())
    client = auth_client(admin)

    rows, slow = [], []
    for label, url in SHOP_SCREENS + ADMIN_SCREENS:
        if url is None:
            target, who = ("post", "/api/v1/shop/assistant/quick/", {"intent": "top_debtors"}), client
        elif url == "SHOP_PROFILE":
            target, who = f"/api/v1/admin/shops/{shop.id}/overview/", owner
        elif url == "SHOP_AUDIT":
            target, who = f"/api/v1/admin/audit-logs/?shop={shop.id}", owner
        else:
            target, who = url, owner if url.startswith("/api/v1/admin/") else client
        median, worst, queries, status = timed(who, target)
        rows.append(f"{label:28} {median:8.1f} {worst:8.1f} {queries:6} {status:5}")
        if status != 200 or median > BUDGET_MS:
            slow.append(f"{label}: {median:.0f} ms, HTTP {status}")

    header = f"{'ekran (API)':28} {'median':>8} {'eng sekin':>8} {'SQL':>6} {'HTTP':>5}"
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_size_pretty(pg_database_size(current_database()))")
        size = cursor.fetchone()[0]
    print(
        f"\nMa'lumot: {CUSTOMERS} mijoz, {PRODUCTS} mahsulot, {ORDERS} buyurtma"
        f" ({ORDERS * ITEMS_PER_ORDER} qator), {LEDGER_ROWS * 2} ledger, {AUDIT_ROWS} audit,"
        f" {SHOPS + 1} do'kon; baza {size}; seed {seeded:.0f} s\n"
        f"Vaqt millisekundda, {RUNS} marta o'lchangan (kesh o'chirilgan)\n{header}\n" + "\n".join(rows)
    )
    assert not slow, slow
