import contextlib
import random
import threading
import uuid
from decimal import Decimal

import pytest
from django.db import connection
from django.db.models import Sum

from apps.audit.models import AuditLog
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.core.errors import BusinessError
from apps.inventory import services
from apps.inventory.models import MovementKind, StockMovement
from apps.inventory.services import StockChange, apply_stock_changes

ADD = "/api/v1/stock/add/"
ADJUST = "/api/v1/stock/adjust/"
MOVES = "/api/v1/stock/movements/"


def ledger_sum(product) -> Decimal:
    return StockMovement.objects.filter(product=product).aggregate(total=Sum("quantity"))["total"] or Decimal(
        0
    )


def post(client, url, data, key=None):
    return client.post(url, data, format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()))


@pytest.mark.django_db
class TestServices:
    def test_apply_collects_all_shortages_and_changes_nothing(self, shop_admin):
        shop = shop_admin.shop
        a = ProductFactory(shop=shop, code="A")
        b = ProductFactory(shop=shop, code="B")
        c = ProductFactory(shop=shop, code="C")
        services.add_stock(shop_admin, a.id, "5")
        services.add_stock(shop_admin, c.id, "1")

        with pytest.raises(BusinessError) as exc:
            apply_stock_changes(
                shop.id,
                [
                    StockChange(a.id, Decimal("-3"), MovementKind.SALE),
                    StockChange(a.id, Decimal("-3"), MovementKind.BONUS),  # merged: needs 6, has 5
                    StockChange(b.id, Decimal("-1"), MovementKind.SALE),
                    StockChange(c.id, Decimal("-1"), MovementKind.SALE),  # fine on its own
                ],
            )
        assert exc.value.code == "insufficient_stock"
        assert exc.value.fields == {
            "items": ["A " + a.name + ": kerak 6, bor 5", "B " + b.name + ": kerak 1, bor 0"]
        }
        for product, expected in ((a, "5"), (b, "0"), (c, "1")):
            product.refresh_from_db()
            assert product.stock == Decimal(expected)
        assert StockMovement.objects.count() == 2

    def test_ledger_equals_cached_balance_after_random_operations(self, shop_admin):
        products = [ProductFactory(shop=shop_admin.shop) for _ in range(5)]
        rng = random.Random(42)
        for _ in range(300):
            product = rng.choice(products)
            delta = Decimal(rng.randint(-5, 8) or 1)
            with contextlib.suppress(BusinessError):  # shortages are expected in a random walk
                services.change_stock(shop_admin.shop_id, product.id, delta, MovementKind.ADJUST)
        for product in products:
            product.refresh_from_db()
            assert product.stock >= 0
            assert product.stock == ledger_sum(product)
            last = StockMovement.objects.filter(product=product).order_by("-id").first()
            assert last is None or last.balance_after == product.stock

    def test_add_stock_validates_unit(self, shop_admin):
        pieces = ProductFactory(shop=shop_admin.shop, unit="dona")
        sugar = ProductFactory(shop=shop_admin.shop, unit="kg")
        from rest_framework.exceptions import ValidationError

        with pytest.raises(ValidationError):
            services.add_stock(shop_admin, pieces.id, "2.5")
        assert services.add_stock(shop_admin, sugar.id, "2.505").stock == Decimal("2.505")

    def test_db_constraint_blocks_negative_stock(self, shop_admin):
        from django.db import IntegrityError, transaction

        product = ProductFactory(shop=shop_admin.shop)
        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(stock=Decimal("-1"))


@pytest.mark.django_db
class TestAddStockApi:
    def test_add(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        response = post(
            auth_client(shop_admin), ADD, {"product_id": str(product.id), "quantity": "10", "note": "Kirim"}
        )
        assert response.status_code == 201
        assert response.json() == {"product_id": str(product.id), "stock": "10.000"}
        movement = StockMovement.objects.get(product=product)
        assert movement.kind == "IN" and movement.note == "Kirim" and movement.created_by_id == shop_admin.id

    def test_idempotent_retry_adds_once(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        client, key = auth_client(shop_admin), uuid.uuid4()
        data = {"product_id": str(product.id), "quantity": "3"}
        assert post(client, ADD, data, key).json()["stock"] == "3.000"
        assert post(client, ADD, data, key).json()["stock"] == "3.000"
        product.refresh_from_db()
        assert product.stock == Decimal("3")
        assert StockMovement.objects.filter(product=product).count() == 1

    def test_key_required(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        response = auth_client(shop_admin).post(
            ADD, {"product_id": str(product.id), "quantity": "1"}, format="json"
        )
        assert response.status_code == 400
        assert response.json()["code"] == "idempotency_key_required"

    @pytest.mark.parametrize("quantity", ["0", "-1", "1000001", "1.5"])
    def test_quantity_validation(self, auth_client, shop_admin, quantity):
        product = ProductFactory(shop=shop_admin.shop, unit="dona")
        response = post(auth_client(shop_admin), ADD, {"product_id": str(product.id), "quantity": quantity})
        assert response.status_code == 400

    def test_inactive_product_rejected(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, is_active=False)
        response = post(auth_client(shop_admin), ADD, {"product_id": str(product.id), "quantity": "1"})
        assert response.status_code == 400
        assert "product_id" in response.json()["fields"]

    def test_foreign_product_is_404(self, auth_client, shop_admin, other_shop):
        product = ProductFactory(shop=other_shop)
        response = post(auth_client(shop_admin), ADD, {"product_id": str(product.id), "quantity": "1"})
        assert response.status_code == 404
        product.refresh_from_db()
        assert product.stock == 0

    def test_agent_forbidden(self, auth_client, agent):
        product = ProductFactory(shop=agent.shop)
        assert (
            post(auth_client(agent), ADD, {"product_id": str(product.id), "quantity": "1"}).status_code == 403
        )
        assert auth_client(agent).get(MOVES).status_code == 403


@pytest.mark.django_db
class TestAdjustApi:
    def test_negative_adjust_and_audit(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        services.add_stock(shop_admin, product.id, "10")
        response = post(
            auth_client(shop_admin),
            ADJUST,
            {"product_id": str(product.id), "quantity": "-4", "reason": "Singan"},
        )
        assert response.json()["stock"] == "6.000"
        log = AuditLog.objects.get(action="stock.adjusted")
        assert log.new["delta"] == "-4.000" and log.new["reason"] == "Singan"

    def test_cannot_go_negative(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, code="Q1")
        response = post(
            auth_client(shop_admin),
            ADJUST,
            {"product_id": str(product.id), "quantity": "-1", "reason": "Sanoq"},
        )
        assert response.status_code == 400
        assert response.json()["code"] == "insufficient_stock"
        assert response.json()["fields"]["items"] == [f"Q1 {product.name}: kerak 1, bor 0"]

    @pytest.mark.parametrize(
        "data", [{"quantity": "0", "reason": "abc"}, {"quantity": "1"}, {"quantity": "1", "reason": "x"}]
    )
    def test_validation(self, auth_client, shop_admin, data):
        product = ProductFactory(shop=shop_admin.shop)
        assert (
            post(auth_client(shop_admin), ADJUST, {"product_id": str(product.id), **data}).status_code == 400
        )


@pytest.mark.django_db
class TestMovementsApi:
    def test_cursor_list_filters_and_tenancy(self, auth_client, shop_admin, other_shop):
        a = ProductFactory(shop=shop_admin.shop)
        b = ProductFactory(shop=shop_admin.shop)
        foreign = ProductFactory(shop=other_shop)
        services.add_stock(shop_admin, a.id, "5")
        services.add_stock(shop_admin, b.id, "2")
        services.adjust_stock(shop_admin, a.id, "-1", "Sanoq")
        services.change_stock(other_shop.id, foreign.id, Decimal("9"), MovementKind.IN)
        client = auth_client(shop_admin)

        body = client.get(MOVES).json()
        assert set(body) == {"next", "previous", "results"}
        rows = body["results"]
        assert [r["kind"] for r in rows] == ["ADJUST", "IN", "IN"]  # newest first
        assert rows[0]["quantity"] == "-1.000" and rows[0]["balance_after"] == "4.000"
        assert rows[0]["created_by_name"]

        assert len(client.get(f"{MOVES}?product={a.id}").json()["results"]) == 2
        assert len(client.get(f"{MOVES}?kind=IN").json()["results"]) == 2
        assert client.get(f"{MOVES}?product={foreign.id}").json()["results"] == []

        page = client.get(f"{MOVES}?page_size=2").json()
        assert len(page["results"]) == 2 and page["next"]

    def test_date_filter_uses_tashkent_day(self, auth_client, shop_admin):
        import time_machine

        product = ProductFactory(shop=shop_admin.shop)
        with time_machine.travel("2026-11-09 23:30:00+05:00", tick=False):  # 18:30 UTC
            services.add_stock(shop_admin, product.id, "1")
        with time_machine.travel("2026-11-10 00:30:00+05:00", tick=False):  # 19:30 UTC, next Tashkent day
            services.add_stock(shop_admin, product.id, "1")
        client = auth_client(shop_admin)
        assert len(client.get(f"{MOVES}?date_from=2026-11-09&date_to=2026-11-09").json()["results"]) == 1
        assert len(client.get(f"{MOVES}?date_from=2026-11-10").json()["results"]) == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_sales_never_oversell(shop_admin):
    """Two parallel transactions each take 3 of 5 units: exactly one succeeds (row lock on PostgreSQL)."""
    product = ProductFactory(shop=shop_admin.shop)
    services.add_stock(shop_admin, product.id, "5")
    results: list[str] = []
    barrier = threading.Barrier(2)

    def worker():
        try:
            barrier.wait()
            services.change_stock(shop_admin.shop_id, product.id, Decimal("-3"), MovementKind.SALE)
            results.append("ok")
        except BusinessError:
            results.append("short")
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    product.refresh_from_db()
    assert sorted(results) == ["ok", "short"]
    assert product.stock == Decimal("2")
    assert product.stock == ledger_sum(product)
