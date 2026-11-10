import io
import random
import threading
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pdfplumber
import pytest
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.tests.factories import AgentFactory
from apps.audit.models import AuditLog
from apps.bonuses.models import BonusApplication, BonusRule
from apps.bonuses.tests.factories import BonusRuleFactory
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.debts.models import DebtEntry
from apps.inventory.models import MovementKind, StockMovement
from apps.inventory.services import StockChange, apply_stock_changes
from apps.orders import services
from apps.orders.models import Order, OrderCounter

ORDERS = "/api/v1/orders/"


def stocked(shop, qty="100", **kwargs) -> Product:
    product = ProductFactory(shop=shop, **kwargs)
    with transaction.atomic():
        apply_stock_changes(shop.id, [StockChange(product.id, D(qty), MovementKind.IN)])
    product.refresh_from_db()
    return product


def post(client, data, key=None):
    return client.post(ORDERS, data, format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()))


def order_data(customer, lines, paid="0", comment=""):
    return {
        "customer_id": str(customer.id),
        "items": [{"product_id": str(p.id), "quantity": str(q)} for p, q in lines],
        "paid_amount": paid,
        "comment": comment,
    }


def ledger(customer) -> D:
    return DebtEntry.objects.filter(customer=customer).aggregate(s=Sum("amount"))["s"] or D("0")


def stock_ledger(product) -> D:
    return StockMovement.objects.filter(product=product).aggregate(s=Sum("quantity"))["s"] or D("0")


def assert_consistent(*objects):
    for obj in objects:
        obj.refresh_from_db()
        if isinstance(obj, Customer):
            assert obj.balance == ledger(obj)
        else:
            assert obj.stock == stock_ledger(obj)


@pytest.fixture
def setup(shop_admin):
    shop = shop_admin.shop
    return {
        "shop": shop,
        "customer": CustomerFactory(shop=shop, name="Gʻayrat Oʻzbekov", phone="+998901234567"),
        "pen": stocked(shop, code="P1", name="Ruchka", price=D("1500.50"), cost_price=D("1000")),
        "book": stocked(shop, code="B1", name="Daftar", price=D("12500"), cost_price=D("9000")),
        "rice": stocked(shop, code="R1", name="Guruch", price=D("14000"), cost_price=D("11000"), unit="kg"),
    }


@pytest.mark.django_db
class TestCreate:
    def test_create_full_effects(self, auth_client, shop_admin, setup):
        customer, pen, book, rice = setup["customer"], setup["pen"], setup["book"], setup["rice"]
        client = auth_client(shop_admin)
        response = post(
            client, order_data(customer, [(pen, 3), (book, 2), (rice, "2.5"), (pen, 1)], paid="10000")
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        # 4 × 1500.50 + 2 × 12500 + 2.5 × 14000 = 6002 + 25000 + 35000
        assert body["total"] == "66002.00"
        assert body["paid_amount"] == "10000.00" and body["debt_amount"] == "56002.00"
        assert body["previous_balance"] == "0.00" and body["new_balance"] == "56002.00"
        assert body["number"] == 1 and body["source"] == "admin" and body["status"] == "new"
        assert [(i["product_code"], i["quantity"]) for i in body["items"]] == [
            ("P1", "4.000"),
            ("B1", "2.000"),
            ("R1", "2.500"),
        ]
        assert body["customer_balance"] == "56002.00"
        pen.refresh_from_db()
        assert pen.stock == D("96")
        kinds = list(DebtEntry.objects.filter(customer=customer).order_by("id").values_list("kind", "amount"))
        assert kinds == [("SALE", D("66002.00")), ("PAYMENT", D("-10000.00"))]
        customer.refresh_from_db()
        assert customer.last_order_at is not None
        assert AuditLog.objects.filter(action="order.created").count() == 1
        assert_consistent(customer, pen, book, rice)

        second = post(client, order_data(customer, [(book, 1)])).json()
        assert second["number"] == 2 and second["previous_balance"] == "56002.00"
        assert second["new_balance"] == "68502.00"

    def test_price_snapshot(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        body = post(client, order_data(setup["customer"], [(setup["book"], 1)])).json()
        Product.objects.filter(pk=setup["book"].pk).update(price=D("99999"), name="Yangi nom")
        detail = client.get(f"{ORDERS}{body['id']}/").json()
        assert (
            detail["items"][0]["unit_price"] == "12500.00" and detail["items"][0]["product_name"] == "Daftar"
        )

    def test_bonus_lines_and_stock_checked_together(self, auth_client, shop_admin, setup):
        shop, customer = setup["shop"], setup["customer"]
        product = stocked(shop, qty="10", code="S1", price=D("1000"))
        BonusRuleFactory(shop=shop, product=product, buy_qty=10, bonus_qty=1)
        client = auth_client(shop_admin)
        response = post(client, order_data(customer, [(product, 10)]))
        assert response.status_code == 400 and response.json()["code"] == "insufficient_stock"
        assert "kerak 11, bor 10" in response.json()["fields"]["items"][0]
        apply_stock_changes(shop.id, [StockChange(product.id, D(1), MovementKind.IN)])
        body = post(client, order_data(customer, [(product, 10)])).json()
        lines = [(i["quantity"], i["is_bonus"], i["line_total"]) for i in body["items"]]
        assert lines == [("10.000", False, "10000.00"), ("1.000", True, "0.00")]
        assert body["total"] == "10000.00"
        assert body["bonus_summary"] == [
            {"product_id": str(product.id), "times": 1, "bonus_qty": "1.000", "product_name": product.name}
        ]
        kinds = sorted(StockMovement.objects.filter(order_id=body["id"]).values_list("kind", "quantity"))
        assert kinds == [("BONUS", D("-1")), ("SALE", D("-10"))]
        assert BonusApplication.objects.get(order_id=body["id"]).bonus_qty == D(1)

    @pytest.mark.parametrize(
        ("patch", "field"),
        [
            ({"paid_amount": "999999"}, "paid_amount"),
            ({"items": []}, "items"),
            ({"items": [{"product_id": "PEN", "quantity": "1.5"}]}, "items"),
            ({"items": [{"product_id": "PEN", "quantity": "0"}]}, "items"),
            ({"items": [{"product_id": "PEN", "quantity": "100001"}]}, "items"),
        ],
    )
    def test_validation(self, auth_client, shop_admin, setup, patch, field):
        data = order_data(setup["customer"], [(setup["pen"], 1)])
        if "items" in patch:
            patch = {"items": [{**i, "product_id": str(setup["pen"].id)} for i in patch["items"]]}
        response = post(auth_client(shop_admin), {**data, **patch})
        assert response.status_code == 400
        assert any(key.split(".")[0] == field for key in response.json()["fields"])

    def test_inactive_and_foreign_references(self, auth_client, shop_admin, setup, other_shop):
        client = auth_client(shop_admin)
        Product.objects.filter(pk=setup["pen"].pk).update(is_active=False)
        response = post(client, order_data(setup["customer"], [(setup["pen"], 1)]))
        assert response.status_code == 400 and "faol emas" in response.json()["fields"]["items"][0]
        inactive_customer = CustomerFactory(shop=setup["shop"], is_active=False)
        assert post(client, order_data(inactive_customer, [(setup["book"], 1)])).status_code == 400
        assert (
            post(client, order_data(CustomerFactory(shop=other_shop), [(setup["book"], 1)])).status_code
            == 404
        )
        foreign = stocked(other_shop)
        assert post(client, order_data(setup["customer"], [(foreign, 1)])).status_code == 404

    def test_too_many_lines(self, auth_client, shop_admin, setup):
        data = order_data(setup["customer"], [(setup["pen"], 1)] * 201)
        assert post(auth_client(shop_admin), data).status_code == 400

    def test_failed_order_changes_nothing(self, auth_client, shop_admin, setup):
        shop, customer, pen, book = setup["shop"], setup["customer"], setup["pen"], setup["book"]
        rule = BonusRuleFactory(shop=shop, buy_qty=1, bonus_qty=1, budget_total=D(50))
        client = auth_client(shop_admin)
        post(client, order_data(customer, [(book, 1)]))  # counter = 1
        rule.refresh_from_db()
        used = rule.budget_used
        response = post(client, order_data(customer, [(pen, 5), (book, 500)]))
        assert response.status_code == 400
        pen.refresh_from_db()
        rule.refresh_from_db()
        assert pen.stock == D("100") and rule.budget_used == used
        assert OrderCounter.objects.get(shop=shop).last_number == 1
        assert Order.objects.count() == 1
        assert_consistent(customer, pen, book)

    def test_idempotent_replay(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        key = uuid.uuid4()
        data = order_data(setup["customer"], [(setup["book"], 1)])
        first = post(client, data, key)
        second = post(client, data, key)
        assert first.status_code == second.status_code == 201
        assert first.json()["id"] == second.json()["id"]
        assert Order.objects.count() == 1
        assert post(client, {**data, "comment": "x"}, key).status_code == 422
        assert client.post(ORDERS, data, format="json").status_code == 400  # key required


@pytest.mark.django_db
class TestPreview:
    def test_preview_writes_nothing(self, auth_client, shop_admin, setup):
        shop = setup["shop"]
        BonusRuleFactory(shop=shop, buy_qty=2, bonus_qty=1)
        client = auth_client(shop_admin)
        data = {
            "customer_id": str(setup["customer"].id),
            "items": [{"product_id": str(setup["pen"].id), "quantity": "99"}],
        }
        body = client.post(f"{ORDERS}preview/", data, format="json").json()
        line = body["lines"][0]
        assert line["bonus_qty"] == "49.000" and line["shortage"] == "48.000"
        assert line["line_total"] == "148549.50" and body["total"] == "148549.50"
        assert body["customer_balance"] == "0.00"
        assert Order.objects.count() == 0 and BonusRule.objects.get().budget_used == 0


@pytest.mark.django_db
class TestAgents:
    def test_agent_sees_only_own_orders(self, auth_client, shop_admin, agent, setup):
        other_agent = AgentFactory(shop=setup["shop"])
        mine = post(auth_client(agent), order_data(setup["customer"], [(setup["pen"], 1)])).json()
        assert mine["source"] == "agent" and mine["customer_balance"] is None
        theirs = post(auth_client(other_agent), order_data(setup["customer"], [(setup["pen"], 1)])).json()
        admin_order = post(auth_client(shop_admin), order_data(setup["customer"], [(setup["pen"], 1)])).json()
        client = auth_client(agent)
        assert [o["id"] for o in client.get(ORDERS).json()["results"]] == [mine["id"]]
        for other in (theirs, admin_order):
            assert client.get(f"{ORDERS}{other['id']}/").status_code == 404
            assert client.get(f"{ORDERS}{other['id']}/receipt/").status_code == 404
        assert client.get(f"{ORDERS}{mine['id']}/receipt/").status_code == 200
        assert (
            client.patch(f"{ORDERS}{mine['id']}/status/", {"status": "confirmed"}, format="json").status_code
            == 403
        )
        edited = client.patch(
            f"{ORDERS}{mine['id']}/",
            {"items": [{"product_id": str(setup["book"].id), "quantity": "1"}]},
            format="json",
        )
        assert edited.status_code == 200 and edited.json()["total"] == "12500.00"
        assert auth_client(shop_admin).get(ORDERS).json()["count"] == 3


@pytest.mark.django_db
class TestEdit:
    def test_edit_reverses_and_reapplies(self, auth_client, shop_admin, setup):
        shop, customer, pen, book = setup["shop"], setup["customer"], setup["pen"], setup["book"]
        BonusRuleFactory(shop=shop, product=book, buy_qty=2, bonus_qty=1, budget_total=D(10))
        client = auth_client(shop_admin)
        order = post(client, order_data(customer, [(pen, 10), (book, 4)], paid="5000")).json()
        assert book_stock(book) == D(100 - 6)
        response = client.patch(
            f"{ORDERS}{order['id']}/",
            {
                "items": [{"product_id": str(book.id), "quantity": "2"}],
                "paid_amount": "20000",
                "comment": "o'zgardi",
            },
            format="json",
        )
        assert response.status_code == 200, response.json()
        body = response.json()
        assert body["number"] == order["number"] and body["total"] == "25000.00"
        assert body["paid_amount"] == "20000.00" and body["comment"] == "o'zgardi"
        assert [(i["product_code"], i["quantity"], i["is_bonus"]) for i in body["items"]] == [
            ("B1", "2.000", False),
            ("B1", "1.000", True),
        ]
        assert book_stock(book) == D(97) and book_stock(pen) == D(100)
        rule = BonusRule.objects.get()
        assert rule.budget_used == D(1)
        customer.refresh_from_db()
        assert customer.balance == D("5000.00") == D(body["new_balance"])
        assert_consistent(customer, pen, book)
        assert AuditLog.objects.filter(action="order.updated").count() == 1
        # lowering the paid amount gives money back as a REFUND entry
        client.patch(f"{ORDERS}{order['id']}/", {"paid_amount": "0"}, format="json")
        customer.refresh_from_db()
        assert customer.balance == D("25000.00")
        assert DebtEntry.objects.filter(customer=customer, kind="REFUND").count() == 1
        assert_consistent(customer)

    def test_only_new_orders_are_editable(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        order = post(client, order_data(setup["customer"], [(setup["pen"], 1)])).json()
        client.patch(f"{ORDERS}{order['id']}/status/", {"status": "confirmed"}, format="json")
        response = client.patch(f"{ORDERS}{order['id']}/", {"comment": "x"}, format="json")
        assert response.status_code == 400 and response.json()["code"] == "order_not_editable"

    def test_paid_cannot_exceed_new_total(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        order = post(client, order_data(setup["customer"], [(setup["book"], 2)], paid="25000")).json()
        response = client.patch(
            f"{ORDERS}{order['id']}/",
            {"items": [{"product_id": str(setup["book"].id), "quantity": "1"}]},
            format="json",
        )
        assert response.status_code == 400 and "paid_amount" in response.json()["fields"]


def book_stock(product) -> D:
    product.refresh_from_db()
    return product.stock


@pytest.mark.django_db
class TestStatus:
    @pytest.mark.parametrize(
        ("path", "target", "ok"),
        [
            ([], "confirmed", True),
            ([], "delivered", False),
            ([], "cancelled", True),
            (["confirmed"], "delivered", True),
            (["confirmed"], "cancelled", True),
            (["confirmed", "delivered"], "cancelled", False),
            (["cancelled"], "confirmed", False),
            (["confirmed", "delivered"], "confirmed", False),
        ],
    )
    def test_transition_matrix(self, auth_client, shop_admin, setup, path, target, ok):
        client = auth_client(shop_admin)
        order = post(client, order_data(setup["customer"], [(setup["pen"], 1)])).json()
        for step in path:
            assert (
                client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json").status_code
                == 200
            )
        response = client.patch(f"{ORDERS}{order['id']}/status/", {"status": target}, format="json")
        assert (response.status_code == 200) is ok
        if not ok:
            assert response.json()["code"] == "invalid_transition"

    def test_cancel_restores_everything_but_keeps_payment(self, auth_client, shop_admin, setup):
        shop, customer, book = setup["shop"], setup["customer"], setup["book"]
        rule = BonusRuleFactory(shop=shop, buy_qty=2, bonus_qty=1, budget_total=D(2))
        client = auth_client(shop_admin)
        order = post(client, order_data(customer, [(book, 4)], paid="50000")).json()
        rule.refresh_from_db()
        assert rule.budget_used == D(2) and rule.is_active is False
        body = client.patch(f"{ORDERS}{order['id']}/status/", {"status": "cancelled"}, format="json").json()
        assert body["status"] == "cancelled" and body["cancelled_at"]
        assert book_stock(book) == D(100)
        rule.refresh_from_db()
        assert rule.budget_used == 0 and rule.is_active is False  # not re-activated
        customer.refresh_from_db()
        assert customer.balance == D("-50000.00")  # the payment stays as an advance
        assert_consistent(customer, book)
        assert AuditLog.objects.filter(action="order.status_changed").count() == 1


@pytest.mark.django_db
class TestReturns:
    def deliver(self, client, order):
        for step in ("confirmed", "delivered"):
            client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json")

    def test_partial_return_without_bonus(self, auth_client, shop_admin, setup):
        customer, pen, rice = setup["customer"], setup["pen"], setup["rice"]
        client = auth_client(shop_admin)
        order = post(client, order_data(customer, [(pen, 10), (rice, "3.5")])).json()
        url = f"{ORDERS}{order['id']}/returns/"
        item = {i["product_code"]: i for i in order["items"]}
        data = {"items": [{"order_item_id": item["R1"]["id"], "quantity": "1.25"}], "reason": "nam"}
        assert (
            client.post(url, data, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())).json()["code"]
            == "order_not_returnable"
        )
        self.deliver(client, order)
        preview = client.post(f"{url}preview/", data, format="json").json()
        assert preview["value"] == "17500.00" and preview["excess_bonus"] == []
        response = client.post(url, data, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
        assert response.status_code == 201 and response.json()["number"] == 1
        assert book_stock(rice) == D("97.75")
        customer.refresh_from_db()
        assert customer.balance == D(order["total"]) - D("17500")
        too_many = {"items": [{"order_item_id": item["R1"]["id"], "quantity": "2.5"}]}
        response = client.post(url, too_many, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
        assert response.status_code == 400 and "ko'pi bilan 2.250" in response.json()["fields"]["items"][0]
        detail = client.get(f"{ORDERS}{order['id']}/").json()
        assert detail["returns"][0]["total_value"] == "17500.00"
        assert {i["product_code"]: i["returned_quantity"] for i in detail["items"]}["R1"] == "1.250"
        assert_consistent(customer, pen, rice)

    @pytest.mark.parametrize(
        ("mode", "balance_drop", "stock_back"), [("return", "12500", 2), ("charge", "0", 1)]
    )
    def test_excess_bonus(self, auth_client, shop_admin, setup, mode, balance_drop, stock_back):
        shop, customer, book = setup["shop"], setup["customer"], setup["book"]
        rule = BonusRuleFactory(shop=shop, product=book, buy_qty=10, bonus_qty=1, budget_total=D(5))
        client = auth_client(shop_admin)
        order = post(client, order_data(customer, [(book, 10)])).json()
        self.deliver(client, order)
        main = next(i for i in order["items"] if not i["is_bonus"])
        url = f"{ORDERS}{order['id']}/returns/"
        data = {"items": [{"order_item_id": main["id"], "quantity": "1"}]}
        preview = client.post(f"{url}preview/", data, format="json").json()
        assert preview["excess_bonus"] == [
            {
                "product_id": str(book.id),
                "product_name": "Daftar",
                "quantity": "1.000",
                "unit_price": "12500.00",
                "charge_value": "12500.00",
            }
        ]
        missing = client.post(url, data, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
        assert missing.status_code == 400 and "excess_bonus" in missing.json()["fields"]
        before = book_stock(book)
        response = client.post(
            url,
            {**data, "excess_bonus": [{"product_id": str(book.id), "mode": mode}]},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        assert response.status_code == 201, response.json()
        assert book_stock(book) == before + stock_back
        customer.refresh_from_db()
        assert customer.balance == D("125000") - D(balance_drop)
        rule.refresh_from_db()
        assert rule.budget_used == 0
        assert_consistent(customer, book)
        # a second return of the remaining 9 has no excess left to settle
        again = client.post(
            f"{url}preview/", {"items": [{"order_item_id": main["id"], "quantity": "9"}]}, format="json"
        ).json()
        assert again["excess_bonus"] == []

    def test_agent_cannot_return(self, auth_client, agent, setup):
        order = post(auth_client(agent), order_data(setup["customer"], [(setup["pen"], 1)])).json()
        response = auth_client(agent).post(
            f"{ORDERS}{order['id']}/returns/preview/", {"items": []}, format="json"
        )
        assert response.status_code == 403


@pytest.mark.django_db
class TestReadEndpoints:
    def test_receipt_pdf(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        from apps.debts.services import record_manual_entry

        record_manual_entry(shop_admin, setup["customer"].id, "payment", D("7500"))  # advance 7500
        order = post(
            client, order_data(setup["customer"], [(setup["pen"], 2), (setup["rice"], "1.5")], paid="1000")
        ).json()
        response = client.get(f"{ORDERS}{order['id']}/receipt/")
        assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
        with pdfplumber.open(io.BytesIO(response.content)) as pdf:
            text = "\n".join(page.extract_text() for page in pdf.pages)
        assert f"Buyurtma #{order['number']}" in text
        assert "Gʻayrat Oʻzbekov" in text
        assert "Fiskal chek emas" in text
        assert "1,5 kg" in text and "3 001 so'm" in text
        lines = text.splitlines()
        total_index = next(i for i, line in enumerate(lines) if line.startswith("Jami:"))
        previous_index = next(i for i, line in enumerate(lines) if line.startswith("Oldingi balans:"))
        assert previous_index > total_index
        assert "Oldingi balans: −7 500 so'm" in text
        assert "Yangi umumiy qarz: 15 501 so'm" in text

    def test_list_filters(self, auth_client, shop_admin, setup):
        client = auth_client(shop_admin)
        first = post(client, order_data(setup["customer"], [(setup["pen"], 1)])).json()
        other = CustomerFactory(shop=setup["shop"], name="Boshqa", phone="+998911112233")
        second = post(client, order_data(other, [(setup["pen"], 1)])).json()
        client.patch(f"{ORDERS}{second['id']}/status/", {"status": "confirmed"}, format="json")

        def ids(**params):
            return [o["id"] for o in client.get(ORDERS, params).json()["results"]]

        assert ids() == [second["id"], first["id"]]
        assert ids(status="confirmed") == [second["id"]]
        assert ids(search=f"#{first['number']}") == [first["id"]]
        assert ids(search="boshq") == [second["id"]]
        assert ids(search="91 111 22 33") == [second["id"]]
        assert ids(customer=str(other.id)) == [second["id"]]
        today = timezone.localdate()
        assert len(ids(date_from=today.isoformat(), date_to=today.isoformat())) == 2
        assert ids(date_from=(today + timedelta(days=1)).isoformat()) == []
        live = client.get(
            f"{ORDERS}live/", {"since": (timezone.now() - timedelta(minutes=1)).isoformat()}
        ).json()
        assert len(live) == 2

    def test_customer_summary_and_orders(self, auth_client, shop_admin, setup):
        shop, customer, book = setup["shop"], setup["customer"], setup["book"]
        BonusRuleFactory(shop=shop, product=book, buy_qty=2, bonus_qty=1)
        client = auth_client(shop_admin)
        order = post(client, order_data(customer, [(book, 4)])).json()  # +2 bonus
        cancelled = post(client, order_data(customer, [(setup["pen"], 1)])).json()
        client.patch(f"{ORDERS}{cancelled['id']}/status/", {"status": "cancelled"}, format="json")
        for step in ("confirmed", "delivered"):
            client.patch(f"{ORDERS}{order['id']}/status/", {"status": step}, format="json")
        main = next(i for i in order["items"] if not i["is_bonus"])
        client.post(
            f"{ORDERS}{order['id']}/returns/",
            {
                "items": [{"order_item_id": main["id"], "quantity": "1"}],
                "excess_bonus": [{"product_id": str(book.id), "mode": "return"}],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        summary = client.get(f"/api/v1/customers/{customer.id}/summary/").json()
        # revenue 50000 − 12500; profit (3 × 3500) − (1 bonus kept × 9000)
        assert summary["orders_count"] == 1
        assert summary["revenue"] == "37500.00" and summary["profit"] == "1500.00"
        assert summary["monthly"][0]["revenue"] == "37500.00"
        rows = client.get(f"/api/v1/customers/{customer.id}/orders/").json()["results"]
        assert [r["number"] for r in rows] == [cancelled["number"], order["number"]]

    def test_tenant_isolation(self, auth_client, shop_admin, other_shop_admin, setup):
        order = post(auth_client(shop_admin), order_data(setup["customer"], [(setup["pen"], 1)])).json()
        other = auth_client(other_shop_admin)
        base = f"{ORDERS}{order['id']}/"
        assert other.get(base).status_code == 404
        assert other.get(f"{base}receipt/").status_code == 404
        assert other.patch(f"{base}status/", {"status": "confirmed"}, format="json").status_code == 404
        assert other.patch(base, {"comment": "x"}, format="json").status_code == 404
        assert other.get(ORDERS).json()["count"] == 0


@pytest.mark.django_db(transaction=True)
def test_last_unit_sold_once(shop_admin):
    shop = shop_admin.shop
    product = stocked(shop, qty="1")
    customers = [CustomerFactory(shop=shop) for _ in range(4)]
    barrier = threading.Barrier(4)
    results = []

    def worker(customer):
        try:
            barrier.wait()
            services.create_order(
                shop_admin, {"customer_id": customer.id, "items": [{"product_id": product.id, "quantity": 1}]}
            )
            results.append("ok")
        except Exception as exc:  # noqa: BLE001
            results.append(getattr(exc, "code", type(exc).__name__))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(c,)) for c in customers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["insufficient_stock"] * 3 + ["ok"]
    product.refresh_from_db()
    assert product.stock == 0 == stock_ledger(product)


@pytest.mark.django_db(transaction=True)
def test_concurrent_numbers_are_gapless(shop_admin):
    shop = shop_admin.shop
    product = stocked(shop, qty="1000")
    customers = [CustomerFactory(shop=shop) for _ in range(6)]
    barrier = threading.Barrier(6)

    def worker(customer):
        try:
            barrier.wait()
            services.create_order(
                shop_admin, {"customer_id": customer.id, "items": [{"product_id": product.id, "quantity": 2}]}
            )
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(c,)) for c in customers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(Order.objects.filter(shop=shop).values_list("number", flat=True)) == [1, 2, 3, 4, 5, 6]


@pytest.mark.django_db
def test_random_sequence_keeps_ledgers_consistent(auth_client, shop_admin, setup):
    """Create / edit / cancel / deliver / return in random order: cached balances == ledger sums."""
    rng = random.Random(7)
    shop = setup["shop"]
    BonusRuleFactory(shop=shop, buy_qty=3, bonus_qty=1, budget_total=D(20))
    customers = [setup["customer"], CustomerFactory(shop=shop)]
    products = [setup["pen"], setup["book"]]
    client = auth_client(shop_admin)
    orders = []
    for _ in range(25):
        action = rng.choice(["create", "create", "edit", "cancel", "deliver", "return"])
        if action == "create" or not orders:
            lines = [(p, rng.randint(1, 7)) for p in rng.sample(products, rng.randint(1, 2))]
            response = post(
                client, order_data(rng.choice(customers), lines, paid=str(rng.choice([0, 1000, 5000])))
            )
            if response.status_code == 201:
                orders.append(response.json()["id"])
            continue
        order_id = rng.choice(orders)
        detail = client.get(f"{ORDERS}{order_id}/").json()
        if action == "edit":
            lines = [
                {"product_id": str(p.id), "quantity": str(rng.randint(1, 6))} for p in rng.sample(products, 1)
            ]
            client.patch(f"{ORDERS}{order_id}/", {"items": lines, "paid_amount": "0"}, format="json")
        elif action == "cancel":
            client.patch(f"{ORDERS}{order_id}/status/", {"status": "cancelled"}, format="json")
        elif action == "deliver":
            for step in ("confirmed", "delivered"):
                client.patch(f"{ORDERS}{order_id}/status/", {"status": step}, format="json")
        elif detail["status"] == "delivered":
            main = [
                i
                for i in detail["items"]
                if not i["is_bonus"] and D(i["quantity"]) > D(i["returned_quantity"])
            ]
            if main:
                item = rng.choice(main)
                payload = {"items": [{"order_item_id": item["id"], "quantity": "1"}]}
                preview = client.post(f"{ORDERS}{order_id}/returns/preview/", payload, format="json").json()
                payload["excess_bonus"] = [
                    {"product_id": row["product_id"], "mode": rng.choice(["return", "charge"])}
                    for row in preview["excess_bonus"]
                ]
                client.post(
                    f"{ORDERS}{order_id}/returns/",
                    payload,
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
                )
    assert_consistent(*customers, *products)
    rule = BonusRule.objects.get()
    given = BonusApplication.objects.aggregate(s=Sum("bonus_qty"))["s"] or 0
    released = BonusApplication.objects.aggregate(s=Sum("released_qty"))["s"] or 0
    assert rule.budget_used == given - released
