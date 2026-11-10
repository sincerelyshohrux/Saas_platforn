from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit.models import AuditLog
from apps.bonuses import services
from apps.bonuses.models import BonusRule
from apps.catalog.models import Category
from apps.catalog.tests.factories import ProductFactory
from apps.catalog.tests.test_import_api import xlsx_bytes

from .factories import BonusRuleFactory

pytestmark = pytest.mark.django_db

RULES = "/api/v1/bonuses/rules/"
BULK = f"{RULES}bulk/"
IMPORT = f"{RULES}import/"
SIMULATE = "/api/v1/bonuses/simulate/"
TIERS = [{"buy_qty": "10", "bonus_qty": "1"}, {"buy_qty": "20", "bonus_qty": "3", "is_repeatable": False}]


class TestCategoryRules:
    def test_category_rule_api_and_engine(self, auth_client, shop_admin):
        shop = shop_admin.shop
        soap = Category.objects.create(shop=shop, name="Sovun")
        ariel = ProductFactory(shop=shop, category=soap)
        pen = ProductFactory(shop=shop)
        client = auth_client(shop_admin)
        client.post(RULES, {"buy_qty": "10", "bonus_qty": "1"})
        response = client.post(RULES, {"category_id": str(soap.id), "buy_qty": "10", "bonus_qty": "2"})
        assert response.status_code == 201
        assert response.json()["category"] == {"id": str(soap.id), "name": "Sovun"}
        assert response.json()["product"] is None
        # same buy quantity in another scope is fine; in the same category it is a duplicate
        assert (
            client.post(RULES, {"category_id": str(soap.id), "buy_qty": "10", "bonus_qty": "3"}).status_code
            == 400
        )

        def bonus(product):
            return client.post(SIMULATE, {"product_id": str(product.id), "quantity": "20"}).json()[
                "total_bonus"
            ]

        assert bonus(ariel) == "4.000"  # category rule wins
        assert bonus(pen) == "2.000"  # global
        assert client.post(SIMULATE, {"quantity": "20"}).json()["total_bonus"] == "2.000"
        assert client.get(RULES, {"scope": "category"}).json()["count"] == 1
        assert client.get(RULES, {"scope": "global"}).json()["count"] == 1
        assert client.get(RULES, {"search": "sovun"}).json()["count"] == 1

    def test_product_and_category_together_rejected(self, auth_client, shop_admin, other_shop):
        soap = Category.objects.create(shop=shop_admin.shop, name="Sovun")
        product = ProductFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        data = {"product_id": str(product.id), "category_id": str(soap.id), "buy_qty": "10", "bonus_qty": "1"}
        response = client.post(RULES, data)
        assert response.status_code == 400 and "category_id" in response.json()["fields"]
        foreign = Category.objects.create(shop=other_shop, name="X")
        response = client.post(RULES, {"category_id": str(foreign.id), "buy_qty": "10", "bonus_qty": "1"})
        assert response.status_code == 404

    def test_category_rules_are_whole_numbers(self, auth_client, shop_admin):
        soap = Category.objects.create(shop=shop_admin.shop, name="Sovun")
        response = auth_client(shop_admin).post(
            RULES, {"category_id": str(soap.id), "buy_qty": "10", "bonus_qty": "0.5"}
        )
        assert response.status_code == 400 and "bonus_qty" in response.json()["fields"]

    def test_report_names_category(self, auth_client, shop_admin):
        soap = Category.objects.create(shop=shop_admin.shop, name="Sovun")
        BonusRuleFactory(shop=shop_admin.shop, category=soap)
        row = auth_client(shop_admin).get("/api/v1/bonuses/report/").json()[0]
        assert row["category_name"] == "Sovun" and row["product_name"] is None


class TestBulk:
    def test_many_products_many_tiers(self, auth_client, shop_admin):
        products = [ProductFactory(shop=shop_admin.shop) for _ in range(5)]
        client = auth_client(shop_admin)
        response = client.post(
            BULK,
            {
                "target": "products",
                "product_ids": [str(p.id) for p in products] + [str(products[0].id)],
                "tiers": TIERS,
                "budget_total": "100",
            },
        )
        assert response.status_code == 201, response.json()
        assert response.json() == {"created": 10, "replaced": 0, "skipped": []}
        rule = BonusRule.objects.get(product=products[0], buy_qty=20)
        assert rule.bonus_qty == D(3) and rule.is_repeatable is False and rule.budget_total == D(100)
        assert AuditLog.objects.filter(action="bonus_rule.bulk_created").count() == 1

        # again: skipped unless replace_existing
        again = client.post(
            BULK, {"target": "products", "product_ids": [str(products[0].id)], "tiers": TIERS}
        )
        body = again.json()
        assert body["created"] == 0 and len(body["skipped"]) == 2
        assert body["skipped"][0]["code"] == products[0].code
        replaced = client.post(
            BULK,
            {
                "target": "products",
                "product_ids": [str(products[0].id)],
                "tiers": TIERS[:1],
                "replace_existing": True,
            },
        ).json()
        assert replaced == {"created": 1, "replaced": 1, "skipped": []}
        assert BonusRule.objects.filter(product=products[0], is_archived=False).count() == 2

    def test_category_and_all_targets(self, auth_client, shop_admin):
        soap = Category.objects.create(shop=shop_admin.shop, name="Sovun")
        client = auth_client(shop_admin)
        response = client.post(BULK, {"target": "category", "category_id": str(soap.id), "tiers": TIERS})
        assert response.json()["created"] == 2
        assert BonusRule.objects.filter(category=soap).count() == 2
        response = client.post(BULK, {"target": "all", "tiers": TIERS[:1]})
        assert response.json()["created"] == 1
        assert BonusRule.objects.filter(product=None, category=None).count() == 1

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({"target": "products", "tiers": TIERS}, "product_ids"),
            ({"target": "category", "tiers": TIERS}, "category_id"),
            ({"target": "all", "tiers": [TIERS[0], TIERS[0]]}, "tiers"),
            ({"target": "all", "tiers": [{"buy_qty": "10", "bonus_qty": "0.5"}]}, "tiers"),
            ({"target": "all", "tiers": []}, "tiers"),
            (
                {
                    "target": "all",
                    "tiers": TIERS,
                    "starts_at": "2026-12-01T00:00:00Z",
                    "ends_at": "2026-11-01T00:00:00Z",
                },
                "ends_at",
            ),
        ],
    )
    def test_validation(self, auth_client, shop_admin, data, field):
        response = auth_client(shop_admin).post(BULK, data)
        assert response.status_code == 400
        assert any(key.split(".")[0] == field for key in response.json()["fields"])

    def test_fractional_products_allow_decimal_tiers(self, auth_client, shop_admin):
        rice = ProductFactory(shop=shop_admin.shop, unit="kg")
        response = auth_client(shop_admin).post(
            BULK,
            {
                "target": "products",
                "product_ids": [str(rice.id)],
                "tiers": [{"buy_qty": "10", "bonus_qty": "0.5"}],
            },
        )
        assert response.json()["created"] == 1

    def test_foreign_product_is_404_and_agent_403(self, auth_client, shop_admin, other_shop, agent):
        foreign = ProductFactory(shop=other_shop)
        data = {"target": "products", "product_ids": [str(foreign.id)], "tiers": TIERS}
        assert auth_client(shop_admin).post(BULK, data).status_code == 404
        assert auth_client(agent).post(BULK, data).status_code == 403
        assert BonusRule.objects.count() == 0


def upload(client, name, content):
    return client.post(IMPORT, {"file": SimpleUploadedFile(name, content)}, format="multipart")


class TestImport:
    def test_xlsx_import(self, auth_client, shop_admin):
        shop = shop_admin.shop
        ProductFactory(shop=shop, code="A1")
        ProductFactory(shop=shop, code="B2")
        ProductFactory(shop=shop, code="K1", unit="kg")
        old = BonusRuleFactory(
            shop=shop, product=ProductFactory(shop=shop, code="C3"), buy_qty=10, bonus_qty=1
        )
        content = xlsx_bytes(
            [
                ("Bonus qoidalari",),
                ("Kod", "Nechta olsa", "Bonus", "Takroriy", "Budjet"),
                ("A1", 10, 1, "ha", None),
                ("A1", 50, 7, "yo'q", 100),
                ("B2", "10", "2", None, None),
                ("C3", 10, 2, None, None),  # replaces the existing 10→1
                ("K1", "5,5", "0.5", None, None),
                ("A1", 10, 2, None, None),  # duplicate of line 3 → this one wins
                ("ZZ", 10, 1, None, None),
                ("B2", 0, 1, None, None),
                ("B2", 10, "x", None, None),
                ("B2", 20, 1, "balki", None),
                ("B2", 30, 1, None, "-5"),
                ("B2", "1.5", 1, None, None),
                ("", 10, 1, None, None),
            ]
        )
        response = upload(auth_client(shop_admin), "bonus.xlsx", content)
        assert response.status_code == 200, response.json()
        body = response.json()
        assert body["total"] == 13
        assert body["created"] == 5 and body["replaced"] == 1
        reasons = {(e["line"], e["reason"]) for e in body["errors"]}
        assert len(body["errors"]) == 8
        assert (9, "Bu kodli mahsulot topilmadi") in reasons
        assert any("Takroriy qator" in reason for _, reason in reasons)
        assert any("butun son" in reason for _, reason in reasons)
        a1 = BonusRule.objects.get(product__code="A1", buy_qty=10)
        assert a1.bonus_qty == D(2)
        a50 = BonusRule.objects.get(product__code="A1", buy_qty=50)
        assert a50.is_repeatable is False and a50.budget_total == D(100)
        old.refresh_from_db()
        assert old.is_archived

    def test_csv_and_bad_files(self, auth_client, shop_admin):
        ProductFactory(shop=shop_admin.shop, code="A1")
        client = auth_client(shop_admin)
        csv = b"kod;olsa;bonus\nA1;10;1\n"
        assert upload(client, "b.csv", csv).json()["created"] == 1
        response = upload(client, "b.csv", b"kod;narx\nA1;10\n")
        assert response.status_code == 400 and "nechta olsa" in response.json()["fields"]["file"][0]
        assert upload(client, "b.pdf", b"%PDF-1.4").status_code == 400

    def test_too_many_rows(self, auth_client, shop_admin, monkeypatch):
        monkeypatch.setattr(services, "IMPORT_MAX_ROWS", 2)
        content = b"kod,olsa,bonus\nA,1,1\nB,1,1\nC,1,1\n"
        response = upload(auth_client(shop_admin), "b.csv", content)
        assert response.status_code == 400

    def test_file_too_big(self, auth_client, shop_admin, monkeypatch):
        monkeypatch.setattr(services, "IMPORT_MAX_BYTES", 10)
        response = upload(auth_client(shop_admin), "b.csv", b"kod,olsa,bonus\nA,1,1\n")
        assert response.status_code == 400
