"""Agents and the shop admin as couriers (no vehicle needed), the courier's Telegram message, and the
"who delivered what" report."""

from datetime import timedelta

import pytest

from apps.accounts.tests.factories import AgentFactory, UserFactory
from apps.core.roles import Role

from .test_delivery import DRIVER, TODAY, TRIPS, deliver, world  # noqa: F401

REPORT = "/api/v1/delivery/report/"

pytestmark = pytest.mark.django_db


def plan_for(world, courier, orders, *, vehicle=False):  # noqa: F811
    body = {
        "date": TODAY.isoformat(),
        "driver_id": str(courier.id),
        "order_ids": [order["id"] for order in orders],
    }
    if vehicle:
        body["vehicle_id"] = str(world["vehicle"].id)
    response = world["admin"].post(TRIPS, body, format="json")
    assert response.status_code == 201, response.json()
    return response.json()


def run_trip(client, trip_id, amount="0"):
    assert client.post(f"{DRIVER}trips/{trip_id}/start/").status_code == 200
    detail = client.get(f"{DRIVER}trips/{trip_id}/").json()
    for stop in detail["stops"]:
        response = deliver(client, stop["id"], amount=amount)
        assert response.status_code == 200, response.json()
    return detail


class TestCouriers:
    def test_agent_delivers_without_a_vehicle(self, world, auth_client):  # noqa: F811
        agent = AgentFactory(shop=world["shop"], full_name="Sardor Agent")
        trip = plan_for(world, agent, world["orders"][:2])
        assert trip["vehicle"] is None and trip["driver"]["role"] == "AGENT"
        client = auth_client(agent)
        assert [t["id"] for t in client.get(f"{DRIVER}trips/").json()] == [trip["id"]]
        listed = client.get(f"{DRIVER}trips/").json()[0]
        assert listed["vehicle_name"] == "" and listed["plate_number"] == ""
        run_trip(client, trip["id"])
        done = world["admin"].get(f"{TRIPS}{trip['id']}/").json()
        assert done["status"] == "completed" and done["stops_delivered"] == 2

    def test_shop_admin_delivers_themself(self, world, shop_admin):  # noqa: F811
        trip = plan_for(world, shop_admin, world["orders"][:1], vehicle=True)
        assert trip["driver"]["role"] == "SHOP_ADMIN" and trip["vehicle"]["name"] == "Damas"
        run_trip(world["admin"], trip["id"], amount="1000")
        assert world["admin"].get(f"{TRIPS}{trip['id']}/").json()["collected"] == "1000.00"

    def test_couriers_see_only_their_own_trips(self, world, auth_client):  # noqa: F811
        agent = AgentFactory(shop=world["shop"])
        trip = plan_for(world, world["driver"], world["orders"][:1])
        client = auth_client(agent)
        assert client.get(f"{DRIVER}trips/").json() == []
        assert client.get(f"{DRIVER}trips/{trip['id']}/").status_code == 404
        assert client.post(f"{DRIVER}trips/{trip['id']}/start/").status_code == 404

    def test_customers_and_other_shops_cannot_be_couriers(self, world, other_shop_admin):  # noqa: F811
        stranger = UserFactory(shop=other_shop_admin.shop)
        customer_user = UserFactory(shop=world["shop"], role=Role.CUSTOMER)
        for user_id in (stranger.id, customer_user.id):
            response = world["admin"].post(
                TRIPS,
                {
                    "date": TODAY.isoformat(),
                    "driver_id": str(user_id),
                    "order_ids": [world["orders"][0]["id"]],
                },
                format="json",
            )
            assert response.status_code == 404

    def test_blocked_agent_is_refused(self, world):  # noqa: F811
        agent = AgentFactory(shop=world["shop"], is_active=False)
        response = world["admin"].post(
            TRIPS,
            {"date": TODAY.isoformat(), "driver_id": str(agent.id), "order_ids": [world["orders"][0]["id"]]},
            format="json",
        )
        assert response.status_code == 400 and "driver_id" in response.json()["fields"]

    def test_vehicle_can_be_removed_from_a_planned_trip(self, world):  # noqa: F811
        trip = plan_for(world, world["driver"], world["orders"][:1], vehicle=True)
        response = world["admin"].patch(f"{TRIPS}{trip['id']}/", {"vehicle_id": None}, format="json")
        assert response.status_code == 200, response.json()
        assert response.json()["vehicle"] is None


class TestCourierMessage:
    def test_agent_gets_the_stops_in_telegram(self, world, tg_outbox, django_capture_on_commit_callbacks):  # noqa: F811
        agent = AgentFactory(shop=world["shop"], telegram_chat_id=7001)
        world["customers"][1].phone = "+998901112233"
        world["customers"][1].save(update_fields=["phone"])
        with django_capture_on_commit_callbacks(execute=True):
            trip = plan_for(world, agent, world["orders"][1:])
        (message,) = [item for _, item in tg_outbox if item.get("chat_id") == 7001]
        body = message["text"]
        assert f"#{trip['number']}" in body and "2 ta manzil" in body
        assert (
            "Yaqin" in body and "+998901112233" in body and "maps.google.com/?q=41.310000,69.250000" in body
        )
        assert "lokatsiyasi yo'q" in body  # "Pinsiz" has no pin
        assert f"https://miniapp.test/shop/my-trips/{trip['id']}" in body

    def test_reassigning_notifies_the_new_courier(self, world, tg_outbox, django_capture_on_commit_callbacks):  # noqa: F811
        agent = AgentFactory(shop=world["shop"], telegram_chat_id=7002)
        trip = plan_for(world, world["driver"], world["orders"][:1])
        with django_capture_on_commit_callbacks(execute=True):
            world["admin"].patch(f"{TRIPS}{trip['id']}/", {"driver_id": str(agent.id)}, format="json")
        assert [item["chat_id"] for _, item in tg_outbox if "chat_id" in item] == [7002]


class TestReport:
    def test_who_delivered_what(self, world, auth_client, shop_admin):  # noqa: F811
        agent = AgentFactory(shop=world["shop"], full_name="Sardor Agent")
        agent_trip = plan_for(world, agent, world["orders"][:2])
        run_trip(auth_client(agent), agent_trip["id"], amount="3000")
        admin_trip = plan_for(world, shop_admin, world["orders"][2:])
        run_trip(world["admin"], admin_trip["id"])

        body = world["admin"].get(REPORT).json()
        couriers = {row["name"]: row for row in body["couriers"]}
        assert couriers["Sardor Agent"]["role"] == "AGENT"
        assert couriers["Sardor Agent"]["trips"] == 1 and couriers["Sardor Agent"]["stops_delivered"] == 2
        assert couriers["Sardor Agent"]["collected"] == "6000.00"
        # Orders were 2 and 3 units of the same product (10 000 each).
        assert couriers["Sardor Agent"]["delivered_total"] == "50000.00"
        agent_products = [row for row in body["products"] if row["courier_id"] == str(agent.id)]
        assert len(agent_products) == 1
        assert agent_products[0]["quantity"] == "5.000" and agent_products[0]["orders"] == 2
        admin_products = [row for row in body["products"] if row["courier_id"] == str(shop_admin.id)]
        assert admin_products[0]["quantity"] == "4.000"
        assert body["deliveries"] == []

        mine = world["admin"].get(REPORT, {"courier": str(agent.id)}).json()
        assert [row["name"] for row in mine["couriers"]] == ["Sardor Agent"]
        assert sorted(row["customer_name"] for row in mine["deliveries"]) == ["Uzoq", "Yaqin"]

    def test_date_range_and_validation(self, world):  # noqa: F811
        plan_for(world, world["driver"], world["orders"][:1])
        yesterday = (TODAY - timedelta(days=1)).isoformat()
        assert (
            world["admin"].get(REPORT, {"date_from": yesterday, "date_to": yesterday}).json()["couriers"]
            == []
        )
        today = world["admin"].get(REPORT, {"date_from": TODAY.isoformat()}).json()
        assert today["couriers"][0]["stops_delivered"] == 0 and today["couriers"][0]["trips"] == 1
        bad = world["admin"].get(REPORT, {"date_from": TODAY.isoformat(), "date_to": yesterday})
        assert bad.status_code == 400

    def test_only_the_shop_admin_sees_it(self, world, auth_client, other_shop_admin):  # noqa: F811
        assert auth_client(AgentFactory(shop=world["shop"])).get(REPORT).status_code == 403
        assert auth_client(world["driver"]).get(REPORT).status_code == 403
        plan_for(world, world["driver"], world["orders"][:1])
        assert auth_client(other_shop_admin).get(REPORT).json()["couriers"] == []
