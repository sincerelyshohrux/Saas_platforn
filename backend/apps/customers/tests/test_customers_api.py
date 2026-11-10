from decimal import Decimal

import pytest

from apps.audit.models import AuditLog
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db

BASE = "/api/v1/customers/"
MAP = "/api/v1/map/customers/"


def set_balance(customer, value: str) -> None:
    Customer.objects.filter(pk=customer.pk).update(balance=Decimal(value))


class TestCreate:
    def test_admin_creates_with_location(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            BASE,
            {
                "name": "  Baraka   Market ",
                "phone": "90 123 45 67",
                "address": "Chilonzor 9",
                "region": "tashkent_city",
                "latitude": "41.285",
                "longitude": "69.204",
                "location_accuracy": 12,
                "telegram_username": "@baraka",
            },
            format="json",
        )
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Baraka Market"
        assert body["phone"] == "+998901234567"
        assert body["latitude"] == "41.285000"
        assert body["telegram_username"] == "baraka"
        assert body["balance"] == "0.00"
        assert body["has_location"] is True
        customer = Customer.objects.get(pk=body["id"])
        assert customer.shop_id == shop_admin.shop_id and customer.created_by_id == shop_admin.id
        assert AuditLog.objects.filter(action="customer.created").exists()

    @pytest.mark.parametrize(
        ("payload", "field"),
        [
            ({"name": "A"}, "name"),
            ({"name": "Ok", "phone": "123"}, "phone"),
            ({"name": "Ok", "latitude": "41.3"}, "longitude"),
            ({"name": "Ok", "region": "mars"}, "region"),
            ({"name": "Ok", "latitude": "91", "longitude": "69"}, "latitude"),
        ],
    )
    def test_validation(self, auth_client, shop_admin, payload, field):
        response = auth_client(shop_admin).post(BASE, payload, format="json")
        assert response.status_code == 400
        assert field in response.json()["fields"]

    def test_agent_can_create_but_not_set_note_or_status(self, auth_client, agent):
        response = auth_client(agent).post(
            BASE, {"name": "Agent mijozi", "note": "secret", "is_active": False}, format="json"
        )
        assert response.status_code == 201
        assert "balance" not in response.json() and "note" not in response.json()
        customer = Customer.objects.get(name="Agent mijozi")
        assert customer.note == "" and customer.is_active is True and customer.created_by_id == agent.id


class TestListDetail:
    def test_tenant_isolation(self, auth_client, shop_admin, other_shop):
        mine = CustomerFactory(shop=shop_admin.shop)
        foreign = CustomerFactory(shop=other_shop)
        client = auth_client(shop_admin)
        assert [row["id"] for row in client.get(BASE).json()["results"]] == [str(mine.id)]
        for url in (
            f"{BASE}{foreign.id}/",
            f"{BASE}{foreign.id}/summary/",
            f"{BASE}{foreign.id}/debt-entries/",
        ):
            assert client.get(url).status_code == 404
        assert client.patch(f"{BASE}{foreign.id}/", {"name": "X"}, format="json").status_code == 404

    def test_filters_search_ordering(self, auth_client, shop_admin):
        shop = shop_admin.shop
        a = CustomerFactory(shop=shop, name="Alfa", phone="+998901111111", region="andijan")
        b = CustomerFactory(shop=shop, name="Beta", latitude=Decimal("41.1"), longitude=Decimal("69.1"))
        c = CustomerFactory(shop=shop, name="Gamma", is_active=False)
        set_balance(a, "500.00")
        set_balance(b, "-200.00")
        client = auth_client(shop_admin)

        def names(query):
            return [row["name"] for row in client.get(BASE + query).json()["results"]]

        assert names("?search=alf") == ["Alfa"]
        assert names("?search=1111111") == ["Alfa"]
        assert names("?has_debt=true") == ["Alfa"]
        assert names("?has_advance=true") == ["Beta"]
        assert names("?has_location=true") == ["Beta"]
        assert names("?region=andijan") == ["Alfa"]
        assert names("?is_active=false") == [c.name]
        assert names("?ordering=-balance") == ["Alfa", "Gamma", "Beta"]
        assert names("?phone=90 111 11 11") == ["Alfa"]
        assert names("?phone=bad") == []

    def test_patch_and_deactivate_with_audit(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop, name="Eski")
        client = auth_client(shop_admin)
        response = client.patch(f"{BASE}{customer.id}/", {"name": "Yangi", "is_active": False}, format="json")
        assert response.status_code == 200
        log = AuditLog.objects.get(action="customer.updated")
        assert log.old == {"name": "Eski", "is_active": True}

    def test_balance_cannot_be_written(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        auth_client(shop_admin).patch(f"{BASE}{customer.id}/", {"balance": "999"}, format="json")
        customer.refresh_from_db()
        assert customer.balance == Decimal("0.00")

    def test_clearing_location(self, auth_client, shop_admin):
        customer = CustomerFactory(
            shop=shop_admin.shop, latitude=Decimal("41"), longitude=Decimal("69"), location_accuracy=5
        )
        auth_client(shop_admin).patch(
            f"{BASE}{customer.id}/", {"latitude": None, "longitude": None}, format="json"
        )
        customer.refresh_from_db()
        assert customer.latitude is None and customer.location_accuracy is None

    def test_no_delete_no_put(self, auth_client, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        assert client.delete(f"{BASE}{customer.id}/").status_code == 405
        assert client.put(f"{BASE}{customer.id}/", {"name": "X"}, format="json").status_code == 405

    def test_no_n_plus_one(self, auth_client, shop_admin, django_assert_max_num_queries):
        CustomerFactory.create_batch(30, shop=shop_admin.shop)
        client = auth_client(shop_admin)
        with django_assert_max_num_queries(3):
            client.get(BASE)


class TestAgentAccess:
    def test_agent_list_hides_balance_and_inactive(self, auth_client, agent):
        active = CustomerFactory(shop=agent.shop)
        CustomerFactory(shop=agent.shop, is_active=False)
        set_balance(active, "100.00")
        client = auth_client(agent)
        rows = client.get(BASE).json()["results"]
        assert [r["id"] for r in rows] == [str(active.id)]
        assert "balance" not in rows[0] and "note" not in rows[0]
        assert "balance" not in client.get(f"{BASE}{active.id}/").json()

    def test_agent_cannot_edit_or_see_finances(self, auth_client, agent):
        customer = CustomerFactory(shop=agent.shop)
        client = auth_client(agent)
        assert client.patch(f"{BASE}{customer.id}/", {"name": "X"}, format="json").status_code == 403
        assert client.get(f"{BASE}{customer.id}/summary/").status_code == 403
        assert client.get(f"{BASE}{customer.id}/debt-entries/").status_code == 403
        assert client.get(MAP).status_code == 403

    def test_agent_cannot_sort_by_balance(self, auth_client, agent):
        low = CustomerFactory(shop=agent.shop, name="A")
        high = CustomerFactory(shop=agent.shop, name="B")
        set_balance(high, "900.00")
        set_balance(low, "1.00")
        names = [r["name"] for r in auth_client(agent).get(f"{BASE}?ordering=-balance").json()["results"]]
        assert names == ["A", "B"]  # ignored → default name ordering


class TestMap:
    def test_only_active_with_coordinates_and_bbox(self, auth_client, shop_admin, other_shop):
        inside = CustomerFactory(shop=shop_admin.shop, latitude=Decimal("41.3"), longitude=Decimal("69.2"))
        CustomerFactory(shop=shop_admin.shop, latitude=Decimal("39.6"), longitude=Decimal("66.9"))
        CustomerFactory(shop=shop_admin.shop)  # no location
        CustomerFactory(shop=other_shop, latitude=Decimal("41.3"), longitude=Decimal("69.2"))
        client = auth_client(shop_admin)
        assert len(client.get(MAP).json()) == 2
        rows = client.get(f"{MAP}?bbox=69,41,70,42").json()
        assert [r["id"] for r in rows] == [str(inside.id)]
        assert rows[0]["balance"] == "0.00"
        assert client.get(f"{MAP}?bbox=bad").status_code == 400
