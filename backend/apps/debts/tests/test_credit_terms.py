"""Credit terms: per-customer credit limit, payment due dates and Telegram debt reminders."""

import uuid
from datetime import timedelta
from decimal import Decimal as D
from html import escape

import pytest
from django.utils import timezone

from apps.accounts.tests.factories import AgentFactory
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.debts.models import DebtEntry
from apps.orders.models import Order
from apps.orders.tests.test_orders import assert_consistent, order_data, post, stocked
from apps.telegram_bot.tasks import debt_reminder_kind, debt_reminders
from apps.telegram_bot.tests.test_telegram import TG_ID, sent

pytestmark = pytest.mark.django_db

ENTRIES = "/api/v1/debts/entries/"
SETTINGS = "/api/v1/shop/settings/"


def today():
    return timezone.localdate()


def pay(client, customer, amount):
    return client.post(
        ENTRIES,
        {"customer_id": str(customer.id), "type": "payment", "amount": str(amount)},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )


@pytest.fixture
def world(shop_admin):
    shop = shop_admin.shop
    return {
        "shop": shop,
        "customer": CustomerFactory(shop=shop),
        "flour": stocked(shop, code="F1", name="Un", price=D("100000"), cost_price=D("80000")),
    }


# ---------------------------------------------------------------------------------------------- due date


class TestDueDate:
    def test_set_on_first_debt_kept_while_owing_cleared_when_settled(self, auth_client, shop_admin, world):
        shop, customer, flour = world["shop"], world["customer"], world["flour"]
        shop.debt_term_days = 10
        shop.save()
        client = auth_client(shop_admin)

        assert post(client, order_data(customer, [(flour, 2)])).status_code == 201
        customer.refresh_from_db()
        assert customer.balance == D("200000")
        assert customer.debt_due_date == today() + timedelta(days=10)

        # More debt and a part payment keep the original date (an overdue customer stays overdue).
        customer.debt_due_date = today() - timedelta(days=3)
        customer.save()
        assert post(client, order_data(customer, [(flour, 1)])).status_code == 201
        assert pay(client, customer, "50000").status_code == 201
        customer.refresh_from_db()
        assert customer.debt_due_date == today() - timedelta(days=3)

        # Paid in full: no due date, no reminder state.
        assert pay(client, customer, "250000").status_code == 201
        customer.refresh_from_db()
        assert customer.balance == 0 and customer.debt_due_date is None and customer.debt_reminded_on is None
        assert_consistent(customer)

    def test_paid_order_sets_no_due_date(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        assert (
            post(auth_client(shop_admin), order_data(customer, [(flour, 1)], paid="100000")).status_code
            == 201
        )
        customer.refresh_from_db()
        assert customer.balance == 0 and customer.debt_due_date is None

    def test_advance_customer_gets_due_date_only_when_debt_appears(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        client = auth_client(shop_admin)
        assert pay(client, customer, "150000").status_code == 201  # advance of 150 000
        assert post(client, order_data(customer, [(flour, 1)])).status_code == 201
        customer.refresh_from_db()
        assert customer.balance == D("-50000") and customer.debt_due_date is None
        assert post(client, order_data(customer, [(flour, 1)])).status_code == 201
        customer.refresh_from_db()
        assert customer.balance == D("50000") and customer.debt_due_date == today() + timedelta(days=14)

    def test_editing_the_only_debt_order_keeps_the_due_date(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        client = auth_client(shop_admin)
        created = post(client, order_data(customer, [(flour, 1)]))
        assert created.status_code == 201
        overdue = today() - timedelta(days=3)
        Customer.objects.filter(pk=customer.pk).update(debt_due_date=overdue)

        items = [{"product_id": str(flour.id), "quantity": "2"}]
        assert (
            client.patch(
                f"/api/v1/orders/{created.json()['id']}/", {"items": items}, format="json"
            ).status_code
            == 200
        )
        customer.refresh_from_db()
        assert customer.balance == D("200000")
        assert customer.debt_due_date == overdue  # still overdue: an edit is not a new debt
        assert_consistent(customer)

    def test_admin_moves_due_date_and_reminder_state_resets(self, auth_client, shop_admin, world):
        customer = world["customer"]
        customer.balance = D("1")  # direct write only to set up the reminder state for this test
        customer.debt_due_date = today()
        customer.debt_reminded_on = today()
        customer.save()
        new_date = today() + timedelta(days=5)
        response = auth_client(shop_admin).patch(
            f"/api/v1/customers/{customer.id}/", {"debt_due_date": new_date.isoformat()}, format="json"
        )
        assert response.status_code == 200, response.json()
        assert response.json()["debt_due_date"] == new_date.isoformat()
        customer.refresh_from_db()
        assert customer.debt_due_date == new_date and customer.debt_reminded_on is None


# ---------------------------------------------------------------------------------------------- credit limit


class TestCreditLimit:
    def test_admin_sets_limit_agent_cannot_see_or_set_it(self, auth_client, shop_admin, world):
        shop, customer = world["shop"], world["customer"]
        admin = auth_client(shop_admin)
        url = f"/api/v1/customers/{customer.id}/"
        assert admin.patch(url, {"credit_limit": "-1"}, format="json").status_code == 400
        response = admin.patch(url, {"credit_limit": "500000"}, format="json")
        assert response.status_code == 200 and response.json()["credit_limit"] == "500000.00"

        agent = auth_client(AgentFactory(shop=shop))
        body = agent.get(url).json()
        assert "credit_limit" not in body and "debt_due_date" not in body and "balance" not in body
        created = agent.post(
            "/api/v1/customers/", {"name": "Yangi do'kon", "credit_limit": "1"}, format="json"
        )
        assert created.status_code == 201
        assert Customer.objects.get(pk=created.json()["id"]).credit_limit is None
        assert agent.patch(url, {"credit_limit": "1"}, format="json").status_code == 403

    def test_agent_order_over_limit_is_refused_and_writes_nothing(self, auth_client, world):
        shop, customer, flour = world["shop"], world["customer"], world["flour"]
        customer.credit_limit = D("250000")
        customer.save()
        agent = auth_client(AgentFactory(shop=shop))

        assert post(agent, order_data(customer, [(flour, 2)])).status_code == 201  # 200 000 ≤ 250 000
        response = post(agent, order_data(customer, [(flour, 1)]))  # would be 300 000
        assert response.status_code == 409
        body = response.json()
        assert body["code"] == "credit_limit_exceeded"
        assert "250 000 so'm" in body["detail"]
        assert Order.objects.count() == 1 and DebtEntry.objects.count() == 1
        flour.refresh_from_db()
        assert flour.stock == D("98")

        # Paying part of it in cash keeps the customer within the limit.
        assert post(agent, order_data(customer, [(flour, 1)], paid="50000")).status_code == 201
        # The agent cannot override the limit.
        over = order_data(customer, [(flour, 1)]) | {"allow_over_limit": True}
        assert post(agent, over).status_code == 409
        assert_consistent(customer, flour)

    def test_admin_must_confirm_going_over_limit(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        customer.credit_limit = D("100000")
        customer.save()
        client = auth_client(shop_admin)
        refused = post(client, order_data(customer, [(flour, 2)]))
        assert refused.status_code == 409
        assert "buyurtmadan keyin qarz 200 000 so'm" in refused.json()["detail"]
        confirmed = post(client, order_data(customer, [(flour, 2)]) | {"allow_over_limit": True})
        assert confirmed.status_code == 201
        customer.refresh_from_db()
        assert customer.balance == D("200000")

    def test_paid_order_allowed_when_already_over_limit(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        client = auth_client(shop_admin)
        assert post(client, order_data(customer, [(flour, 3)])).status_code == 201
        # Limit lowered after the debt was made (UPDATE only this column: the object's balance is stale).
        Customer.objects.filter(pk=customer.pk).update(credit_limit=D("100000"))
        # A fully paid order does not grow the debt, so it goes through.
        assert post(client, order_data(customer, [(flour, 1)], paid="100000")).status_code == 201
        # An unpaid one does not.
        assert post(client, order_data(customer, [(flour, 1)])).status_code == 409

    def test_zero_limit_means_cash_only(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        customer.credit_limit = D("0")
        customer.save()
        client = auth_client(shop_admin)
        assert post(client, order_data(customer, [(flour, 1)])).status_code == 409
        assert post(client, order_data(customer, [(flour, 1)], paid="100000")).status_code == 201

    def test_edit_over_limit_is_refused(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        customer.credit_limit = D("150000")
        customer.save()
        client = auth_client(shop_admin)
        created = post(client, order_data(customer, [(flour, 1)]))
        assert created.status_code == 201
        url = f"/api/v1/orders/{created.json()['id']}/"
        items = [{"product_id": str(flour.id), "quantity": "2"}]
        refused = client.patch(url, {"items": items}, format="json")
        assert refused.status_code == 409 and refused.json()["code"] == "credit_limit_exceeded"
        assert client.patch(url, {"items": items, "paid_amount": "50000"}, format="json").status_code == 200
        customer.refresh_from_db()
        assert customer.balance == D("150000")
        assert_consistent(customer)

    def test_preview_returns_limit(self, auth_client, shop_admin, world):
        customer, flour = world["customer"], world["flour"]
        customer.credit_limit = D("300000")
        customer.save()
        body = (
            auth_client(shop_admin)
            .post(
                "/api/v1/orders/preview/",
                {"customer_id": str(customer.id), "items": [{"product_id": str(flour.id), "quantity": "1"}]},
                format="json",
            )
            .json()
        )
        assert body["customer_credit_limit"] == "300000.00" and body["customer_balance"] == "0.00"

    def test_mini_app_order_over_limit(self, api_client, shop, world, django_capture_on_commit_callbacks):
        from apps.telegram_bot.tests.test_telegram import tma_client

        customer, flour = world["customer"], world["flour"]
        customer.telegram_id = TG_ID
        customer.credit_limit = D("50000")
        customer.save()
        client = tma_client(api_client, shop)
        body = {"items": [{"product_id": str(flour.id), "quantity": "1"}], "latitude": "41.3",
                "longitude": "69.2", "address": "Chilonzor"}  # fmt: skip
        response = client.post(
            "/api/v1/tma/orders/", body, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "Nasiya limitingiz yetmaydi. Do'kon bilan bog'laning."
        assert not Order.objects.exists()


# ---------------------------------------------------------------------------------- settings, lists


class TestSettingsAndLists:
    def test_shop_admin_edits_credit_terms(self, auth_client, shop_admin, shop):
        client = auth_client(shop_admin)
        body = client.get(SETTINGS).json()
        assert body["debt_term_days"] == 14 and body["debt_reminders_enabled"] is False
        assert client.patch(SETTINGS, {"debt_term_days": 0}, format="json").status_code == 400
        assert client.patch(SETTINGS, {"debt_term_days": 366}, format="json").status_code == 400
        response = client.patch(
            SETTINGS, {"debt_term_days": 30, "debt_reminders_enabled": True}, format="json"
        )
        assert response.status_code == 200, response.json()
        shop.refresh_from_db()
        assert shop.debt_term_days == 30 and shop.debt_reminders_enabled is True
        agent = auth_client(AgentFactory(shop=shop))
        assert agent.patch(SETTINGS, {"debt_reminders_enabled": False}, format="json").status_code == 403

    def test_overdue_list_and_stats(self, auth_client, shop_admin, shop):
        CustomerFactory(
            shop=shop, name="Kechikkan", balance=D("300"), debt_due_date=today() - timedelta(days=2)
        )
        CustomerFactory(
            shop=shop, name="Muddati bor", balance=D("900"), debt_due_date=today() + timedelta(days=2)
        )
        CustomerFactory(shop=shop, name="Muddatsiz", balance=D("50"))
        client = auth_client(shop_admin)
        overdue = client.get("/api/v1/debts/?overdue=true").json()
        assert [row["customer_name"] for row in overdue["results"]] == ["Kechikkan"]
        assert overdue["results"][0]["debt_due_date"] == (today() - timedelta(days=2)).isoformat()
        assert [row["customer_name"] for row in client.get("/api/v1/debts/").json()["results"]] == [
            "Muddati bor",
            "Kechikkan",
            "Muddatsiz",
        ]
        stats = client.get("/api/v1/debts/stats/").json()
        assert stats["overdue_count"] == 1 and stats["overdue_debt"] == "300.00"
        assert stats["debtors_count"] == 3 and stats["total_debt"] == "1250.00"


# ---------------------------------------------------------------------------------------------- reminders


def test_reminder_schedule():
    day = today()
    assert debt_reminder_kind(day + timedelta(days=2), day) is None
    assert debt_reminder_kind(day + timedelta(days=1), day) == ("debt_reminder_tomorrow", 0)
    assert debt_reminder_kind(day, day) == ("debt_reminder_today", 0)
    assert debt_reminder_kind(day - timedelta(days=3), day) is None
    assert debt_reminder_kind(day - timedelta(days=7), day) == ("debt_reminder_overdue", 7)
    assert debt_reminder_kind(day - timedelta(days=63), day) == ("debt_reminder_overdue", 63)
    assert debt_reminder_kind(day - timedelta(days=70), day) is None


class TestReminders:
    @pytest.fixture
    def shop_on(self, shop):
        shop.debt_reminders_enabled = True
        shop.phone = "+998712000000"
        shop.save()
        return shop

    def debtor(self, shop, days, **kwargs):
        defaults = {"balance": D("1250000"), "debt_due_date": today() + timedelta(days=days)}
        return CustomerFactory(shop=shop, **(defaults | kwargs))

    def test_sends_once_per_day_with_amount_date_and_phone(self, shop_on, tg_outbox):
        tomorrow = self.debtor(shop_on, 1, telegram_id=TG_ID)
        self.debtor(shop_on, 0, telegram_id=TG_ID + 1)
        self.debtor(shop_on, -7, telegram_id=TG_ID + 2)
        self.debtor(shop_on, -3, telegram_id=TG_ID + 3)  # not a reminder day
        self.debtor(shop_on, 1)  # not linked to Telegram
        self.debtor(shop_on, 1, telegram_id=TG_ID + 4, is_active=False)
        self.debtor(shop_on, 1, telegram_id=TG_ID + 5, balance=D("0"))

        assert debt_reminders() == 3
        messages = {m["chat_id"]: m["text"] for m in sent(tg_outbox)}
        assert set(messages) == {TG_ID, TG_ID + 1, TG_ID + 2}
        date = (today() + timedelta(days=1)).strftime("%d.%m.%Y")
        assert "1 250 000 so'm" in messages[TG_ID] and f"ertaga, {date}" in messages[TG_ID]
        assert escape(shop_on.name) in messages[TG_ID] and "+998712000000" in messages[TG_ID]
        assert "bugun" in messages[TG_ID + 1]
        assert "7 kun o'tdi" in messages[TG_ID + 2]
        tomorrow.refresh_from_db()
        assert tomorrow.debt_reminded_on == today()

        # A second run the same day sends nothing.
        assert debt_reminders() == 0
        assert len(sent(tg_outbox)) == 3

    def test_language_follows_chat(self, shop_on, tg_outbox):
        from apps.telegram_bot.language import set_chat_language

        set_chat_language(TG_ID, "ru")
        self.debtor(shop_on, 0, telegram_id=TG_ID)
        assert debt_reminders() == 1
        assert "Срок оплаты — сегодня" in sent(tg_outbox)[0]["text"]

    @pytest.mark.parametrize(
        "change",
        [
            {"debt_reminders_enabled": False},
            {"telegram_enabled": False},
            {"is_active": False},
            {"plan_expires_at_days": -1},
        ],
    )
    def test_shop_switches_stop_reminders(self, shop_on, tg_outbox, change):
        if "plan_expires_at_days" in change:
            shop_on.plan_expires_at = timezone.now() + timedelta(days=change["plan_expires_at_days"])
        else:
            for field, value in change.items():
                setattr(shop_on, field, value)
        shop_on.save()
        self.debtor(shop_on, 0, telegram_id=TG_ID)
        assert debt_reminders() == 0 and not sent(tg_outbox)

    def test_platform_bot_switch_stops_reminders(self, shop_on, tg_outbox, super_admin):
        from apps.telegram_bot.switch import set_bot_enabled

        set_bot_enabled(False, super_admin)
        self.debtor(shop_on, 0, telegram_id=TG_ID)
        assert debt_reminders() == 0 and not sent(tg_outbox)
