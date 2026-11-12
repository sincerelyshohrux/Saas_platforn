import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.tests.factories import DriverFactory
from apps.agents.models import AgentLocation
from apps.audit.models import AuditLog
from apps.catalog.models import Product
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.debts.models import DebtEntry
from apps.delivery.models import CashHandover, DeliveryStop, DeliveryTrip, Vehicle
from apps.orders.models import Order
from apps.orders.tests.test_orders import order_data, post, stocked
from apps.shops.models import Shop

TRIPS = "/api/v1/delivery/trips/"
DRIVER = "/api/v1/driver/"
TODAY = timezone.localdate()


def ledger(customer) -> D:
    return DebtEntry.objects.filter(customer=customer).aggregate(s=Sum("amount"))["s"] or D("0")


@pytest.fixture
def world(auth_client, shop_admin):
    shop = shop_admin.shop
    Shop.objects.filter(pk=shop.pk).update(latitude=D("41.300000"), longitude=D("69.240000"))
    driver = DriverFactory(shop=shop, full_name="Haydar")
    vehicle = Vehicle.objects.create(shop=shop, plate_number="01A123BC", name="Damas", capacity_kg=D("500"))
    product = stocked(shop, code="S1", price=D("10000"), cost_price=D("7000"))
    Product.objects.filter(pk=product.pk).update(weight_kg=D("2.5"))
    admin = auth_client(shop_admin)
    customers = [
        CustomerFactory(shop=shop, name="Uzoq", latitude=D("41.400000"), longitude=D("69.400000")),
        CustomerFactory(shop=shop, name="Yaqin", latitude=D("41.310000"), longitude=D("69.250000")),
        CustomerFactory(shop=shop, name="Pinsiz"),
    ]
    orders = []
    for index, customer in enumerate(customers):
        order = post(admin, order_data(customer, [(product, index + 2)], paid="5000")).json()
        admin.patch(f"/api/v1/orders/{order['id']}/status/", {"status": "confirmed"}, format="json")
        orders.append(order)
    return {
        "shop": shop,
        "admin": admin,
        "driver": driver,
        "driver_client": auth_client(driver),
        "vehicle": vehicle,
        "product": product,
        "customers": customers,
        "orders": orders,
    }


def plan(world, orders=None):
    response = world["admin"].post(
        TRIPS,
        {
            "date": TODAY.isoformat(),
            "vehicle_id": str(world["vehicle"].id),
            "driver_id": str(world["driver"].id),
            "order_ids": [o["id"] for o in (orders or world["orders"])],
            "note": "Ertalab",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    return response.json()


def deliver(client, stop_id, amount="0", key=None, **extra):
    return client.post(
        f"{DRIVER}stops/{stop_id}/deliver/",
        {"collected_amount": amount, **extra},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()),
    )


@pytest.mark.django_db
class TestVehiclesAndDrivers:
    def test_vehicle_crud_and_plates(self, auth_client, shop_admin, other_shop_admin):
        client = auth_client(shop_admin)
        response = client.post(
            "/api/v1/vehicles/",
            {"plate_number": "01 a 777 bc", "name": "Isuzu NPR", "kind": "truck", "capacity_kg": "3000"},
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["plate_number"] == "01A777BC" and body["plate_display"] == "01 A 777 BC"
        duplicate = client.post("/api/v1/vehicles/", {"plate_number": "01A777BC", "name": "Boshqa"})
        assert duplicate.status_code == 400 and "plate_number" in duplicate.json()["fields"]
        assert client.post("/api/v1/vehicles/", {"plate_number": "ABC", "name": "X1"}).status_code == 400
        deleted = client.delete(f"/api/v1/vehicles/{body['id']}/")
        assert deleted.status_code == 200 and deleted.json()["is_active"] is False
        # an inactive vehicle frees its plate
        assert (
            client.post("/api/v1/vehicles/", {"plate_number": "01A777BC", "name": "Yangi"}).status_code == 201
        )
        assert auth_client(other_shop_admin).get(f"/api/v1/vehicles/{body['id']}/").status_code == 404
        assert len(client.get("/api/v1/vehicles/").json()) == 2
        assert AuditLog.objects.filter(action="vehicle.created").count() == 2

    def test_driver_accounts(self, auth_client, api_client, shop_admin, agent):
        client = auth_client(shop_admin)
        created = client.post("/api/v1/drivers/", {"username": "haydar_1", "full_name": "Haydar"}).json()
        assert created["agent"]["username"] == "haydar_1"
        login = api_client.post(
            "/api/v1/auth/login/", {"username": "haydar_1", "password": created["temp_password"]}
        )
        assert login.json()["user"]["role"] == "DRIVER"
        assert [d["username"] for d in client.get("/api/v1/drivers/").json()["results"]] == ["haydar_1"]
        assert client.get(f"/api/v1/drivers/{agent.id}/").status_code == 404  # agents are not drivers
        assert AuditLog.objects.filter(action="driver.created").count() == 1

    def test_driver_cannot_use_shop_endpoints(self, auth_client, shop_admin):
        driver = DriverFactory(shop=shop_admin.shop)
        client = auth_client(driver)
        for url in (
            "/api/v1/products/",
            "/api/v1/customers/",
            "/api/v1/orders/",
            "/api/v1/debts/",
            TRIPS,
            "/api/v1/vehicles/",
        ):
            assert client.get(url).status_code == 403, url


@pytest.mark.django_db
class TestPlanning:
    def test_queue_trip_weight_and_one_trip_per_order(self, world):
        admin = world["admin"]
        queue = admin.get("/api/v1/delivery/queue/").json()
        assert [row["number"] for row in queue] == [o["number"] for o in world["orders"]]
        assert queue[2]["has_location"] is False and queue[0]["weight_kg"] == "5.000"
        trip = plan(world)
        assert trip["number"] == 1 and trip["planned_weight_kg"] == "22.500"  # (2+3+4) × 2.5
        assert [s["customer_name"] for s in trip["stops"]] == ["Uzoq", "Yaqin", "Pinsiz"]
        assert trip["stops"][0]["amount_to_collect"] == "15000.00"
        assert admin.get("/api/v1/delivery/queue/").json() == []
        again = admin.post(
            TRIPS,
            {
                "date": TODAY.isoformat(),
                "vehicle_id": str(world["vehicle"].id),
                "driver_id": str(world["driver"].id),
                "order_ids": [world["orders"][0]["id"]],
            },
            format="json",
        )
        assert again.status_code == 400 and again.json()["code"] == "orders_not_plannable"
        assert "boshqa reysda" in again.json()["fields"]["order_ids"][0]

    def test_only_confirmed_orders(self, world):
        new_order = post(world["admin"], order_data(world["customers"][0], [(world["product"], 1)])).json()
        response = world["admin"].post(
            TRIPS,
            {
                "date": TODAY.isoformat(),
                "vehicle_id": str(world["vehicle"].id),
                "driver_id": str(world["driver"].id),
                "order_ids": [new_order["id"]],
            },
            format="json",
        )
        assert response.status_code == 400 and "tasdiqlanmagan" in response.json()["fields"]["order_ids"][0]

    def test_auto_order_reorder_update_cancel(self, world):
        admin = world["admin"]
        trip = plan(world)
        url = f"{TRIPS}{trip['id']}/"
        auto = admin.post(f"{url}auto-order/").json()
        assert [s["customer_name"] for s in auto["stops"]] == ["Yaqin", "Uzoq", "Pinsiz"]
        ids = [s["id"] for s in auto["stops"]]
        manual = admin.post(f"{url}reorder/", {"stop_ids": list(reversed(ids))}, format="json").json()
        assert [s["customer_name"] for s in manual["stops"]] == ["Pinsiz", "Uzoq", "Yaqin"]
        assert admin.post(f"{url}reorder/", {"stop_ids": ids[:2]}, format="json").status_code == 400
        updated = admin.patch(
            url, {"order_ids": [world["orders"][1]["id"]], "note": "faqat bittasi"}, format="json"
        ).json()
        assert len(updated["stops"]) == 1 and updated["planned_weight_kg"] == "7.500"
        assert len(admin.get("/api/v1/delivery/queue/").json()) == 2
        cancelled = admin.post(f"{url}cancel/").json()
        assert cancelled["status"] == "cancelled"
        assert len(admin.get("/api/v1/delivery/queue/").json()) == 3
        assert admin.post(f"{url}cancel/").json()["code"] == "trip_not_planned"

    def test_cancelling_an_order_drops_it_from_a_planned_trip(self, world):
        trip = plan(world)
        world["admin"].patch(
            f"/api/v1/orders/{world['orders'][0]['id']}/status/", {"status": "cancelled"}, format="json"
        )
        detail = world["admin"].get(f"{TRIPS}{trip['id']}/").json()
        assert [s["customer_name"] for s in detail["stops"]] == ["Yaqin", "Pinsiz"]
        assert detail["planned_weight_kg"] == "17.500"

    def test_inactive_vehicle_blocked_driver_and_isolation(self, world, auth_client, other_shop_admin):
        Vehicle.objects.filter(pk=world["vehicle"].pk).update(is_active=False)
        response = world["admin"].post(
            TRIPS,
            {
                "date": TODAY.isoformat(),
                "vehicle_id": str(world["vehicle"].id),
                "driver_id": str(world["driver"].id),
                "order_ids": [world["orders"][0]["id"]],
            },
            format="json",
        )
        assert response.status_code == 400 and "vehicle_id" in response.json()["fields"]
        other = auth_client(other_shop_admin)
        assert other.get("/api/v1/delivery/queue/").json() == []


@pytest.mark.django_db
class TestDriverFlow:
    def test_full_trip(self, world):
        trip = plan(world)
        driver = world["driver_client"]
        listing = driver.get(f"{DRIVER}trips/").json()
        assert [t["number"] for t in listing] == [1] and listing[0]["plate_number"] == "01 A 123 BC"
        detail = driver.get(f"{DRIVER}trips/{trip['id']}/").json()
        stop = detail["stops"][0]
        assert stop["customer"]["name"] == "Uzoq" and stop["amount_to_collect"] == "15000.00"
        assert stop["items"][0] == {
            "product_name": world["product"].name,
            "unit": "dona",
            "quantity": "2.000",
            "is_bonus": False,
        }
        assert "unit_price" not in stop["items"][0] and "total" not in stop
        # actions before Start are refused
        assert driver.post(f"{DRIVER}stops/{stop['id']}/arrive/").json()["code"] == "trip_not_started"
        started = driver.post(f"{DRIVER}trips/{trip['id']}/start/").json()
        assert started["status"] == "in_progress"
        assert set(
            Order.objects.filter(id__in=[o["id"] for o in world["orders"]]).values_list("status", flat=True)
        ) == {"in_delivery"}
        stops = started["stops"]

        assert driver.post(f"{DRIVER}stops/{stops[0]['id']}/arrive/").json()["status"] == "arrived"
        too_much = deliver(driver, stops[0]["id"], "15000.01")
        assert too_much.status_code == 400 and "collected_amount" in too_much.json()["fields"]
        key = uuid.uuid4()
        first = deliver(
            driver, stops[0]["id"], "10000", key, latitude="41.400100", longitude="69.400100", accuracy=8
        )
        assert first.status_code == 200 and first.json()["status"] == "delivered"
        replay = deliver(
            driver, stops[0]["id"], "10000", key, latitude="41.400100", longitude="69.400100", accuracy=8
        )
        assert replay.status_code == 200 and replay.json() == first.json()
        customer = Customer.objects.get(pk=world["customers"][0].pk)
        assert customer.balance == D("5000.00") == ledger(customer)
        order = Order.objects.get(pk=world["orders"][0]["id"])
        assert (order.status, order.paid_amount, order.debt_amount) == (
            "delivered",
            D("15000.00"),
            D("5000.00"),
        )
        assert (
            DebtEntry.objects.filter(order=order, kind="PAYMENT").count() == 2
        )  # at order time + on delivery
        assert DeliveryStop.objects.get(pk=stops[0]["id"]).delivered_accuracy == 8

        # no pin: the driver sets it on site
        pinless = stops[2]
        driver.post(
            f"{DRIVER}stops/{pinless['id']}/set-location/",
            {"latitude": "41.333333", "longitude": "69.222222", "accuracy": 12.4},
            format="json",
        )
        assert Customer.objects.get(pk=world["customers"][2].pk).latitude == D("41.333333")
        assert AuditLog.objects.filter(action="customer.location_set_by_driver").count() == 1

        failed = driver.post(
            f"{DRIVER}stops/{stops[1]['id']}/fail/",
            {"reason": "absent", "note": "Eshik yopiq"},
            format="json",
        )
        assert failed.json()["status"] == "failed"
        assert Order.objects.get(pk=world["orders"][1]["id"]).status == "confirmed"  # back in the queue
        assert [r["number"] for r in world["admin"].get("/api/v1/delivery/queue/").json()] == [
            world["orders"][1]["number"]
        ]

        deliver(driver, pinless["id"], "0")
        trip_row = DeliveryTrip.objects.get(pk=trip["id"])
        assert trip_row.status == "completed" and trip_row.finished_at
        assert deliver(driver, pinless["id"], "0").json()["code"] == "trip_not_started"

        # the driver no longer sees customer data of a completed trip
        closed = driver.get(f"{DRIVER}trips/{trip['id']}/").json()
        assert all(s["customer"] is None and s["items"] == [] for s in closed["stops"])

        # admin view: progress and cash handover
        admin_trip = world["admin"].get(f"{TRIPS}{trip['id']}/").json()
        assert (admin_trip["stops_total"], admin_trip["stops_delivered"], admin_trip["stops_failed"]) == (
            3,
            2,
            1,
        )
        assert admin_trip["collected"] == "10000.00" and admin_trip["delivered_kg"] == "15.000"
        cash = world["admin"].post(
            f"{TRIPS}{trip['id']}/cash-handover/", {"handed_amount": "9500", "note": "kam"}, format="json"
        )
        assert cash.status_code == 201 and cash.json()["difference"] == "-500.00"
        assert (
            world["admin"]
            .post(f"{TRIPS}{trip['id']}/cash-handover/", {"handed_amount": "1"}, format="json")
            .json()["code"]
            == "cash_already_handed"
        )
        assert world["admin"].get(f"{TRIPS}{trip['id']}/").json()["cash_handed"]["handed_amount"] == "9500.00"
        assert CashHandover.objects.count() == 1

    def test_cash_only_after_completion_and_start_rules(self, world, auth_client):
        trip = plan(world)
        assert (
            world["admin"]
            .post(f"{TRIPS}{trip['id']}/cash-handover/", {"handed_amount": "0"}, format="json")
            .json()["code"]
            == "trip_not_completed"
        )
        other_driver = auth_client(DriverFactory(shop=world["shop"]))
        assert other_driver.get(f"{DRIVER}trips/{trip['id']}/").status_code == 404
        assert other_driver.post(f"{DRIVER}trips/{trip['id']}/start/").status_code == 404
        driver = world["driver_client"]
        driver.post(f"{DRIVER}trips/{trip['id']}/start/")
        assert driver.post(f"{DRIVER}trips/{trip['id']}/start/").json()["code"] == "trip_not_planned"
        assert (
            world["admin"].patch(f"{TRIPS}{trip['id']}/", {"note": "x"}, format="json").json()["code"]
            == "trip_not_planned"
        )
        # an in-delivery order cannot be cancelled by the admin
        response = world["admin"].patch(
            f"/api/v1/orders/{world['orders'][0]['id']}/status/", {"status": "cancelled"}, format="json"
        )
        assert response.json()["code"] == "invalid_transition"

    def test_driver_location_and_live_map(self, world):
        trip = plan(world)
        driver = world["driver_client"]
        driver.post(f"{DRIVER}trips/{trip['id']}/start/")
        assert (
            driver.post(
                f"{DRIVER}location/",
                {"latitude": "41.31", "longitude": "69.25", "accuracy": 9},
                format="json",
            ).status_code
            == 204
        )
        assert AgentLocation.objects.filter(agent_id=world["driver"].id).count() == 1
        live = world["admin"].get("/api/v1/delivery/live/").json()
        assert [t["number"] for t in live["trips"]] == [1]
        assert live["vehicles"][0]["plate_number"] == "01A123BC" and live["vehicles"][0]["online"] is True
        assert len(live["stops"]) == 3
        track = world["admin"].get(f"{TRIPS}{trip['id']}/track/").json()
        assert len(track) == 1
        # drivers are not shown on the agents' live map
        assert world["admin"].get("/api/v1/agents/live-locations/").json() == []
        other_day = (TODAY + timedelta(days=1)).isoformat()
        assert world["admin"].get("/api/v1/delivery/live/", {"date": other_day}).json()["trips"] == []
        assert driver.get(f"{DRIVER}trips/", {"date": other_day}).json() == []


@pytest.mark.django_db
def test_trip_numbers_per_shop(world):
    first = plan(world, world["orders"][:1])
    second = plan(world, world["orders"][1:2])
    assert (first["number"], second["number"]) == (1, 2)
    assert date.fromisoformat(first["date"]) == TODAY
