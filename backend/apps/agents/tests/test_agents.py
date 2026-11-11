from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import pytest
import time_machine
from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import AgentFactory
from apps.agents import partitions, services
from apps.agents.models import AgentLastLocation, AgentLocation
from apps.analytics.models import DailyAgentStat
from apps.audit.models import AuditLog
from apps.customers.tests.factories import CustomerFactory
from apps.orders.tests.test_orders import order_data, post, stocked

AGENTS = "/api/v1/agents/"
PING = "/api/v1/agents/location/"
POINT = {"latitude": "41.311081", "longitude": "69.240562", "accuracy": 12.4}


@pytest.mark.django_db
class TestManagement:
    def test_create_login_and_forced_password_change(self, auth_client, api_client, shop_admin):
        client = auth_client(shop_admin)
        response = client.post(
            AGENTS, {"username": "ali_agent", "full_name": "  Ali   Valiyev ", "phone": "90 123 45 67"}
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["agent"]["full_name"] == "Ali Valiyev" and body["agent"]["phone"] == "+998901234567"
        assert body["agent"]["must_change_password"] is True and len(body["temp_password"]) >= 10
        agent = User.objects.get(username="ali_agent")
        assert agent.role == "AGENT" and agent.shop_id == shop_admin.shop_id
        login = api_client.post(
            "/api/v1/auth/login/", {"username": "ali_agent", "password": body["temp_password"]}
        )
        assert login.status_code == 200 and login.json()["user"]["must_change_password"] is True
        assert AuditLog.objects.filter(action="agent.created").count() == 1

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({"username": "ab"}, "username"),
            ({"username": "bad name"}, "username"),
            ({"username": "ok_name", "phone": "123"}, "phone"),
            ({}, "username"),
        ],
    )
    def test_validation(self, auth_client, shop_admin, data, field):
        response = auth_client(shop_admin).post(AGENTS, data)
        assert response.status_code == 400 and field in response.json()["fields"]

    def test_username_is_globally_unique(self, auth_client, shop_admin, other_shop_admin):
        response = auth_client(shop_admin).post(AGENTS, {"username": other_shop_admin.username.upper()})
        assert response.status_code == 400 and "username" in response.json()["fields"]

    def test_list_update_and_isolation(self, auth_client, shop_admin, agent, other_shop_admin, other_shop):
        foreign = AgentFactory(shop=other_shop)
        client = auth_client(shop_admin)
        rows = client.get(AGENTS).json()["results"]
        assert [r["id"] for r in rows] == [str(agent.id)]  # no shop admin, no other shop's agents
        response = client.patch(f"{AGENTS}{agent.id}/", {"full_name": "Yangi Ism", "username": "hack"})
        assert response.status_code == 200 and response.json()["full_name"] == "Yangi Ism"
        agent.refresh_from_db()
        assert agent.username != "hack"
        assert client.get(f"{AGENTS}{foreign.id}/").status_code == 404
        assert client.patch(f"{AGENTS}{foreign.id}/", {"full_name": "x"}).status_code == 404
        assert client.post(f"{AGENTS}{foreign.id}/toggle-active/").status_code == 404
        assert client.post(f"{AGENTS}{foreign.id}/reset-password/").status_code == 404
        assert client.get(f"{AGENTS}{shop_admin.id}/").status_code == 404  # admins are not agents
        assert client.get(AGENTS, {"search": "yangi"}).json()["count"] == 1
        assert client.get(AGENTS, {"is_active": "false"}).json()["count"] == 0

    def test_only_shop_admin(self, auth_client, agent, super_admin):
        for user in (agent, super_admin):
            client = auth_client(user)
            assert client.get(AGENTS).status_code == 403
            assert client.post(AGENTS, {"username": "new_agent"}).status_code == 403
            assert client.get(f"{AGENTS}stats/").status_code == 403
            assert client.get(f"{AGENTS}live-locations/").status_code == 403

    def test_block_ends_sessions_and_unblock_restores(self, auth_client, shop_admin, agent):
        agent_client = auth_client(agent)
        assert agent_client.get("/api/v1/auth/me/").status_code == 200
        admin = auth_client(shop_admin)
        assert admin.post(f"{AGENTS}{agent.id}/toggle-active/").json()["is_active"] is False
        assert agent_client.get("/api/v1/auth/me/").status_code == 401
        assert admin.post(f"{AGENTS}{agent.id}/toggle-active/").json()["is_active"] is True
        agent.refresh_from_db()
        assert auth_client(agent).get("/api/v1/auth/me/").status_code == 200
        assert set(AuditLog.objects.values_list("action", flat=True)) >= {"agent.blocked", "agent.unblocked"}

    def test_reset_password(self, auth_client, api_client, shop_admin, agent):
        old_client = auth_client(agent)
        temp = auth_client(shop_admin).post(f"{AGENTS}{agent.id}/reset-password/").json()["temp_password"]
        assert old_client.get("/api/v1/auth/me/").status_code == 401
        login = api_client.post("/api/v1/auth/login/", {"username": agent.username, "password": temp})
        assert login.status_code == 200 and login.json()["user"]["must_change_password"] is True


@pytest.mark.django_db
class TestLocation:
    def test_ping_stores_point_and_last_location(self, auth_client, agent):
        client = auth_client(agent)
        assert client.post(PING, POINT, format="json").status_code == 204
        point = AgentLocation.objects.get(agent_id=agent.id)
        assert (point.latitude, point.accuracy, point.shop_id) == (D("41.311081"), 12, agent.shop_id)
        assert AgentLastLocation.objects.get(agent=agent).longitude == D("69.240562")
        # a second ping within 30 s is accepted but ignored
        assert client.post(PING, {**POINT, "latitude": "41.4"}, format="json").status_code == 204
        assert AgentLocation.objects.filter(agent_id=agent.id).count() == 1
        cache.clear()
        client.post(PING, {**POINT, "latitude": "41.4"}, format="json")
        assert AgentLocation.objects.filter(agent_id=agent.id).count() == 2
        assert AgentLastLocation.objects.get(agent=agent).latitude == D("41.400000")

    @pytest.mark.parametrize(
        "patch", [{"latitude": "91"}, {"longitude": "-181"}, {"accuracy": -1}, {"latitude": None}]
    )
    def test_invalid_points(self, auth_client, agent, patch):
        assert auth_client(agent).post(PING, {**POINT, **patch}, format="json").status_code == 400

    def test_only_agents_and_active_subscription(self, auth_client, shop_admin, agent, api_client):
        assert auth_client(shop_admin).post(PING, POINT, format="json").status_code == 403
        assert api_client.post(PING, POINT, format="json").status_code == 401
        agent.shop.plan_expires_at = timezone.now() - timedelta(days=1)
        agent.shop.save()
        response = auth_client(agent).post(PING, POINT, format="json")
        assert response.status_code == 403 and response.json()["code"] == "subscription_expired"

    def test_device_time_rules(self, agent):
        now = timezone.now()
        assert services._clean_time(None) >= now
        recent = now - timedelta(hours=2)
        assert services._clean_time(recent) == recent
        assert services._clean_time(now + timedelta(hours=1)) < now + timedelta(minutes=1)
        assert services._clean_time(now - timedelta(days=3)) >= now

    def test_late_point_does_not_replace_newer_last_location(self, agent):
        now = timezone.now()
        services.record_location(agent, D("41.1"), D("69.1"), 5, now)
        cache.clear()
        services.record_location(agent, D("41.2"), D("69.2"), 5, now - timedelta(hours=1))
        assert AgentLastLocation.objects.get(agent=agent).latitude == D("41.100000")
        assert AgentLocation.objects.filter(agent_id=agent.id).count() == 2

    def test_missing_partition_is_created_on_demand(self, agent):
        with time_machine.travel("2031-05-10 10:00:00+05:00", tick=False):
            assert "agents_agentlocation_y2031m05" not in partitions.existing_partitions()
            assert services.record_location(agent, D("41.1"), D("69.1"), 5) is True
            assert "agents_agentlocation_y2031m05" in partitions.existing_partitions()
            assert AgentLocation.objects.filter(agent_id=agent.id).count() == 1

    def test_live_map_and_route(self, auth_client, shop_admin, agent, other_shop_admin):
        blocked = AgentFactory(shop=agent.shop, is_active=False)
        with time_machine.travel("2026-11-10 09:00:00+05:00", tick=False) as traveller:
            for index, accuracy in enumerate([10, 500, 20]):
                cache.clear()
                services.record_location(agent, D("41.30") + D(index) / 100, D("69.24"), accuracy)
                traveller.shift(timedelta(minutes=1))
            cache.clear()
            services.record_location(blocked, D("41.5"), D("69.5"), 5)
            traveller.shift(timedelta(minutes=10))
            client = auth_client(shop_admin)
            live = client.get(f"{AGENTS}live-locations/").json()
            assert [row["agent_id"] for row in live] == [str(agent.id)]  # blocked agents are hidden
            assert live[0]["latitude"] == "41.320000" and live[0]["online"] is False
            route = client.get(f"{AGENTS}{agent.id}/route/", {"date": "2026-11-10"}).json()
            assert [p["accurate"] for p in route] == [True, False, True]
            assert route[0]["recorded_at"].startswith("2026-11-10T09:00:00")
            assert client.get(f"{AGENTS}{agent.id}/route/", {"date": "2026-11-09"}).json() == []
            assert len(client.get(f"{AGENTS}{agent.id}/route/").json()) == 3
            assert client.get(f"{AGENTS}{agent.id}/route/", {"date": "x"}).status_code == 400
            other = auth_client(other_shop_admin)
            assert other.get(f"{AGENTS}live-locations/").json() == []
            assert other.get(f"{AGENTS}{agent.id}/route/").status_code == 404


@pytest.mark.django_db
class TestFigures:
    def test_active_agents_today(self, auth_client, shop_admin, agent):
        shop = shop_admin.shop
        product = stocked(shop, price=D("1000"))
        customer = CustomerFactory(shop=shop)
        post(auth_client(agent), order_data(customer, [(product, 3)]))
        post(auth_client(agent), order_data(customer, [(product, 2)]))
        services.record_location(agent, D("41.3"), D("69.2"), 8)
        idle = AgentFactory(shop=shop, full_name="Zokir")
        AgentFactory(shop=shop, is_active=False)
        rows = auth_client(shop_admin).get(f"{AGENTS}active/").json()
        by_id = {row["agent_id"]: row for row in rows}
        assert len(rows) == 2
        assert by_id[str(agent.id)]["orders_today"] == 2 and by_id[str(agent.id)]["total_today"] == "5000.00"
        assert by_id[str(agent.id)]["online"] is True
        assert by_id[str(idle.id)] == {
            "agent_id": str(idle.id),
            "name": "Zokir",
            "username": idle.username,
            "phone": "",
            "orders_today": 0,
            "total_today": "0.00",
            "last_seen_at": None,
            "online": False,
        }

    def test_monthly_stats_and_report(self, auth_client, shop_admin, agent):
        shop = shop_admin.shop
        second = AgentFactory(shop=shop, full_name="Bobur")
        AgentFactory(shop=shop, is_active=False, full_name="Ketgan")  # no sales → hidden
        rows = [
            (agent, date(2026, 11, 3), 2, "300000", "90000"),
            (agent, date(2026, 11, 9), 1, "100000", "30000"),
            (agent, date(2026, 10, 5), 1, "200000", "50000"),
            (agent, date(2026, 10, 28), 9, "900000", "1"),  # outside the same-days window
            (shop_admin, date(2026, 11, 3), 5, "999999", "1"),  # not an agent
        ]
        for user, day, orders, revenue, profit in rows:
            DailyAgentStat.objects.create(
                shop=shop, agent=user, date=day, orders_count=orders, revenue=D(revenue), profit=D(profit)
            )
        with time_machine.travel("2026-11-10 12:00:00+05:00", tick=False):
            client = auth_client(shop_admin)
            stats = client.get(f"{AGENTS}stats/").json()
            assert [row["name"] for row in stats] == [agent.full_name or agent.username, "Bobur"]
            first = stats[0]
            assert first["orders_count"] == 3 and first["revenue"] == "400000.00"
            assert first["prev_revenue"] == "200000.00" and first["revenue_change_pct"] == 100.0
            assert first["profit_change_pct"] == 140.0
            assert stats[1]["revenue"] == "0.00" and stats[1]["revenue_change_pct"] is None
            assert stats[1]["agent_id"] == str(second.id)
            past = client.get(f"{AGENTS}stats/", {"month": "2026-10"}).json()
            assert past[0]["revenue"] == "1100000.00"
            assert client.get(f"{AGENTS}stats/", {"month": "2026-99"}).status_code == 400
            report = client.get(f"{AGENTS}{agent.id}/report/").json()
            assert report["revenue"] == "400000.00" and len(report["daily"]) == 10
            assert report["daily"][2] == {
                "date": "2026-11-03",
                "orders_count": 2,
                "revenue": "300000.00",
                "profit": "90000.00",
            }


@pytest.mark.django_db
class TestPartitions:
    def test_names_and_ensure(self):
        assert partitions.partition_name(2026, 3) == "agents_agentlocation_y2026m03"
        names = partitions.ensure_partitions(now=datetime(2030, 12, 15, tzinfo=UTC))
        assert names == [
            "agents_agentlocation_y2030m11",
            "agents_agentlocation_y2030m12",
            "agents_agentlocation_y2031m01",
            "agents_agentlocation_y2031m02",
        ]
        assert set(names) <= set(partitions.existing_partitions())
        assert partitions.ensure_partitions(now=datetime(2030, 12, 15, tzinfo=UTC)) == names  # idempotent

    def test_retention_drops_only_old_partitions(self):
        partitions.ensure_partition(2020, 1)
        partitions.ensure_partition(2020, 2)
        dropped = partitions.drop_old_partitions(now=datetime(2020, 5, 15, tzinfo=UTC))
        # January ended 1 Feb (104 days before) → dropped; February ended 1 Mar (75 days) → kept
        assert dropped == ["agents_agentlocation_y2020m01"]
        assert "agents_agentlocation_y2020m02" in partitions.existing_partitions()

    def test_task(self):
        from apps.agents.tasks import maintain_partitions

        result = maintain_partitions()
        assert len(result["ensured"]) == 4
