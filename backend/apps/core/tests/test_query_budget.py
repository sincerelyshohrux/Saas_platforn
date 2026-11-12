"""N+1 guard for every list/dashboard endpoint.

The shop is filled with one "batch" of everything (customers, products, orders, debts, trips, staff…),
each endpoint's SQL query count is measured, more batches are added, and the count must not grow.
A growing count means a query runs per row (N+1).
"""

import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.tests.factories import AgentFactory, DriverFactory, UserFactory
from apps.agents.services import record_location
from apps.billing.models import PaymentRequest, RequestStatus
from apps.bonuses.tests.factories import BonusRuleFactory
from apps.catalog.models import Category, Product
from apps.customers.tests.factories import CustomerFactory
from apps.delivery.models import Vehicle
from apps.orders.tests.test_orders import order_data, post, stocked
from apps.shops.models import Shop
from apps.shops.services import extend_subscription
from apps.shops.tests.factories import ShopFactory
from apps.telegram_bot.tests.test_telegram import TG_ID, init_data

pytestmark = pytest.mark.django_db

SHOP_ADMIN = [
    "/api/v1/agents/",
    "/api/v1/agents/active/",
    "/api/v1/agents/live-locations/",
    "/api/v1/agents/stats/",
    "/api/v1/analytics/customers-top/",
    "/api/v1/analytics/top-products/",
    "/api/v1/analytics/sources/",
    "/api/v1/analytics/summary/",
    "/api/v1/analytics/monthly/",
    "/api/v1/bonuses/report/",
    "/api/v1/bonuses/rules/",
    "/api/v1/categories/",
    "/api/v1/customers/",
    "/api/v1/debts/",
    "/api/v1/debts/advances/",
    "/api/v1/debts/stats/",
    "/api/v1/delivery/live/",
    "/api/v1/delivery/report/",
    "/api/v1/delivery/queue/",
    "/api/v1/delivery/trips/",
    "/api/v1/drivers/",
    "/api/v1/map/customers/",
    "/api/v1/orders/",
    "/api/v1/orders/live/?since=2020-01-01T00:00:00Z",
    "/api/v1/products/",
    "/api/v1/products/search/?q=Mahsulot",
    "/api/v1/products/stats/",
    "/api/v1/stock/movements/",
    "/api/v1/vehicles/",
    "/api/v1/shop/billing/",
    "/api/v1/shop/settings/",
    "/api/v1/shop/subscription/",
]
SUPER_ADMIN = [
    "/api/v1/admin/audit-logs/",
    "/api/v1/admin/overview/",
    "/api/v1/admin/payment-requests/?status=all",
    "/api/v1/admin/shops/",
    "/api/v1/admin/shops/map/",
    "/api/v1/admin/subscription-payments/",
    "/api/v1/admin/subscriptions/expiring/?days=365",
    "/api/v1/admin/telegram/",
]
DRIVER = ["/api/v1/driver/trips/"]
TMA = ["/api/v1/tma/products/", "/api/v1/tma/categories/", "/api/v1/tma/orders/"]


class World:
    def __init__(self, auth_client, api_client, shop_admin, super_admin):
        self.shop = shop_admin.shop
        Shop.objects.filter(pk=self.shop.pk).update(latitude=D("41.3"), longitude=D("69.24"))
        self.admin = auth_client(shop_admin)
        self.super = auth_client(super_admin)
        self.super_admin = super_admin
        self.auth_client = auth_client
        self.driver = DriverFactory(shop=self.shop)
        self.driver_client = auth_client(self.driver)
        self.tma_customer = CustomerFactory(shop=self.shop, telegram_id=TG_ID, name="Telegram mijoz")
        self.batches = 0
        self.tma = None

    def tma_client(self, api_client):
        from rest_framework.test import APIClient

        if self.tma is None:
            access = api_client.post(
                "/api/v1/tma/auth/", {"init_data": init_data(), "shop": self.shop.slug}, format="json"
            ).json()["access"]
            self.tma = APIClient()
            self.tma.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return self.tma

    def add_batch(self):
        """One more of everything, created through the real services/API where it matters."""
        n = self.batches = self.batches + 1
        shop = self.shop
        category = Category.objects.create(shop=shop, name=f"Kategoriya {n}")
        product = stocked(
            shop, qty="500", code=f"P{n}", name=f"Mahsulot {n}", price=D("10000"), cost_price=D("7000")
        )
        Product.objects.filter(pk=product.pk).update(category=category, weight_kg=D("1"), min_stock=D("600"))
        BonusRuleFactory(shop=shop, product=product)
        customer = CustomerFactory(shop=shop, name=f"Mijoz {n}", latitude=D("41.31"), longitude=D("69.25"))
        agent = AgentFactory(shop=shop, full_name=f"Agent {n}")
        record_location(agent, D("41.30"), D("69.20"), 10)
        agent_client = self.auth_client(agent)
        # Agent order on credit, admin order paid partly + confirmed, a Telegram customer's order.
        assert post(agent_client, order_data(customer, [(product, 2)])).status_code == 201
        order = post(self.admin, order_data(customer, [(product, 3)], paid="5000")).json()
        self.admin.patch(f"/api/v1/orders/{order['id']}/status/", {"status": "confirmed"}, format="json")
        assert post(self.admin, order_data(self.tma_customer, [(product, 1)])).status_code == 201
        self.admin.post(
            "/api/v1/debts/entries/",
            {"customer_id": str(customer.id), "type": "payment", "amount": "1000"},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        advance = CustomerFactory(shop=shop, name=f"Avans {n}")
        self.admin.post(
            "/api/v1/debts/entries/",
            {"customer_id": str(advance.id), "type": "payment", "amount": "2000"},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        # A planned delivery trip with its own vehicle and driver.
        vehicle = Vehicle.objects.create(
            shop=shop, plate_number=f"01A{100 + n}BC", name="Damas", capacity_kg=D("900")
        )
        driver = DriverFactory(shop=shop) if n > 1 else self.driver
        trip = self.admin.post(
            "/api/v1/delivery/trips/",
            {
                "date": timezone.localdate().isoformat(),
                "vehicle_id": str(vehicle.id),
                "driver_id": str(driver.id),
                "order_ids": [order["id"]],
            },
            format="json",
        )
        assert trip.status_code == 201, trip.json()
        # Platform side: another shop with an admin, a paid subscription and a receipt under review.
        other = ShopFactory(plan_expires_at=timezone.now() + timedelta(days=20 + n))
        other_admin = UserFactory(shop=other)
        extend_subscription(other, period="1m", amount=D("150000"), actor=self.super_admin, method="cash")
        PaymentRequest.objects.create(
            shop=other,
            reference=f"KRV-T{n:05d}",
            period="1m",
            amount=D("150000"),
            list_amount=D("150000"),
            discount_percent=D("0"),
            created_by=other_admin,
            status=RequestStatus.SUBMITTED,
            submitted_at=timezone.now(),
        )


def measure(client, url) -> tuple[int, int]:
    cache.clear()  # cached endpoints must be measured cold
    with CaptureQueriesContext(connection) as queries:
        response = client.get(url)
    return response.status_code, len(queries)


@pytest.fixture
def world(auth_client, api_client, shop_admin, super_admin, settings):
    settings.STATS_RECOMPUTE_ON_COMMIT = False
    return World(auth_client, api_client, shop_admin, super_admin)


def snapshot(world, api_client) -> dict[str, tuple[int, int]]:
    result = {}
    for url in SHOP_ADMIN:
        result[url] = measure(world.admin, url)
    for url in SUPER_ADMIN:
        result[url] = measure(world.super, url)
    for url in DRIVER:
        result[url] = measure(world.driver_client, url)
    tma = world.tma_client(api_client)
    for url in TMA:
        result[url] = measure(tma, url)
    return result


def test_query_count_does_not_grow_with_rows(world, api_client, capsys):
    world.add_batch()
    small = snapshot(world, api_client)
    for _ in range(3):
        world.add_batch()
    large = snapshot(world, api_client)

    report = [f"{'endpoint':55} {'1 batch':>8} {'4 batches':>10}"]
    grown, failed = [], []
    for url, (status, count) in small.items():
        big_status, big_count = large[url]
        report.append(f"{url:55} {count:>8} {big_count:>10}")
        if status != 200 or big_status != 200:
            failed.append(f"{url}: HTTP {status}/{big_status}")
        elif big_count > count:
            grown.append(f"{url}: {count} → {big_count} queries")
    with capsys.disabled():
        print("\n" + "\n".join(report))
    assert not failed, failed
    assert not grown, "N+1 (query count grows with rows): " + "; ".join(grown)
