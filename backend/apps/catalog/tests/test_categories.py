from decimal import Decimal

import pytest

from apps.audit.models import AuditLog
from apps.bonuses.tests.factories import BonusRuleFactory
from apps.catalog.models import Category, Product
from apps.catalog.tests.factories import ProductFactory
from apps.catalog.tests.test_import_api import run_upload, xlsx_bytes  # noqa: F401

pytestmark = pytest.mark.django_db

CATEGORIES = "/api/v1/categories/"
PRODUCTS = "/api/v1/products/"


def make(shop, name):
    return Category.objects.create(shop=shop, name=name)


class TestCategoriesApi:
    def test_create_list_rename_delete(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        created = client.post(CATEGORIES, {"name": "  Sovun  "})
        assert created.status_code == 201 and created.json()["name"] == "Sovun"
        duplicate = client.post(CATEGORIES, {"name": "SOVUN"})
        assert duplicate.status_code == 400 and "name" in duplicate.json()["fields"]
        category_id = created.json()["id"]
        ProductFactory(shop=shop_admin.shop, category_id=category_id)
        rows = client.get(CATEGORIES).json()
        assert rows == [
            {"id": category_id, "name": "Sovun", "products_count": 1, "created_at": rows[0]["created_at"]}
        ]
        assert client.patch(f"{CATEGORIES}{category_id}/", {"name": "Sovunlar"}).json()["name"] == "Sovunlar"
        assert client.delete(f"{CATEGORIES}{category_id}/").status_code == 204
        assert Product.objects.get(shop=shop_admin.shop).category_id is None
        actions = set(AuditLog.objects.values_list("action", flat=True))
        assert {"category.created", "category.renamed", "category.deleted"} <= actions

    def test_delete_refused_when_used_by_bonus_rule(self, auth_client, shop_admin):
        category = make(shop_admin.shop, "Daftar")
        BonusRuleFactory(shop=shop_admin.shop, category=category, is_archived=True, is_active=False)
        response = auth_client(shop_admin).delete(f"{CATEGORIES}{category.id}/")
        assert response.status_code == 400 and response.json()["code"] == "category_has_bonus_rules"

    def test_roles_and_isolation(self, auth_client, shop_admin, agent, other_shop_admin):
        category = make(shop_admin.shop, "Choy")
        agent_client = auth_client(agent)
        assert agent_client.get(CATEGORIES).status_code == 200
        assert agent_client.post(CATEGORIES, {"name": "X"}).status_code == 403
        other = auth_client(other_shop_admin)
        assert other.get(CATEGORIES).json() == []
        assert other.patch(f"{CATEGORIES}{category.id}/", {"name": "Y"}).status_code == 404


class TestProductCategory:
    def test_create_filter_and_bulk_assign(self, auth_client, shop_admin, other_shop):
        client = auth_client(shop_admin)
        soap = make(shop_admin.shop, "Sovun")
        response = client.post(
            PRODUCTS, {"code": "S1", "name": "Ariel", "price": "10000", "category_id": str(soap.id)}
        )
        assert response.status_code == 201 and response.json()["category"] == {
            "id": str(soap.id),
            "name": "Sovun",
        }
        loose = [ProductFactory(shop=shop_admin.shop) for _ in range(3)]
        assert client.get(PRODUCTS, {"category": str(soap.id)}).json()["count"] == 1
        assert client.get(PRODUCTS, {"category": "none"}).json()["count"] == 3
        assert client.get(PRODUCTS, {"category": "bad"}).json()["count"] == 0

        response = client.post(
            f"{PRODUCTS}bulk-category/",
            {"product_ids": [str(p.id) for p in loose[:2]], "category_id": str(soap.id)},
        )
        assert response.json() == {"updated": 2}
        assert client.get(PRODUCTS, {"category": str(soap.id)}).json()["count"] == 3
        response = client.post(
            f"{PRODUCTS}bulk-category/", {"product_ids": [str(loose[0].id)], "category_id": None}
        )
        assert response.json() == {"updated": 1}

        foreign = make(other_shop, "Begona")
        assert (
            client.post(
                PRODUCTS, {"code": "S2", "name": "X", "price": "1", "category_id": str(foreign.id)}
            ).status_code
            == 404
        )
        foreign_product = ProductFactory(shop=other_shop)
        response = client.post(
            f"{PRODUCTS}bulk-category/",
            {"product_ids": [str(foreign_product.id)], "category_id": str(soap.id)},
        )
        assert response.json() == {"updated": 0}

    def test_patch_category_is_audited(self, auth_client, shop_admin):
        soap = make(shop_admin.shop, "Sovun")
        product = ProductFactory(shop=shop_admin.shop)
        auth_client(shop_admin).patch(f"{PRODUCTS}{product.id}/", {"category_id": str(soap.id)})
        log = AuditLog.objects.get(action="product.updated")
        assert log.new == {"category_id": str(soap.id)}


def test_import_creates_and_reuses_categories(run_upload, shop_admin):  # noqa: F811
    make(shop_admin.shop, "Sovun")
    content = xlsx_bytes(
        [
            ("Kod", "Nomi", "Narx", "Kategoriya"),
            ("A1", "Ariel", "10000", "sovun"),
            ("A2", "Tide", "9000", "Sovun"),
            ("B1", "Daftar 48", "3000", "Daftar"),
            ("C1", "Ruchka", "1500", ""),
        ]
    )
    job = run_upload("narx.xlsx", content)
    assert job["status"] == "done" and job["created"] == 4
    products = {p.code: p for p in Product.objects.filter(shop=shop_admin.shop).select_related("category")}
    assert products["A1"].category.name == products["A2"].category.name == "Sovun"
    assert products["B1"].category.name == "Daftar"
    assert products["C1"].category is None
    assert Category.objects.filter(shop=shop_admin.shop).count() == 2
    assert products["A1"].price == Decimal("10000.00")


class TestNameAndCodeCharacters:
    @pytest.mark.parametrize(
        "name",
        [
            "Daftar 48 varaq",
            "Sovun_Ariel-3",
            "Oʻzbek gʻalla",
            "Choy 1.5 kg (qora)",
            "Ruchka №5, 50%",
            "Тетрадь 12",
        ],
    )
    def test_allowed_names(self, auth_client, shop_admin, name):
        response = auth_client(shop_admin).post(PRODUCTS, {"code": "A-1_x", "name": name, "price": "100"})
        assert response.status_code == 201, response.json()

    @pytest.mark.parametrize("name", ["Daftar <b>", "Sovun 😀", "Choy; DROP", "a{b}"])
    def test_rejected_names(self, auth_client, shop_admin, name):
        response = auth_client(shop_admin).post(PRODUCTS, {"code": "A1", "name": name, "price": "100"})
        assert response.status_code == 400 and "name" in response.json()["fields"]

    @pytest.mark.parametrize("code", ["A 1", "A#1", "kod!"])
    def test_rejected_codes(self, auth_client, shop_admin, code):
        response = auth_client(shop_admin).post(PRODUCTS, {"code": code, "name": "X", "price": "100"})
        assert response.status_code == 400 and "code" in response.json()["fields"]


def test_import_lists_rows_that_were_not_added(run_upload, shop_admin):  # noqa: F811
    content = xlsx_bytes(
        [
            ("Kod", "Nomi", "Narx"),
            ("A1", "Daftar", "12500.50"),
            ("A2", "Ruchka", None),
            ("A3", None, "1000"),
            ("A4", "Sovun 😀", "1000"),
            ("A 5", "Choy", "1000"),
            ("A6", "Qalam", "0"),
        ]
    )
    job = run_upload("narx.xlsx", content)
    assert job["created"] == 1 and job["skipped"] == 5
    reasons = {row["code"]: row["reason"] for row in job["skipped_rows"]}
    assert reasons["A2"] == "Narx kiritilmagan"
    assert reasons["A3"] == "Nomi kiritilmagan"
    assert "ruxsat etilmagan" in reasons["A4"]
    assert "Kodda" in reasons["A 5"]
    assert "0 dan katta" in reasons["A6"]
    assert Product.objects.get(code="A1").price == Decimal("12500.50")
    assert not Product.objects.filter(code__in=["A2", "A3", "A4", "A6"]).exists()
