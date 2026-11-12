import uuid
from decimal import Decimal as D

import pytest

from apps.accounts.tests.factories import AgentFactory, DriverFactory
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.orders.tests.test_orders import order_data, post, stocked

pytestmark = pytest.mark.django_db


def url(shop):
    return f"/api/v1/admin/shops/{shop.id}/overview/"


def test_only_super_admin(auth_client, shop, shop_admin):
    assert auth_client(shop_admin).get(url(shop)).status_code == 403


def test_unknown_shop_404(auth_client, super_admin):
    assert auth_client(super_admin).get(f"/api/v1/admin/shops/{uuid.uuid4()}/overview/").status_code == 404


def test_profile_figures(auth_client, super_admin, shop, shop_admin, other_shop):
    agent = AgentFactory(shop=shop, full_name="Sardor")
    DriverFactory(shop=shop)
    debtor = CustomerFactory(shop=shop, name="Qarzdor")
    prepaid = CustomerFactory(shop=shop, name="Avans")
    CustomerFactory(shop=shop, is_active=False)
    CustomerFactory(shop=other_shop, name="Begona")
    Customer.objects.filter(pk=debtor.pk).update(balance=D("70000"))
    Customer.objects.filter(pk=prepaid.pk).update(balance=D("-20000"))
    book = stocked(shop, price=D("10000"), cost_price=D("6000"))
    assert post(auth_client(agent), order_data(debtor, [(book, 2)])).status_code == 201

    body = auth_client(super_admin).get(url(shop)).json()
    assert body["receivables"] == {
        "customers": 3,
        "active_customers": 2,
        "debtors": 1,
        "debt_total": "90000.00",  # 70 000 + the new 20 000 order on credit
        "advance_total": "20000.00",
    }
    assert body["orders_total"] == 1 and body["recent_orders"][0]["created_by"]["name"] == "Sardor"
    assert {member["role"] for member in body["staff"]} == {"SHOP_ADMIN", "AGENT", "DRIVER"}
    assert body["catalog"]["active_count"] == 1
    assert body["telegram_enabled"] is True
    assert len(body["monthly"]) == 6


def test_query_count_does_not_grow_with_data(
    auth_client, super_admin, shop, shop_admin, django_assert_max_num_queries
):
    customer = CustomerFactory(shop=shop)
    book = stocked(shop, price=D("1000"))
    client = auth_client(shop_admin)
    for _ in range(12):
        assert post(client, order_data(customer, [(book, 1)])).status_code == 201
    for _ in range(5):
        AgentFactory(shop=shop)
    admin = auth_client(super_admin)
    with django_assert_max_num_queries(20):
        assert admin.get(url(shop)).status_code == 200
