import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
import time_machine
from django.core.cache import cache
from django.utils import timezone

from apps.analytics import pipeline, services
from apps.analytics.models import (
    DailyAgentStat,
    DailyCustomerStat,
    DailyProductStat,
    DailyShopStat,
    StatsDirtyDay,
)
from apps.audit.services import record
from apps.bonuses.tests.factories import BonusRuleFactory
from apps.core.dates import TASHKENT
from apps.customers.tests.factories import CustomerFactory
from apps.orders.tests.test_orders import order_data, post, stocked
from apps.shops.models import SubscriptionPayment
from apps.shops.tests.factories import ShopFactory

ORDERS = "/api/v1/orders/"


def stats(shop, day=None) -> DailyShopStat:
    day = day or timezone.localdate(timezone=TASHKENT)
    return DailyShopStat.objects.get(shop=shop, date=day)


@pytest.fixture
def data(shop_admin):
    shop = shop_admin.shop
    return {
        "shop": shop,
        "customer": CustomerFactory(shop=shop, name="Anvar"),
        "other": CustomerFactory(shop=shop, name="Bobur"),
        "book": stocked(shop, code="B1", name="Daftar", price=D("12500"), cost_price=D("9000")),
        "pen": stocked(shop, code="P1", name="Ruchka", price=D("1500.50"), cost_price=D("1000")),
    }


class TestPeriod:
    def test_current_month_compares_same_days(self):
        period = services.month_period(None, now=date(2026, 3, 30))
        assert (period.start, period.end) == (date(2026, 3, 1), date(2026, 3, 30))
        assert (period.prev_start, period.prev_end) == (date(2026, 2, 1), date(2026, 2, 28))  # clamped
        period = services.month_period(None, now=date(2026, 11, 10))
        assert (period.prev_start, period.prev_end) == (date(2026, 10, 1), date(2026, 10, 10))

    def test_past_month_is_full(self):
        period = services.month_period("2026-01", now=date(2026, 11, 10))
        assert (period.start, period.end) == (date(2026, 1, 1), date(2026, 1, 31))
        assert (period.prev_start, period.prev_end) == (date(2025, 12, 1), date(2025, 12, 31))
        assert period.month == "2026-01"

    def test_change_pct(self):
        assert services.change_pct(D("150"), D("100")) == 50.0
        assert services.change_pct(D("50"), D("100")) == -50.0
        assert services.change_pct(D("10"), D("0")) is None
        assert services.change_pct(3, 0) is None


@pytest.mark.django_db
class TestPipeline:
    def test_order_lifecycle_updates_daily_stats(self, auth_client, shop_admin, data):
        shop, book, pen = data["shop"], data["book"], data["pen"]
        BonusRuleFactory(shop=shop, product=book, buy_qty=2, bonus_qty=1)
        client = auth_client(shop_admin)
        order = post(client, order_data(data["customer"], [(book, 4), (pen, 2)])).json()
        assert StatsDirtyDay.objects.filter(shop=shop).count() == 1
        assert pipeline.process_dirty_days() == 1
        assert not StatsDirtyDay.objects.exists()
        row = stats(shop)
        # revenue 50000 + 3001; cost: 4 × 9000 + 2 bonus × 9000 + 2 × 1000
        assert (row.orders_count, row.revenue, row.cost) == (1, D("53001.00"), D("56000.00"))
        assert row.profit == D("-2999.00") and row.items_sold == D("6")
        product = DailyProductStat.objects.get(shop=shop, product=book)
        assert (product.quantity, product.bonus_quantity, product.revenue) == (D(4), D(2), D("50000.00"))
        assert DailyCustomerStat.objects.get(customer=data["customer"]).revenue == D("53001.00")
        assert DailyAgentStat.objects.get(agent=shop_admin).orders_count == 1

        # deliver and return 1 book: the 1 excess bonus comes back physically
        for step in ("confirmed", "delivered"):
            client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json")
        main = next(i for i in order["items"] if i["product_code"] == "B1" and not i["is_bonus"])
        client.post(
            f"{ORDERS}{order['id']}/returns/",
            {
                "items": [{"order_item_id": main["id"], "quantity": "1"}],
                "excess_bonus": [{"product_id": str(book.id), "mode": "return"}],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        pipeline.process_dirty_days()
        row = stats(shop)
        assert row.revenue == D("40501.00") and row.returns_value == D("12500.00")
        assert row.cost == D("38000.00") and row.profit == D("2501.00")
        assert row.items_sold == D("5")

    def test_cancel_and_charge(self, auth_client, shop_admin, data):
        shop, book = data["shop"], data["book"]
        BonusRuleFactory(shop=shop, product=book, buy_qty=2, bonus_qty=1)
        client = auth_client(shop_admin)
        cancelled = post(client, order_data(data["customer"], [(data["pen"], 3)])).json()
        client.patch(f"{ORDERS}{cancelled['id']}/status/", {"status": "cancelled"}, format="json")
        order = post(client, order_data(data["other"], [(book, 2)])).json()
        for step in ("confirmed", "delivered"):
            client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json")
        main = next(i for i in order["items"] if not i["is_bonus"])
        client.post(
            f"{ORDERS}{order['id']}/returns/",
            {
                "items": [{"order_item_id": main["id"], "quantity": "1"}],
                "excess_bonus": [{"product_id": str(book.id), "mode": "charge"}],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        pipeline.process_dirty_days()
        row = stats(shop)
        # 25000 − 12500 returned + 12500 charged; cost 3 × 9000 − 9000 returned
        assert row.orders_count == 1 and row.revenue == D("25000.00")
        assert row.cost == D("18000.00") and row.returns_value == D("0.00")
        assert not DailyCustomerStat.objects.filter(customer=data["customer"]).exists()

    def test_return_on_a_later_day_hits_that_day(self, auth_client, shop_admin, data):
        with time_machine.travel("2026-11-02 10:00:00+05:00", tick=False):
            client = auth_client(shop_admin)
            order = post(client, order_data(data["customer"], [(data["book"], 2)])).json()
            for step in ("confirmed", "delivered"):
                client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json")
        with time_machine.travel("2026-11-05 23:30:00+05:00", tick=False):  # late evening in Tashkent
            client = auth_client(shop_admin)
            client.post(
                f"{ORDERS}{order['id']}/returns/",
                {"items": [{"order_item_id": order["items"][0]["id"], "quantity": "1"}]},
                format="json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            )
        pipeline.process_dirty_days()
        assert stats(data["shop"], date(2026, 11, 2)).revenue == D("25000.00")
        returned = stats(data["shop"], date(2026, 11, 5))
        assert returned.revenue == D("-12500.00") and returned.orders_count == 0

    def test_edit_and_idempotent_recompute(self, auth_client, shop_admin, data):
        client = auth_client(shop_admin)
        order = post(client, order_data(data["customer"], [(data["book"], 2)])).json()
        client.patch(
            f"{ORDERS}{order['id']}/",
            {"items": [{"product_id": str(data["pen"].id), "quantity": "4"}]},
            format="json",
        )
        pipeline.process_dirty_days()
        today = timezone.localdate(timezone=TASHKENT)
        first = stats(data["shop"]).revenue
        pipeline.recompute_day(data["shop"].id, today)
        pipeline.recompute_day(data["shop"].id, today)
        assert stats(data["shop"]).revenue == first == D("6002.00")
        assert DailyProductStat.objects.filter(shop=data["shop"]).count() == 1

    def test_rebuild_and_recent(self, auth_client, shop_admin, data):
        post(auth_client(shop_admin), order_data(data["customer"], [(data["book"], 1)]))
        StatsDirtyDay.objects.all().delete()
        assert pipeline.rebuild() == 1
        assert stats(data["shop"]).revenue == D("12500.00")
        assert pipeline.mark_recent_days(3) == 1
        assert StatsDirtyDay.objects.count() == 1

    def test_on_commit_recompute(
        self, auth_client, shop_admin, data, django_capture_on_commit_callbacks, settings
    ):
        settings.STATS_RECOMPUTE_ON_COMMIT = True
        with django_capture_on_commit_callbacks(execute=True):
            post(auth_client(shop_admin), order_data(data["customer"], [(data["book"], 1)]))
        assert stats(data["shop"]).revenue == D("12500.00")
        assert not StatsDirtyDay.objects.exists()


@pytest.mark.django_db
class TestShopApi:
    @pytest.fixture
    def filled(self, shop_admin, data):
        shop = data["shop"]
        rows = [
            (date(2026, 10, 3), 2, "100000", "30000"),
            (date(2026, 10, 25), 1, "999999", "1"),  # outside the "same days" window
            (date(2026, 11, 2), 3, "150000", "60000"),
            (date(2026, 11, 9), 1, "50000", "-10000"),
        ]
        for day, orders, revenue, profit in rows:
            DailyShopStat.objects.create(
                shop=shop,
                date=day,
                orders_count=orders,
                revenue=D(revenue),
                profit=D(profit),
                cost=D(revenue) - D(profit),
            )
        DailyProductStat.objects.create(
            shop=shop,
            date=date(2026, 11, 2),
            product=data["book"],
            quantity=D(8),
            revenue=D("100000"),
            profit=D("28000"),
        )
        DailyProductStat.objects.create(
            shop=shop,
            date=date(2026, 11, 9),
            product=data["pen"],
            quantity=D(40),
            revenue=D("60000"),
            profit=D("20000"),
        )
        DailyProductStat.objects.create(
            shop=shop,
            date=date(2026, 11, 9),
            product=data["book"],
            quantity=D(1),
            revenue=D("12500"),
            profit=D("3500"),
        )
        DailyCustomerStat.objects.create(
            shop=shop,
            date=date(2026, 11, 2),
            customer=data["customer"],
            orders_count=2,
            revenue=D("90000"),
            profit=D("1"),
        )
        DailyCustomerStat.objects.create(
            shop=shop,
            date=date(2026, 11, 9),
            customer=data["other"],
            orders_count=1,
            revenue=D("110000"),
            profit=D("2"),
        )
        return shop

    def test_summary(self, auth_client, shop_admin, filled):
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            body = auth_client(shop_admin).get("/api/v1/analytics/summary/").json()
        assert body["month"] == "2026-11" and body["date_to"] == "2026-11-10"
        assert body["revenue"] == "200000.00" and body["profit"] == "50000.00" and body["orders_count"] == 4
        assert body["average_order"] == "50000.00"
        assert body["prev_revenue"] == "100000.00" and body["revenue_change_pct"] == 100.0
        assert body["profit_change_pct"] == 66.7 and body["orders_change_pct"] == 100.0

    def test_summary_past_month_and_validation(self, auth_client, shop_admin, filled):
        client = auth_client(shop_admin)
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            client = auth_client(shop_admin)
            body = client.get("/api/v1/analytics/summary/", {"month": "2026-10"}).json()
            assert body["revenue"] == "1099999.00" and body["revenue_change_pct"] is None
            assert client.get("/api/v1/analytics/summary/", {"month": "2026-13"}).status_code == 400

    def test_daily_monthly_tops(self, auth_client, shop_admin, filled):
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            client = auth_client(shop_admin)
            days = client.get(
                "/api/v1/analytics/daily/", {"date_from": "2026-11-01", "date_to": "2026-11-10"}
            ).json()
            assert len(days) == 10 and days[0] == {
                "date": "2026-11-01",
                "orders_count": 0,
                "revenue": "0.00",
                "profit": "0.00",
            }
            assert days[1]["revenue"] == "150000.00"
            assert len(client.get("/api/v1/analytics/daily/").json()) == 30
            bad = client.get("/api/v1/analytics/daily/", {"date_from": "2026-11-05", "date_to": "2026-11-01"})
            assert bad.status_code == 400
            months = client.get("/api/v1/analytics/monthly/").json()
            assert len(months) == 12 and months[-1] == {
                "month": "2026-11",
                "orders_count": 4,
                "revenue": "200000.00",
                "profit": "50000.00",
            }
            assert months[-2]["revenue"] == "1099999.00"
            assert len(client.get("/api/v1/analytics/monthly/", {"months": "3"}).json()) == 3
            products = client.get("/api/v1/analytics/top-products/").json()
            assert [(p["code"], p["revenue"], p["quantity"]) for p in products] == [
                ("B1", "112500.00", "9.000"),
                ("P1", "60000.00", "40.000"),
            ]
            assert len(client.get("/api/v1/analytics/top-products/", {"limit": 1}).json()) == 1
            customers = client.get("/api/v1/analytics/customers-top/").json()
            assert [c["name"] for c in customers] == ["Bobur", "Anvar"]

    def test_sources(self, auth_client, shop_admin, agent, data):
        post(auth_client(shop_admin), order_data(data["customer"], [(data["book"], 1)]))
        post(auth_client(agent), order_data(data["customer"], [(data["pen"], 2)]))
        rows = {r["source"]: r for r in auth_client(shop_admin).get("/api/v1/analytics/sources/").json()}
        assert rows["admin"]["total"] == "12500.00" and rows["agent"]["orders_count"] == 1
        assert rows["telegram"]["orders_count"] == 0

    def test_permissions_and_isolation(self, auth_client, agent, super_admin, other_shop_admin, filled):
        for user in (agent, super_admin):
            assert auth_client(user).get("/api/v1/analytics/summary/").status_code == 403
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            body = auth_client(other_shop_admin).get("/api/v1/analytics/summary/").json()
        assert body["revenue"] == "0.00"


@pytest.mark.django_db
class TestPlatformApi:
    def test_overview(self, auth_client, super_admin, shop_admin):
        cache.clear()
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            # The fixture's shop was created at the real date: move it into the travelled month.
            type(shop_admin.shop).objects.filter(pk=shop_admin.shop_id).update(created_at=timezone.now())
            other = ShopFactory(name="Chorsu")
            DailyShopStat.objects.create(
                shop=shop_admin.shop, date=date(2026, 11, 3), orders_count=2, revenue=D("300000")
            )
            DailyShopStat.objects.create(
                shop=other, date=date(2026, 11, 4), orders_count=1, revenue=D("500000")
            )
            DailyShopStat.objects.create(
                shop=other, date=date(2026, 10, 4), orders_count=1, revenue=D("400000")
            )
            SubscriptionPayment.objects.create(
                shop=other, plan="1m", amount=D("150000"), period_start=timezone.now(), paid_at=timezone.now()
            )
            client = auth_client(super_admin)
            body = client.get("/api/v1/admin/overview/").json()
        assert body["gmv"] == "800000.00" and body["gmv_change_pct"] == 100.0
        assert body["orders"] == 3 and body["orders_change_pct"] == 200.0
        assert body["subscription_revenue"] == "150000.00"
        assert body["shops_total"] == 2 and body["shops_new_this_month"] == 2
        assert len(body["daily"]) == 10 and body["daily"][3]["gmv"] == "500000.00"
        assert [s["shop_name"] for s in body["top_shops"]] == ["Chorsu", shop_admin.shop.name]
        assert len(body["monthly_new_shops"]) == 12 and body["monthly_new_shops"][-1]["count"] == 2
        assert auth_client(shop_admin).get("/api/v1/admin/overview/").status_code == 403

    def test_expiring(self, auth_client, super_admin):
        now = timezone.now()
        soon = ShopFactory(name="Tez", plan_expires_at=now + timedelta(days=3))
        ShopFactory(name="Uzoq", plan_expires_at=now + timedelta(days=40))
        ShopFactory(name="Tugagan", plan_expires_at=now - timedelta(days=1))
        rows = auth_client(super_admin).get("/api/v1/admin/subscriptions/expiring/").json()
        assert [(r["shop_id"], r["days_left"]) for r in rows] == [(str(soon.id), 3)]
        assert (
            len(auth_client(super_admin).get("/api/v1/admin/subscriptions/expiring/", {"days": 60}).json())
            == 2
        )

    def test_audit_logs(self, auth_client, super_admin, shop_admin, other_shop):
        record("order.created", user=shop_admin, new={"number": 1})
        record("order.status_changed", user=shop_admin, new={"status": "confirmed"})
        record("shop.updated", user=super_admin, shop=other_shop)
        client = auth_client(super_admin)
        rows = client.get("/api/v1/admin/audit-logs/").json()["results"]
        assert [r["action"] for r in rows] == ["shop.updated", "order.status_changed", "order.created"]
        assert rows[1]["user"]["name"] and rows[1]["shop"]["id"] == str(shop_admin.shop_id)
        assert len(client.get("/api/v1/admin/audit-logs/", {"action": "order."}).json()["results"]) == 2
        assert (
            len(client.get("/api/v1/admin/audit-logs/", {"action": "order.created"}).json()["results"]) == 1
        )
        assert (
            len(client.get("/api/v1/admin/audit-logs/", {"shop": str(other_shop.id)}).json()["results"]) == 1
        )
        tomorrow = (timezone.localdate(timezone=TASHKENT) + timedelta(days=1)).isoformat()
        assert client.get("/api/v1/admin/audit-logs/", {"date_from": tomorrow}).json()["results"] == []
        assert auth_client(shop_admin).get("/api/v1/admin/audit-logs/").status_code == 403


@pytest.mark.django_db(transaction=True)
def test_concurrent_orders_and_recompute_workers(shop_admin, settings):
    """Orders committing while recompute workers run: no deadlock, final stats exact (PostgreSQL)."""
    import threading

    from django.db import connection

    from apps.orders import services as order_services

    settings.STATS_RECOMPUTE_ON_COMMIT = True  # every commit triggers a worker in this thread
    shop = shop_admin.shop
    product = stocked(shop, qty="1000", price=D("1000"), cost_price=D("400"))
    customers = [CustomerFactory(shop=shop) for _ in range(6)]
    barrier = threading.Barrier(6)
    errors = []

    def worker(customer):
        try:
            barrier.wait()
            for _ in range(3):
                order_services.create_order(
                    shop_admin,
                    {"customer_id": customer.id, "items": [{"product_id": product.id, "quantity": 2}]},
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(c,)) for c in customers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    pipeline.process_dirty_days()
    row = stats(shop)
    assert row.orders_count == 18 and row.revenue == D("36000.00") and row.profit == D("21600.00")
