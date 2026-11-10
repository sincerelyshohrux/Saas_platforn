import io
from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.audit.models import AuditLog
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db

BASE = "/api/v1/products/"


def png_bytes(size=(1200, 800), *, with_exif=False) -> bytes:
    image = Image.new("RGB", size, (200, 30, 30))
    buffer = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "SecretCamera"  # Make
        image.save(buffer, format="JPEG", exif=exif)
    else:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


class TestCreateUpdate:
    def test_create_and_money_strings(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            BASE,
            {"code": " A1 ", "name": "Daftar  48", "price": "12500", "cost_price": "9000.5", "unit": "dona"},
            format="json",
        )
        assert response.status_code == 201
        body = response.json()
        assert body["code"] == "A1"
        assert body["name"] == "Daftar 48"
        assert body["price"] == "12500.00"
        assert body["cost_price"] == "9000.50"
        assert body["stock"] == "0.000"
        assert AuditLog.objects.filter(action="product.created").exists()

    def test_stock_cannot_be_set_through_api(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            BASE, {"code": "A1", "name": "X", "price": "1", "stock": "999"}, format="json"
        )
        assert response.json()["stock"] == "0.000"

    def test_duplicate_code_in_same_shop(self, auth_client, shop_admin, other_shop):
        ProductFactory(shop=other_shop, code="A1")
        client = auth_client(shop_admin)
        assert client.post(BASE, {"code": "A1", "name": "X", "price": "1"}, format="json").status_code == 201
        response = client.post(BASE, {"code": "A1", "name": "Y", "price": "1"}, format="json")
        assert response.status_code == 400
        assert "code" in response.json()["fields"]

    @pytest.mark.parametrize(
        "payload", [{"price": "-1"}, {"price": "1.234"}, {"unit": "bochka"}, {"name": "  "}]
    )
    def test_validation(self, auth_client, shop_admin, payload):
        data = {"code": "A1", "name": "X", "price": "1", **payload}
        assert auth_client(shop_admin).post(BASE, data, format="json").status_code == 400

    def test_price_change_is_audited(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, price=Decimal("100.00"))
        response = auth_client(shop_admin).patch(f"{BASE}{product.id}/", {"price": "120"}, format="json")
        assert response.status_code == 200
        log = AuditLog.objects.get(action="product.price_changed")
        assert log.old == {"price": "100.00"} and log.new == {"price": "120.00"}

    def test_unit_change_blocked_for_fractional_stock(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, unit="kg")
        Product.objects.filter(pk=product.pk).update(stock=Decimal("2.5"))
        response = auth_client(shop_admin).patch(f"{BASE}{product.id}/", {"unit": "dona"}, format="json")
        assert response.status_code == 400
        assert "unit" in response.json()["fields"]

    def test_min_stock_whole_for_pieces(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop, unit="dona")
        response = auth_client(shop_admin).patch(f"{BASE}{product.id}/", {"min_stock": "2.5"}, format="json")
        assert response.status_code == 400

    def test_delete_deactivates(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        assert client.delete(f"{BASE}{product.id}/").status_code == 204
        product.refresh_from_db()
        assert product.is_active is False
        assert client.patch(f"{BASE}{product.id}/", {"is_active": True}, format="json").json()["is_active"]

    def test_put_not_allowed(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        assert auth_client(shop_admin).put(f"{BASE}{product.id}/", {}, format="json").status_code == 405


class TestListAndTenancy:
    def test_list_only_own_shop_and_404_for_foreign(self, auth_client, shop_admin, other_shop):
        mine = ProductFactory(shop=shop_admin.shop)
        foreign = ProductFactory(shop=other_shop)
        client = auth_client(shop_admin)
        ids = [row["id"] for row in client.get(BASE).json()["results"]]
        assert ids == [str(mine.id)]
        assert client.get(f"{BASE}{foreign.id}/").status_code == 404
        assert client.patch(f"{BASE}{foreign.id}/", {"price": "1"}, format="json").status_code == 404
        assert client.delete(f"{BASE}{foreign.id}/").status_code == 404

    def test_filters_search_ordering(self, auth_client, shop_admin):
        shop = shop_admin.shop
        a = ProductFactory(shop=shop, code="B2", name="Ruchka")
        b = ProductFactory(shop=shop, code="A1", name="Daftar", min_stock=Decimal("5"))
        c = ProductFactory(shop=shop, code="C3", name="Qalam", is_active=False)
        Product.objects.filter(pk=a.pk).update(stock=Decimal("10"))
        Product.objects.filter(pk=b.pk).update(stock=Decimal("3"))
        client = auth_client(shop_admin)

        def codes(query):
            return [row["code"] for row in client.get(BASE + query).json()["results"]]

        assert codes("") == ["A1", "B2", "C3"]
        assert codes("?search=daf") == ["A1"]
        assert codes("?in_stock=true") == ["A1", "B2"]
        assert codes("?in_stock=false") == ["C3"]
        assert codes("?low_stock=true") == ["A1"]
        assert codes("?is_active=false") == [c.code]
        assert codes("?ordering=-stock") == ["B2", "A1", "C3"]

    def test_search_endpoint_ranking(self, auth_client, shop_admin):
        shop = shop_admin.shop
        ProductFactory(shop=shop, code="X10", name="Daftar 10")
        ProductFactory(shop=shop, code="10", name="Ruchka")
        ProductFactory(shop=shop, code="100", name="Qalam")
        ProductFactory(shop=shop, code="Z", name="Sumka 10 litr")
        ProductFactory(shop=shop, code="101", name="Nofaol", is_active=False)
        rows = auth_client(shop_admin).get(f"{BASE}search/?q=10").json()
        assert [r["code"] for r in rows] == ["10", "100", "X10", "Z"]
        assert set(rows[0]) == {"id", "code", "name", "unit", "stock", "price"}

    def test_search_limit_and_empty(self, auth_client, shop_admin):
        for _ in range(15):
            ProductFactory(shop=shop_admin.shop, name="Daftar")
        client = auth_client(shop_admin)
        assert len(client.get(f"{BASE}search/?q=daftar").json()) == 10
        assert client.get(f"{BASE}search/?q=").json() == []

    def test_stats(self, auth_client, shop_admin):
        shop = shop_admin.shop
        a = ProductFactory(shop=shop, cost_price=Decimal("1000.00"), min_stock=Decimal("5"))
        b = ProductFactory(shop=shop, cost_price=Decimal("2500.50"))
        ProductFactory(shop=shop)
        Product.objects.filter(pk=a.pk).update(stock=Decimal("4"))
        Product.objects.filter(pk=b.pk).update(stock=Decimal("2"))
        body = auth_client(shop_admin).get(f"{BASE}stats/").json()
        assert body == {
            "active_count": 3,
            "units_in_stock": "6.000",
            "stock_value_at_cost": "9001.00",
            "out_of_stock_count": 1,
            "low_stock_count": 1,
        }

    def test_no_n_plus_one(self, auth_client, shop_admin, django_assert_max_num_queries):
        for _ in range(30):
            ProductFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)  # issuing the token writes OutstandingToken: keep it outside
        with django_assert_max_num_queries(3):  # auth (user+shop) + count + page
            client.get(BASE)


class TestAgentAccess:
    def test_read_only_active_without_cost(self, auth_client, agent):
        active = ProductFactory(shop=agent.shop)
        ProductFactory(shop=agent.shop, is_active=False)
        client = auth_client(agent)
        rows = client.get(BASE).json()["results"]
        assert [r["id"] for r in rows] == [str(active.id)]
        assert "cost_price" not in rows[0]
        assert client.post(BASE, {"code": "N", "name": "N", "price": "1"}, format="json").status_code == 403
        assert client.patch(f"{BASE}{active.id}/", {"price": "1"}, format="json").status_code == 403
        assert client.delete(f"{BASE}{active.id}/").status_code == 403
        assert client.get(f"{BASE}stats/").status_code == 403
        assert client.get(f"{BASE}search/?q=P").status_code == 200


class TestImages:
    def url(self, product):
        return f"{BASE}{product.id}/image/"

    def test_upload_resizes_to_webp_and_strips_exif(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        upload = SimpleUploadedFile(
            "photo.jpg", png_bytes((3000, 2000), with_exif=True), content_type="image/jpeg"
        )
        response = auth_client(shop_admin).post(self.url(product), {"image": upload}, format="multipart")
        assert response.status_code == 200
        product.refresh_from_db()
        with default_storage.open(product.image) as handle:
            big = Image.open(handle)
            big.load()
        with default_storage.open(product.thumbnail) as handle:
            thumb = Image.open(handle)
            thumb.load()
        assert big.format == "WEBP" and max(big.size) == 768
        assert max(thumb.size) == 256
        assert not big.getexif()
        assert response.json()["thumbnail_url"].endswith(".webp")

    def test_replace_deletes_old_files_and_delete_endpoint(self, auth_client, shop_admin):
        product = ProductFactory(shop=shop_admin.shop)
        client = auth_client(shop_admin)
        client.post(
            self.url(product), {"image": SimpleUploadedFile("a.png", png_bytes())}, format="multipart"
        )
        product.refresh_from_db()
        old = product.image
        client.post(
            self.url(product), {"image": SimpleUploadedFile("b.png", png_bytes())}, format="multipart"
        )
        assert not default_storage.exists(old)
        product.refresh_from_db()
        current = product.image
        assert client.delete(self.url(product)).json()["image_url"] is None
        assert not default_storage.exists(current)

    @pytest.mark.parametrize(
        ("name", "content"),
        [("x.png", b"not an image"), ("x.gif", b"GIF89a" + b"\x00" * 50)],
    )
    def test_invalid_images(self, auth_client, shop_admin, name, content):
        product = ProductFactory(shop=shop_admin.shop)
        response = auth_client(shop_admin).post(
            self.url(product), {"image": SimpleUploadedFile(name, content)}, format="multipart"
        )
        assert response.status_code == 400
        assert "image" in response.json()["fields"]

    def test_too_large_dimensions(self, auth_client, shop_admin, settings):
        settings.IMAGE_MAX_SIDE = 500
        product = ProductFactory(shop=shop_admin.shop)
        response = auth_client(shop_admin).post(
            self.url(product),
            {"image": SimpleUploadedFile("x.png", png_bytes((800, 600)))},
            format="multipart",
        )
        assert response.status_code == 400

    def test_foreign_product_image_is_404(self, auth_client, shop_admin, other_shop):
        product = ProductFactory(shop=other_shop)
        response = auth_client(shop_admin).post(
            self.url(product), {"image": SimpleUploadedFile("x.png", png_bytes())}, format="multipart"
        )
        assert response.status_code == 404
