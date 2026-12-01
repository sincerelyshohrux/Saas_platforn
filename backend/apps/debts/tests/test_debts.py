import random
import threading
import uuid
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.db.models import Sum

from apps.audit.models import AuditLog
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.debts import services
from apps.debts.models import DebtEntry, DebtKind

ENTRIES = "/api/v1/debts/entries/"
DEBTORS = "/api/v1/debts/"
ADVANCES = "/api/v1/debts/advances/"
STATS = "/api/v1/debts/stats/"


def ledger_sum(customer) -> Decimal:
    return DebtEntry.objects.filter(customer=customer).aggregate(s=Sum("amount"))["s"] or Decimal("0")


def post(client, data, key=None):
    return client.post(ENTRIES, data, format="json", HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()))


def entry(client, customer, kind, amount, note=""):
    return post(client, {"customer_id": str(customer.id), "type": kind, "amount": amount, "note": note})


@pytest.mark.django_db
class TestManualEntries:
    def test_debt_then_payment_then_advance(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        assert entry(client, customer, "debt", "150000").json()["balance"] == "150000.00"
        assert entry(client, customer, "payment", "100000.50").json()["balance"] == "49999.50"
        # overpayment is allowed and becomes an advance
        assert entry(client, customer, "payment", "60000").json()["balance"] == "-10000.50"
        customer.refresh_from_db()
        assert customer.balance == ledger_sum(customer) == Decimal("-10000.50")
        kinds = list(
            DebtEntry.objects.filter(customer=customer).order_by("id").values_list("kind", flat=True)
        )
        assert kinds == ["MANUAL_DEBT", "MANUAL_PAYMENT", "MANUAL_PAYMENT"]
        assert AuditLog.objects.filter(action="debt.entry_created").count() == 3

    def test_refund_only_from_advance(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        response = entry(client, customer, "refund", "1000")
        assert response.status_code == 400 and response.json()["code"] == "refund_without_advance"

        entry(client, customer, "payment", "5000")  # advance 5000
        response = entry(client, customer, "refund", "5000.01")
        assert response.status_code == 400 and response.json()["code"] == "refund_exceeds_advance"
        assert "amount" in response.json()["fields"]
        assert entry(client, customer, "refund", "5000").json()["balance"] == "0.00"

    @pytest.mark.parametrize(
        "data",
        [
            {"type": "debt", "amount": "0"},
            {"type": "debt", "amount": "-5"},
            {"type": "debt", "amount": "1.001"},
            {"type": "gift", "amount": "5"},
            {"type": "debt"},
        ],
    )
    def test_validation(self, auth_client, shop_admin, data):
        customer = CustomerFactory(shop=shop_admin.shop)
        response = post(auth_client(shop_admin), {"customer_id": str(customer.id), **data})
        assert response.status_code == 400

    def test_foreign_customer_is_404_and_untouched(self, auth_client, shop_admin, other_shop):
        foreign = CustomerFactory(shop=other_shop)
        response = entry(auth_client(shop_admin), foreign, "debt", "100")
        assert response.status_code == 404
        foreign.refresh_from_db()
        assert foreign.balance == 0 and not DebtEntry.objects.exists()

    def test_idempotent_replay(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        client, key = auth_client(shop_admin), uuid.uuid4()
        data = {"customer_id": str(customer.id), "type": "payment", "amount": "100"}
        first = post(client, data, key)
        second = post(client, data, key)
        assert first.json() == second.json()
        assert DebtEntry.objects.filter(customer=customer).count() == 1

    def test_agent_forbidden(self, auth_client, agent):
        customer = CustomerFactory(shop=agent.shop)
        client = auth_client(agent)
        assert entry(client, customer, "payment", "100").status_code == 403
        for url in (DEBTORS, ADVANCES, STATS):
            assert client.get(url).status_code == 403


@pytest.mark.django_db
class TestLists:
    def test_debtors_advances_stats(self, auth_client, shop_admin, other_shop):
        client = auth_client(shop_admin)
        small = CustomerFactory(shop=shop_admin.shop, name="Kichik")
        big = CustomerFactory(shop=shop_admin.shop, name="Katta")
        adv = CustomerFactory(shop=shop_admin.shop, name="Avans")
        CustomerFactory(shop=shop_admin.shop, name="Nol")
        foreign = CustomerFactory(shop=other_shop)
        entry(client, small, "debt", "1000")
        entry(client, big, "debt", "9000")
        entry(client, big, "payment", "500")
        entry(client, adv, "payment", "300")
        with transaction.atomic():
            services.add_debt_entry(
                services.lock_customer(other_shop.id, foreign.id), DebtKind.MANUAL_DEBT, 77
            )

        rows = client.get(DEBTORS).json()["results"]
        assert [(r["customer_name"], r["balance"]) for r in rows] == [
            ("Katta", "8500.00"),
            ("Kichik", "1000.00"),
        ]
        assert rows[0]["last_payment_at"] is not None and rows[1]["last_payment_at"] is None
        assert [r["customer_name"] for r in client.get(f"{DEBTORS}?search=kich").json()["results"]] == [
            "Kichik"
        ]

        advances = client.get(ADVANCES).json()["results"]
        assert [(r["customer_name"], r["balance"]) for r in advances] == [("Avans", "-300.00")]

        assert client.get(STATS).json() == {
            "total_debt": "9500.00",
            "debtors_count": 2,
            "total_advance": "300.00",
            "advances_count": 1,
            "overdue_debt": "0.00",
            "overdue_count": 0,
        }

    def test_customer_ledger_and_summary(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        customer = CustomerFactory(shop=shop_admin.shop)
        entry(client, customer, "debt", "1000", note="Eski qarz")
        entry(client, customer, "payment", "400")
        body = client.get(f"/api/v1/customers/{customer.id}/debt-entries/").json()
        assert set(body) == {"next", "previous", "results"}
        assert [(r["kind"], r["amount"], r["balance_after"]) for r in body["results"]] == [
            ("MANUAL_PAYMENT", "-400.00", "600.00"),
            ("MANUAL_DEBT", "1000.00", "1000.00"),
        ]
        assert body["results"][1]["note"] == "Eski qarz"
        assert body["results"][0]["created_by_name"]

        summary = client.get(f"/api/v1/customers/{customer.id}/summary/").json()
        assert summary["balance"] == "600.00"
        assert summary["total_debited"] == "1000.00"
        assert summary["total_paid"] == "400.00"
        assert summary["orders_count"] == 0 and summary["revenue"] == "0.00"
        assert summary["last_payment_at"] is not None


@pytest.mark.django_db
class TestLedgerInvariant:
    def test_signs_follow_kind(self, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        with transaction.atomic():
            locked = services.lock_customer(shop_admin.shop_id, customer.id)
            debit = services.add_debt_entry(locked, DebtKind.SALE, Decimal("100"))
            credit = services.add_debt_entry(locked, DebtKind.RETURN, Decimal("30"))
        assert debit.amount == Decimal("100.00") and credit.amount == Decimal("-30.00")
        assert credit.balance_after == Decimal("70.00")

    def test_random_sequence_keeps_cache_equal_to_ledger(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        customers = [CustomerFactory(shop=shop_admin.shop) for _ in range(4)]
        rng = random.Random(7)
        for _ in range(120):
            customer = rng.choice(customers)
            kind = rng.choice(["debt", "payment", "refund"])
            entry(client, customer, kind, f"{rng.randint(1, 50000)}.{rng.randint(0, 99):02d}")
        for customer in customers:
            customer.refresh_from_db()
            assert customer.balance == ledger_sum(customer)
            last = DebtEntry.objects.filter(customer=customer).order_by("-id").first()
            assert last is None or last.balance_after == customer.balance


@pytest.mark.django_db(transaction=True)
def test_concurrent_payments_keep_balance_consistent(shop_admin):
    """Parallel payments on one customer: the row lock serialises them, no lost update (PostgreSQL)."""
    customer = CustomerFactory(shop=shop_admin.shop)
    with transaction.atomic():
        services.add_debt_entry(
            services.lock_customer(shop_admin.shop_id, customer.id), DebtKind.MANUAL_DEBT, 1000
        )
    barrier = threading.Barrier(5)

    def worker():
        try:
            barrier.wait()
            services.record_manual_entry(shop_admin, customer.id, "payment", Decimal("100"))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    customer = Customer.objects.get(pk=customer.pk)
    assert customer.balance == Decimal("500.00") == ledger_sum(customer)
    balances = sorted(DebtEntry.objects.filter(customer=customer).values_list("balance_after", flat=True))
    assert balances == [Decimal(v) for v in ("500", "600", "700", "800", "900", "1000")]


@pytest.mark.django_db(transaction=True)
def test_add_debt_entry_requires_transaction(shop_admin):
    """Outside transaction.atomic() the row lock would be meaningless, so the service refuses."""
    customer = CustomerFactory(shop=shop_admin.shop)
    with pytest.raises(RuntimeError):
        services.add_debt_entry(customer, DebtKind.MANUAL_DEBT, Decimal("1"))
