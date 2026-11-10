import threading
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.db import connection, transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.bonuses import services
from apps.bonuses.models import BonusApplication
from apps.catalog.tests.factories import ProductFactory

from .factories import BonusRuleFactory

RULES = "/api/v1/bonuses/rules/"
SIMULATE = "/api/v1/bonuses/simulate/"
REPORT = "/api/v1/bonuses/report/"


def detail(rule):
    return f"{RULES}{rule.id}/"


def give(shop_id, product, quantity):
    """Plan + commit like an order would (phase 5)."""
    with transaction.atomic():
        plan = services.plan_bonuses(shop_id, [(product, D(quantity))], lock=True)
        services.commit_plan(plan)
    return plan


@pytest.mark.django_db
class TestRulesApi:
    def test_create_global_rule(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        response = client.post(RULES, {"product_id": None, "buy_qty": "10", "bonus_qty": "1"})
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["product"] is None
        assert body["buy_qty"] == "10.000" and body["bonus_qty"] == "1.000"
        assert body["is_repeatable"] is True and body["is_active"] is True
        assert body["status"] == "active" and body["budget_remaining"] is None
        assert body["applications_count"] == 0
        assert AuditLog.objects.filter(action="bonus_rule.created").count() == 1

    def test_create_product_rule_with_budget(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        response = auth_client(shop_admin).post(
            RULES,
            {
                "product_id": str(product.id),
                "buy_qty": "50",
                "bonus_qty": "7",
                "is_repeatable": False,
                "budget_total": "100",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["product"]["id"] == str(product.id) and body["product"]["name"] == product.name
        assert body["budget_remaining"] == "100.000"

    @pytest.mark.parametrize("field", ["buy_qty", "bonus_qty", "budget_total"])
    def test_whole_numbers_for_global_and_piece_products(self, auth_client, shop_admin, field):
        client = auth_client(shop_admin)
        product = ProductFactory(shop=shop_admin.shop, unit="dona")
        for product_id in (None, str(product.id)):
            data = {"product_id": product_id, "buy_qty": "10", "bonus_qty": "1", field: "1.5"}
            response = client.post(RULES, data)
            assert response.status_code == 400 and field in response.json()["fields"]

    def test_fractional_product_allows_decimals(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, unit="kg")
        response = auth_client(shop_admin).post(
            RULES,
            {"product_id": str(product.id), "buy_qty": "10.5", "bonus_qty": "0.25", "budget_total": "2.5"},
        )
        assert response.status_code == 201

    @pytest.mark.parametrize(
        "data",
        [
            {"buy_qty": "0", "bonus_qty": "1"},
            {"buy_qty": "10", "bonus_qty": "-1"},
            {"buy_qty": "10"},
            {"buy_qty": "200000", "bonus_qty": "1"},
            {"buy_qty": "10", "bonus_qty": "1", "budget_total": "0"},
        ],
    )
    def test_invalid_values(self, auth_client, shop_admin, data):
        assert auth_client(shop_admin).post(RULES, data).status_code == 400

    def test_window_must_be_ordered(self, auth_client, shop_admin):
        now = timezone.now()
        response = auth_client(shop_admin).post(
            RULES,
            {"buy_qty": "10", "bonus_qty": "1", "starts_at": now.isoformat(), "ends_at": now.isoformat()},
        )
        assert response.status_code == 400 and "ends_at" in response.json()["fields"]

    def test_duplicate_buy_qty_rejected_until_archived(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        product = ProductFactory(shop=shop_admin.shop)
        first = client.post(RULES, {"buy_qty": "10", "bonus_qty": "1"}).json()
        response = client.post(RULES, {"buy_qty": "10", "bonus_qty": "2"})
        assert response.status_code == 400 and "buy_qty" in response.json()["fields"]
        # same buy_qty for a product rule is a different scope
        assert (
            client.post(RULES, {"product_id": str(product.id), "buy_qty": "10", "bonus_qty": "2"}).status_code
            == 201
        )
        assert (
            client.post(RULES, {"product_id": str(product.id), "buy_qty": "10", "bonus_qty": "3"}).status_code
            == 400
        )
        client.delete(f"{RULES}{first['id']}/")
        assert client.post(RULES, {"buy_qty": "10", "bonus_qty": "2"}).status_code == 201

    def test_product_of_other_shop_is_404(self, auth_client, shop_admin, other_shop):
        product = ProductFactory(shop=other_shop)
        response = auth_client(shop_admin).post(
            RULES, {"product_id": str(product.id), "buy_qty": "10", "bonus_qty": "1"}
        )
        assert response.status_code == 404

    def test_tenant_isolation_and_roles(self, auth_client, shop_admin, agent, other_shop_admin):
        rule = BonusRuleFactory(shop=shop_admin.shop)
        assert auth_client(other_shop_admin).get(detail(rule)).status_code == 404
        assert auth_client(other_shop_admin).get(RULES).json()["count"] == 0
        agent_client = auth_client(agent)
        assert agent_client.get(RULES).status_code == 403
        assert agent_client.post(SIMULATE, {"quantity": "10"}).status_code == 403
        assert agent_client.get(REPORT).status_code == 403

    def test_list_filters(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        BonusRuleFactory(shop=shop_admin.shop, buy_qty=10)
        BonusRuleFactory(shop=shop_admin.shop, product=product, buy_qty=5)
        BonusRuleFactory(shop=shop_admin.shop, buy_qty=20, is_archived=True, is_active=False)
        client = auth_client(shop_admin)
        assert client.get(RULES).json()["count"] == 3
        assert client.get(RULES, {"archived": "false"}).json()["count"] == 2
        assert client.get(RULES, {"scope": "global", "archived": "false"}).json()["count"] == 1
        results = client.get(RULES, {"scope": "product"}).json()["results"]
        assert [r["product"]["id"] for r in results] == [str(product.id)]
        assert client.get(RULES, {"search": product.code}).json()["count"] == 1

    def test_patch_keeps_unsent_fields(self, auth_client, shop_admin):
        rule = BonusRuleFactory(shop=shop_admin.shop, is_active=False, is_repeatable=False)
        response = auth_client(shop_admin).patch(detail(rule), {"bonus_qty": "2"})
        assert response.status_code == 200
        rule.refresh_from_db()
        assert rule.bonus_qty == D(2) and rule.is_active is False and rule.is_repeatable is False
        log = AuditLog.objects.get(action="bonus_rule.updated")
        assert log.old == {"bonus_qty": "1.000"} and log.new == {"bonus_qty": "2.000"}

    def test_put_not_allowed(self, auth_client, shop_admin):
        rule = BonusRuleFactory(shop=shop_admin.shop)
        assert (
            auth_client(shop_admin).put(detail(rule), {"buy_qty": "10", "bonus_qty": "1"}).status_code == 405
        )

    def test_used_rule_is_immutable_but_budget_editable(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        rule = BonusRuleFactory(shop=shop_admin.shop, budget_total=D(10))
        give(shop_admin.shop_id, product, 30)  # 3 bonus used
        client = auth_client(shop_admin)
        response = client.patch(detail(rule), {"buy_qty": "5", "bonus_qty": "1", "is_repeatable": True})
        assert response.status_code == 400
        assert set(response.json()["fields"]) == {"buy_qty"}  # unchanged values are fine
        assert client.patch(detail(rule), {"product_id": str(product.id)}).status_code == 400
        response = client.patch(detail(rule), {"budget_total": "2"})
        assert response.status_code == 400 and "budget_total" in response.json()["fields"]
        response = client.patch(detail(rule), {"budget_total": "3"})
        assert response.status_code == 200 and response.json()["status"] == "exhausted"
        assert response.json()["applications_count"] == 1
        assert client.patch(detail(rule), {"budget_total": None}).json()["budget_remaining"] is None

    def test_cannot_activate_exhausted_rule(self, auth_client, shop_admin):
        rule = BonusRuleFactory(shop=shop_admin.shop, budget_total=D(5), budget_used=D(5), is_active=False)
        client = auth_client(shop_admin)
        response = client.patch(detail(rule), {"is_active": True})
        assert response.status_code == 400 and "is_active" in response.json()["fields"]
        response = client.patch(detail(rule), {"is_active": True, "budget_total": "8"})
        assert response.status_code == 200 and response.json()["status"] == "active"

    def test_delete_archives(self, auth_client, shop_admin):
        rule = BonusRuleFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        response = client.delete(detail(rule))
        assert response.status_code == 200 and response.json()["status"] == "archived"
        rule.refresh_from_db()
        assert rule.is_archived and not rule.is_active
        assert client.patch(detail(rule), {"bonus_qty": "2"}).status_code == 400
        assert client.delete(detail(rule)).status_code == 200  # idempotent
        assert AuditLog.objects.filter(action="bonus_rule.archived").count() == 1

    def test_statuses(self, auth_client, shop_admin):
        now = timezone.now()
        shop = shop_admin.shop
        BonusRuleFactory(shop=shop, buy_qty=1, starts_at=now + timedelta(days=1))
        BonusRuleFactory(
            shop=shop, buy_qty=2, ends_at=now - timedelta(days=1), starts_at=now - timedelta(days=2)
        )
        BonusRuleFactory(shop=shop, buy_qty=3, is_active=False)
        BonusRuleFactory(shop=shop, buy_qty=4)
        rows = auth_client(shop_admin).get(RULES, {"ordering": "buy_qty"}).json()["results"]
        assert [r["status"] for r in rows] == ["scheduled", "expired", "inactive", "active"]


@pytest.mark.django_db
class TestSimulate:
    def test_spec_examples_with_global_tiers(self, auth_client, shop_admin):
        BonusRuleFactory(shop=shop_admin.shop, buy_qty=50, bonus_qty=7, is_repeatable=False)
        BonusRuleFactory(shop=shop_admin.shop, buy_qty=10, bonus_qty=1)
        client = auth_client(shop_admin)
        body = client.post(SIMULATE, {"product_id": None, "quantity": "60"}).json()
        assert body["total_bonus"] == "8.000"
        assert [(b["buy_qty"], b["times"], b["bonus_qty"]) for b in body["breakdown"]] == [
            ("50.000", 1, "7.000"),
            ("10.000", 1, "1.000"),
        ]
        assert client.post(SIMULATE, {"quantity": "25"}).json()["total_bonus"] == "2.000"

    def test_product_override_and_exclusion(self, auth_client, shop_admin):
        shop = shop_admin.shop
        own = ProductFactory(shop=shop)
        excluded = ProductFactory(shop=shop, exclude_from_global_bonus=True)
        plain = ProductFactory(shop=shop)
        BonusRuleFactory(shop=shop, buy_qty=10, bonus_qty=1)
        BonusRuleFactory(shop=shop, product=own, buy_qty=10, bonus_qty=3)
        client = auth_client(shop_admin)

        def total(product):
            return client.post(SIMULATE, {"product_id": str(product.id), "quantity": "25"}).json()[
                "total_bonus"
            ]

        assert total(own) == "6.000"
        assert total(excluded) == "0.000"
        assert total(plain) == "2.000"

    def test_fractional_quantity(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, unit="kg")
        BonusRuleFactory(shop=shop_admin.shop, product=product, buy_qty=D("10"), bonus_qty=D("0.5"))
        client = auth_client(shop_admin)
        body = client.post(SIMULATE, {"product_id": str(product.id), "quantity": "25.5"}).json()
        assert body["total_bonus"] == "1.000"
        response = client.post(SIMULATE, {"quantity": "25.5"})
        assert response.status_code == 400 and "quantity" in response.json()["fields"]

    def test_inactive_rules_ignored_and_other_shop_product_404(self, auth_client, shop_admin, other_shop):
        BonusRuleFactory(shop=shop_admin.shop, is_active=False)
        client = auth_client(shop_admin)
        assert client.post(SIMULATE, {"quantity": "100"}).json() == {"total_bonus": "0.000", "breakdown": []}
        other = ProductFactory(shop=other_shop)
        assert client.post(SIMULATE, {"product_id": str(other.id), "quantity": "10"}).status_code == 404


@pytest.mark.django_db
class TestPlanAndCommit:
    def test_commit_spends_budget_and_auto_deactivates(self, shop_admin):
        shop = shop_admin.shop
        a = ProductFactory(shop=shop, code="A1")
        b = ProductFactory(shop=shop, code="B1")
        rule = BonusRuleFactory(shop=shop, budget_total=D(4))
        with transaction.atomic():
            plan = services.plan_bonuses(shop.id, [(b, D(30)), (a, D(30))], lock=True)
            applications = services.commit_plan(plan, user=shop_admin)
        assert plan.bonus_for(a.id) == D(3) and plan.bonus_for(b.id) == D(1) and plan.total_bonus == D(4)
        assert plan.bonus_for("missing") == 0
        assert len(applications) == 2
        rule.refresh_from_db()
        assert rule.budget_used == D(4) and rule.is_active is False
        assert services.rule_status(rule) == "exhausted"
        assert AuditLog.objects.filter(action="bonus_budget_exhausted", object_id=str(rule.id)).count() == 1
        snapshot = BonusApplication.objects.get(product=a)
        assert (snapshot.buy_qty, snapshot.bonus_qty_per_time, snapshot.times, snapshot.bonus_qty) == (
            D(10),
            D(1),
            3,
            D(3),
        )
        # nothing left: next order gets nothing
        assert give(shop.id, a, 100).total_bonus == 0

    def test_release_budget_does_not_reactivate(self, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        rule = BonusRuleFactory(shop=shop_admin.shop, budget_total=D(2))
        give(shop_admin.shop_id, product, 20)
        rule = services.release_budget(shop_admin.shop_id, rule.id, D(1))
        assert rule.budget_used == D(1) and rule.is_active is False
        rule = services.release_budget(shop_admin.shop_id, rule.id, D(5))
        assert rule.budget_used == D(0)

    def test_unlimited_rule_counts_usage(self, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        rule = BonusRuleFactory(shop=shop_admin.shop)
        give(shop_admin.shop_id, product, 25)
        rule.refresh_from_db()
        assert rule.budget_used == D(2) and rule.is_active is True

    def test_commit_requires_locked_plan(self, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        plan = services.plan_bonuses(shop_admin.shop_id, [(product, D(10))])
        with pytest.raises(RuntimeError):
            services.commit_plan(plan)


@pytest.mark.django_db(transaction=True)
def test_plan_lock_requires_transaction(shop_admin):
    product = ProductFactory(shop=shop_admin.shop)
    with pytest.raises(RuntimeError):
        services.plan_bonuses(shop_admin.shop_id, [(product, D(10))], lock=True)


@pytest.mark.django_db(transaction=True)
def test_concurrent_orders_never_exceed_shared_budget(shop_admin):
    """Five parallel orders of 30 against a budget of 7: exactly 7 bonus units in total (PostgreSQL)."""
    shop = shop_admin.shop
    products = [ProductFactory(shop=shop) for _ in range(5)]
    rule = BonusRuleFactory(shop=shop, budget_total=D(7))
    barrier = threading.Barrier(5)
    given: list[D] = []

    def worker(product):
        try:
            barrier.wait()
            given.append(give(shop.id, product, 30).total_bonus)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(p,)) for p in products]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    rule.refresh_from_db()
    assert sum(given) == D(7) == rule.budget_used
    assert sorted(given) == [D(0), D(0), D(1), D(3), D(3)]
    assert rule.is_active is False


@pytest.mark.django_db
class TestReport:
    def test_report_by_period(self, auth_client, shop_admin, other_shop):
        shop = shop_admin.shop
        product = ProductFactory(shop=shop, name="Daftar")
        rule = BonusRuleFactory(shop=shop, product=product, budget_total=D(100))
        BonusRuleFactory(shop=shop, buy_qty=7)
        BonusRuleFactory(shop=other_shop)
        give(shop.id, product, 25)
        give(shop.id, product, 10)
        old = BonusApplication.objects.filter(rule=rule).order_by("created_at").first()
        BonusApplication.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))

        client = auth_client(shop_admin)
        rows = client.get(REPORT).json()
        assert len(rows) == 2
        top = rows[0]
        assert top["rule_id"] == str(rule.id) and top["product_name"] == "Daftar"
        assert top["times_used"] == 3 and top["bonus_given"] == "3.000"
        assert top["budget_remaining"] == "97.000" and top["status"] == "active"
        assert rows[1]["times_used"] == 0 and rows[1]["product_name"] is None

        today = timezone.localdate()
        recent = client.get(
            REPORT, {"date_from": (today - timedelta(days=7)).isoformat(), "date_to": today.isoformat()}
        ).json()
        assert recent[0]["times_used"] == 1 and recent[0]["bonus_given"] == "1.000"
        response = client.get(
            REPORT, {"date_from": today.isoformat(), "date_to": (today - timedelta(days=1)).isoformat()}
        )
        assert response.status_code == 400
