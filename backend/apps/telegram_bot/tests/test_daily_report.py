import html
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.utils import timezone

from apps.analytics.pipeline import tashkent_date
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.debts.services import record_manual_entry
from apps.orders.tests.test_orders import order_data, post, stocked
from apps.telegram_bot import daily_report
from apps.telegram_bot.tasks import daily_reports

pytestmark = pytest.mark.django_db


def today():
    return tashkent_date(timezone.now())


def owes(customer, amount, due):
    # Tests only: balances normally move through the debt ledger.
    Customer.objects.filter(pk=customer.pk).update(balance=D(amount), debt_due_date=due)


def texts(outbox):
    return [payload["text"] for method, payload in outbox if method == "sendMessage"]


class TestBuild:
    def test_sales_debts_and_stock(self, auth_client, shop, shop_admin, other_shop):
        client = auth_client(shop_admin)
        buyer = CustomerFactory(shop=shop, name="Baraka")
        flour = stocked(shop, "12", name="Un 50 kg", price=D("100000"))
        salt = stocked(shop, "500", name="Tuz", price=D("2000"))
        assert post(client, order_data(buyer, [(flour, 10), (salt, 5)], paid="600000")).status_code == 201
        late = CustomerFactory(shop=shop, name="Alijon")
        owes(late, "250000", today() - timedelta(days=4))
        owes(CustomerFactory(shop=shop, name="Vali"), "90000", today() + timedelta(days=1))
        owes(CustomerFactory(shop=other_shop, name="Begona"), "999000", today() - timedelta(days=9))
        record_manual_entry(shop_admin, late.id, "payment", D("50000"))

        report = daily_report.build(shop.id, today())

        assert (report.orders, report.revenue, report.paid) == (1, D("1010000.00"), D("600000.00"))
        assert report.collected == D("50000.00")
        assert report.overdue_count == 1
        assert report.overdue_top == [("Alijon", D("200000.00"), 4)]
        assert (report.due_tomorrow_count, report.due_tomorrow_total) == (1, D("90000.00"))
        # 2 bags left, 10 sold in 14 days (0.71 a day) → about 3 days; salt (495 left) is fine
        assert [(line.name, line.stock) for line in report.stock] == [("Un 50 kg", D("2.000"))]

        body = daily_report.render(report, shop.name, "uz")
        assert html.escape(shop.name) in body
        assert "1 010 000 so'm" in body
        assert "nasiyaga: 410 000" in body
        assert "Qarzdan to'lov olindi: <b>50 000" in body
        assert "Alijon — 200 000 so'm (4 kun kechikdi)" in body
        assert "Ertaga to'lov kuni: 1 ta mijoz, 90 000" in body
        assert "Un 50 kg — 2 dona qoldi (~3 kunga yetadi)" in body

    def test_sold_out_but_selling_comes_first(self, auth_client, shop, shop_admin):
        buyer = CustomerFactory(shop=shop)
        gone = stocked(shop, "3", name="Shakar")
        slow = stocked(shop, "4", name="Yog'")
        client = auth_client(shop_admin)
        post(client, order_data(buyer, [(gone, 3), (slow, 1)]))
        report = daily_report.build(shop.id, today())
        assert [(line.name, line.days_left is None) for line in report.stock][0] == ("Shakar", True)
        assert "<b>tugagan</b>" in daily_report.render(report, shop.name, "uz")

    def test_quiet_day_is_empty(self, shop):
        report = daily_report.build(shop.id, today())
        assert report.is_empty
        assert "Bugun buyurtma bo'lmadi" in daily_report.render(report, shop.name, "uz")


class TestTask:
    def test_sends_once_to_linked_admins_in_their_language(self, shop, shop_admin, tg_outbox):
        owes(CustomerFactory(shop=shop, name="Alijon"), "100000", today() - timedelta(days=2))
        shop_admin.telegram_chat_id = 4401
        shop_admin.language = "ru"
        shop_admin.save()
        assert daily_reports() == 1
        [body] = texts(tg_outbox)
        assert "итоги дня" in body
        assert "Alijon" in body
        assert daily_reports() == 0  # once per day

    def test_nothing_on_a_quiet_day_or_when_off(self, shop, shop_admin, tg_outbox):
        shop_admin.telegram_chat_id = 4402
        shop_admin.save()
        assert daily_reports() == 0  # nothing happened
        owes(CustomerFactory(shop=shop), "100000", today() - timedelta(days=2))
        shop.daily_report_enabled = False
        shop.save()
        assert daily_reports() == 0
        assert texts(tg_outbox) == []

    def test_setting_is_editable_by_shop_admin(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        assert client.get("/api/v1/shop/settings/").json()["daily_report_enabled"] is True
        response = client.patch("/api/v1/shop/settings/", {"daily_report_enabled": False}, format="json")
        assert response.status_code == 200
        assert response.json()["daily_report_enabled"] is False
