from decimal import Decimal

import pytest

from apps.audit.models import AuditLog
from apps.shops.models import Shop

pytestmark = pytest.mark.django_db

ME = "/api/v1/auth/me/"
SETTINGS = "/api/v1/shop/settings/"


class TestProfile:
    def test_language_and_name(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        assert client.get(ME).json()["language"] == "uz"
        response = client.patch(ME, {"language": "ru", "full_name": "  Aziz   Karimov "}, format="json")
        assert response.status_code == 200
        assert response.json()["language"] == "ru"
        assert response.json()["full_name"] == "Aziz Karimov"
        assert AuditLog.objects.filter(action="auth.profile_updated").exists()

    def test_invalid_language(self, auth_client, shop_admin):
        response = auth_client(shop_admin).patch(ME, {"language": "de"}, format="json")
        assert response.status_code == 400
        assert "language" in response.json()["fields"]

    def test_role_and_shop_cannot_be_changed(self, auth_client, shop_admin, other_shop):
        response = auth_client(shop_admin).patch(
            ME, {"role": "SUPER_ADMIN", "shop_id": str(other_shop.id), "username": "x"}, format="json"
        )
        assert response.status_code == 200
        shop_admin.refresh_from_db()
        assert shop_admin.role == "SHOP_ADMIN" and shop_admin.shop_id != other_shop.id
        assert shop_admin.username != "x"

    def test_super_admin_can_set_language(self, auth_client, super_admin):
        assert (
            auth_client(super_admin).patch(ME, {"language": "en"}, format="json").json()["language"] == "en"
        )


class TestShopSettings:
    def test_get_own_shop(self, auth_client, shop_admin):
        body = auth_client(shop_admin).get(SETTINGS).json()
        assert body["id"] == str(shop_admin.shop_id)
        assert body["slug"] == shop_admin.shop.slug

    def test_patch_location_and_contacts(self, auth_client, shop_admin):
        response = auth_client(shop_admin).patch(
            SETTINGS,
            {
                "latitude": "41.311081",
                "longitude": "69.240562",
                "phone": "90 111 22 33",
                "address": "Chilonzor",
            },
            format="json",
        )
        assert response.status_code == 200
        shop = Shop.objects.get(pk=shop_admin.shop_id)
        assert shop.latitude == Decimal("41.311081") and shop.longitude == Decimal("69.240562")
        assert shop.phone == "+998901112233"
        assert AuditLog.objects.filter(action="shop.updated", shop_id=shop.id).exists()

    def test_name_and_slug_are_not_editable(self, auth_client, shop_admin):
        shop = shop_admin.shop
        auth_client(shop_admin).patch(SETTINGS, {"name": "Boshqa", "slug": "boshqa"}, format="json")
        shop.refresh_from_db()
        assert shop.name != "Boshqa" and shop.slug != "boshqa"

    def test_coordinates_must_come_in_pairs(self, auth_client, shop_admin):
        response = auth_client(shop_admin).patch(SETTINGS, {"latitude": "41.3"}, format="json")
        assert response.status_code == 400

    def test_agent_reads_but_cannot_edit(self, auth_client, agent):
        client = auth_client(agent)
        assert client.get(SETTINGS).status_code == 200
        assert client.patch(SETTINGS, {"phone": "901112233"}, format="json").status_code == 403

    def test_super_admin_has_no_shop_settings(self, auth_client, super_admin):
        assert auth_client(super_admin).get(SETTINGS).status_code == 403
