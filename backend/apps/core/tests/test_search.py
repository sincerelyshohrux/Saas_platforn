"""Every search box treats ' ʻ ʼ ‘ ’ ` as the same letter (people type Uzbek names many ways)."""

from decimal import Decimal as D

import pytest

from apps.catalog.tests.factories import ProductFactory
from apps.core.search import text_contains
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db

FORMS = ["G'ayrat", "Gʻayrat", "G‘ayrat", "G’ayrat", "G`ayrat", "gʼAYRAT"]


def names(response):
    return [row.get("name") or row.get("customer_name") for row in response.json()["results"]]


@pytest.fixture
def people(shop_admin):
    shop = shop_admin.shop
    gayrat = CustomerFactory(shop=shop, name="Gʻayrat Oʻzbekov")
    CustomerFactory(shop=shop, name="G.ayrat regex emas")
    CustomerFactory(shop=shop, name="Gayrat apostrofsiz")
    Customer.objects.filter(shop=shop).update(balance=D("1000"))
    return gayrat


@pytest.mark.parametrize("typed", FORMS)
def test_customer_list(auth_client, shop_admin, people, typed):
    client = auth_client(shop_admin)
    assert names(client.get("/api/v1/customers/", {"search": typed})) == ["Gʻayrat Oʻzbekov"]


@pytest.mark.parametrize("typed", FORMS)
def test_debtors_list(auth_client, shop_admin, people, typed):
    client = auth_client(shop_admin)
    assert names(client.get("/api/v1/debts/", {"search": typed})) == ["Gʻayrat Oʻzbekov"]


@pytest.mark.parametrize("typed", ["Oʻrik", "O'rik", "o‘RIK"])
def test_product_list(auth_client, shop_admin, typed):
    ProductFactory(shop=shop_admin.shop, code="R1", name="O'rik qoqi")
    ProductFactory(shop=shop_admin.shop, code="R2", name="Orik")
    client = auth_client(shop_admin)
    assert [row["code"] for row in client.get("/api/v1/products/", {"search": typed}).json()["results"]] == [
        "R1"
    ]


def test_plain_text_still_icontains():
    assert text_contains("name", "abc") == text_contains("name", "abc")
    assert "icontains" in str(text_contains("name", "abc"))
    assert "iregex" in str(text_contains("name", "a'b"))


def test_regex_characters_are_escaped(shop_admin):
    CustomerFactory(shop=shop_admin.shop, name="A'(b")
    CustomerFactory(shop=shop_admin.shop, name="Ab")
    rows = Customer.objects.filter(text_contains("name", "a'(b"))
    assert [row.name for row in rows] == ["A'(b"]


def test_product_autocomplete(auth_client, shop_admin):
    ProductFactory(shop=shop_admin.shop, code="R1", name="Oʻrik qoqi")
    body = auth_client(shop_admin).get("/api/v1/products/search/", {"q": "o'rik"}).json()
    rows = body["results"] if isinstance(body, dict) else body
    assert [row["code"] for row in rows] == ["R1"]
