from datetime import timedelta
from decimal import Decimal
from unittest import mock

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.audit.models import AuditLog
from apps.shops.models import Shop, SubscriptionPayment
from apps.shops.tests.factories import ShopFactory

pytestmark = pytest.mark.django_db

BASE = "/api/v1/admin/shops/"
PAYMENTS = "/api/v1/admin/subscription-payments/"


def payload(**overrides):
    data = {
        "name": "Baraka Savdo",
        "slug": "baraka-savdo",
        "username": "baraka_admin",
        "full_name": "Aziz Karimov",
        "phone": "90 123 45 67",
        "region": "samarkand",
        "address": "Samarqand, Registon ko'chasi 1",
        "latitude": "39.654722",
        "longitude": "66.975833",
    }
    data.update(overrides)
    return data


@pytest.fixture
def admin_client(auth_client, super_admin):
    return auth_client(super_admin)


@pytest.fixture
def admin_client_at(auth_client, super_admin):
    """Client whose JWT is issued inside a time_machine block (a token "issued in the future" is rejected)."""
    return lambda: auth_client(super_admin)


def make_shop_with_admin(**shop_kwargs):
    shop = ShopFactory(**shop_kwargs)
    UserFactory(shop=shop)
    return shop


class TestPermissions:
    @pytest.mark.parametrize(
        ("method", "url"),
        [
            ("get", BASE),
            ("post", BASE),
            ("get", f"{BASE}map/"),
            ("get", PAYMENTS),
        ],
    )
    def test_non_super_admins_are_forbidden(self, auth_client, shop_admin, agent, method, url):
        for user in (shop_admin, agent):
            response = getattr(auth_client(user), method)(url, {}, format="json")
            assert response.status_code == 403
            assert response.json()["code"] == "permission_denied"

    def test_shop_admin_cannot_act_on_shops(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        for action in ("reset-password", "toggle-active", "subscription"):
            assert client.post(f"{BASE}{shop_admin.shop_id}/{action}/", {}, format="json").status_code == 403

    def test_unauthenticated(self, api_client):
        assert api_client.get(BASE).status_code == 401

    def test_super_admin_with_pending_password_change(self, auth_client, super_admin):
        super_admin.must_change_password = True
        super_admin.save()
        assert auth_client(super_admin).get(BASE).json()["code"] == "password_change_required"


class TestCreate:
    def test_creates_shop_admin_trial_and_audit(self, admin_client_at, super_admin):
        with time_machine.travel("2026-11-09 09:00:00+05:00", tick=False):
            response = admin_client_at().post(BASE, payload(), format="json")
        assert response.status_code == 201
        body = response.json()
        temp = body["temp_password"]
        assert len(temp) == 12

        shop = Shop.objects.get(slug="baraka-savdo")
        assert body["shop"]["id"] == str(shop.id)
        assert body["shop"]["phone"] == "+998901234567"
        assert body["shop"]["latitude"] == "39.654722"
        assert body["shop"]["region_display"] == "Samarqand viloyati"
        assert body["shop"]["admin"]["username"] == "baraka_admin"
        assert body["shop"]["admin"]["must_change_password"] is True
        assert shop.plan_expires_at.isoformat() == "2026-11-23T04:00:00+00:00"

        admin = User.objects.get(username="baraka_admin")
        assert admin.role == "SHOP_ADMIN" and admin.shop_id == shop.id
        assert admin.must_change_password is True
        assert admin.check_password(temp)
        assert temp not in admin.password  # stored hashed

        trial = SubscriptionPayment.objects.get(shop=shop)
        assert trial.plan == "trial" and trial.amount == Decimal("0.00")
        log = AuditLog.objects.get(action="shop.created")
        assert log.user_id == super_admin.id and log.shop_id == shop.id
        assert temp not in str(log.new)

    def test_new_admin_must_change_password(self, admin_client, api_client):
        temp = admin_client.post(BASE, payload(), format="json").json()["temp_password"]
        login = api_client.post(
            "/api/v1/auth/login/", {"username": "baraka_admin", "password": temp}, format="json"
        )
        assert login.status_code == 200
        assert login.json()["user"]["must_change_password"] is True
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        assert api_client.get("/api/v1/auth/me/").status_code == 200

    @pytest.mark.parametrize(
        ("overrides", "field"),
        [
            ({"slug": "Bad Slug"}, "slug"),
            ({"slug": "ab"}, "slug"),
            ({"slug": "-abc"}, "slug"),
            ({"username": "a b"}, "username"),
            ({"username": "ab"}, "username"),
            ({"phone": "12345"}, "phone"),
            ({"region": "mars"}, "region"),
            ({"latitude": "91"}, "latitude"),
            ({"longitude": None}, "longitude"),
            ({"name": ""}, "name"),
        ],
    )
    def test_validation(self, admin_client, overrides, field):
        response = admin_client.post(BASE, payload(**overrides), format="json")
        assert response.status_code == 400
        assert field in response.json()["fields"]
        assert not Shop.objects.exists()

    def test_duplicate_slug_and_username(self, admin_client, shop_admin):
        ShopFactory(slug="taken-slug")
        response = admin_client.post(
            BASE, payload(slug="taken-slug", username=shop_admin.username.upper()), format="json"
        )
        assert response.status_code == 400
        assert {"slug", "username"} <= set(response.json()["fields"])

    def test_atomic_rollback(self, admin_client):
        with mock.patch("apps.shops.services.SubscriptionPayment.objects.create", side_effect=RuntimeError):
            response = admin_client.post(BASE, payload(), format="json")
        assert response.status_code == 500
        assert response.json() == {"code": "server_error", "detail": "Serverda xatolik yuz berdi."}
        assert not Shop.objects.exists()
        assert not User.objects.filter(username="baraka_admin").exists()

    def test_minimal_payload(self, admin_client):
        response = admin_client.post(
            BASE, {"name": "Mini", "slug": "mini", "username": "mini_admin"}, format="json"
        )
        assert response.status_code == 201
        assert response.json()["shop"]["latitude"] is None


class TestList:
    def test_search_filter_order(self, admin_client):
        a = make_shop_with_admin(name="Alfa", slug="alfa", region="andijan")
        b = make_shop_with_admin(name="Beta", slug="beta", region="bukhara", is_active=False)
        c = make_shop_with_admin(name="Gamma", slug="gamma", region="andijan", plan_expires_at=None)
        admin_username = User.objects.get(shop=b).username

        def ids(query):
            return [row["id"] for row in admin_client.get(BASE + query).json()["results"]]

        assert ids("?search=alf") == [str(a.id)]
        assert ids(f"?search={admin_username}") == [str(b.id)]
        assert ids("?is_active=false") == [str(b.id)]
        assert set(ids("?region=andijan")) == {str(a.id), str(c.id)}
        assert ids("?subscription=unlimited") == [str(c.id)]
        assert ids("?ordering=name") == [str(a.id), str(b.id), str(c.id)]
        assert ids("?ordering=-name") == [str(c.id), str(b.id), str(a.id)]

    def test_subscription_filter(self, admin_client):
        now = timezone.now()
        expired = ShopFactory(plan_expires_at=now - timedelta(days=1))
        expiring = ShopFactory(plan_expires_at=now + timedelta(days=3))
        active = ShopFactory(plan_expires_at=now + timedelta(days=60))

        def ids(value):
            return {row["id"] for row in admin_client.get(f"{BASE}?subscription={value}").json()["results"]}

        assert ids("expired") == {str(expired.id)}
        assert ids("expiring") == {str(expiring.id)}
        assert ids("active") == {str(active.id)}
        row = next(r for r in admin_client.get(BASE).json()["results"] if r["id"] == str(expiring.id))
        assert row["subscription_status"] == "expiring"
        assert row["days_left"] == 3

    def test_no_n_plus_one(self, admin_client):
        for _ in range(3):
            make_shop_with_admin()
        with CaptureQueriesContext(connection) as small:
            admin_client.get(BASE)
        for _ in range(12):
            make_shop_with_admin()
        with CaptureQueriesContext(connection) as large:
            response = admin_client.get(BASE)
        assert response.json()["count"] == 15
        assert len(large) == len(small)

    def test_retrieve_unknown_is_404(self, admin_client):
        response = admin_client.get(f"{BASE}00000000-0000-7000-8000-000000000000/")
        assert response.status_code == 404


class TestUpdate:
    def test_patch_fields_and_audit(self, admin_client):
        shop = make_shop_with_admin(name="Eski", slug="eski")
        response = admin_client.patch(
            f"{BASE}{shop.id}/", {"name": "Yangi", "phone": "+998 91 000 00 00"}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Yangi"
        assert response.json()["phone"] == "+998910000000"
        log = AuditLog.objects.get(action="shop.updated")
        assert log.old["name"] == "Eski" and log.new["name"] == "Yangi"

    def test_slug_is_immutable(self, admin_client):
        shop = make_shop_with_admin(slug="fixed")
        assert admin_client.patch(f"{BASE}{shop.id}/", {"slug": "fixed"}, format="json").status_code == 200
        response = admin_client.patch(f"{BASE}{shop.id}/", {"slug": "other"}, format="json")
        assert response.status_code == 400
        assert "slug" in response.json()["fields"]
        shop.refresh_from_db()
        assert shop.slug == "fixed"

    def test_no_put_no_delete(self, admin_client):
        shop = make_shop_with_admin()
        assert admin_client.put(f"{BASE}{shop.id}/", payload(), format="json").status_code == 405
        assert admin_client.delete(f"{BASE}{shop.id}/").status_code == 405
        assert Shop.objects.filter(pk=shop.pk).exists()

    def test_noop_patch_writes_no_audit(self, admin_client):
        shop = make_shop_with_admin(name="Same")
        admin_client.patch(f"{BASE}{shop.id}/", {"name": "Same"}, format="json")
        assert not AuditLog.objects.filter(action="shop.updated").exists()


class TestResetPassword:
    def test_issues_new_temp_and_revokes_sessions(self, admin_client, auth_client, shop_admin):
        old_client = auth_client(shop_admin)
        response = admin_client.post(f"{BASE}{shop_admin.shop_id}/reset-password/")
        assert response.status_code == 200
        temp = response.json()["temp_password"]
        shop_admin.refresh_from_db()
        assert shop_admin.check_password(temp)
        assert shop_admin.must_change_password is True
        assert old_client.get("/api/v1/auth/me/").status_code == 401
        assert AuditLog.objects.filter(action="auth.password_reset", object_id=str(shop_admin.id)).exists()

    def test_shop_without_admin_is_404(self, admin_client):
        shop = ShopFactory()
        assert admin_client.post(f"{BASE}{shop.id}/reset-password/").status_code == 404


class TestToggleActive:
    def test_block_and_unblock(self, admin_client, auth_client, shop_admin):
        client = auth_client(shop_admin)
        url = f"{BASE}{shop_admin.shop_id}/toggle-active/"

        assert admin_client.post(url).json() == {"is_active": False}
        assert client.get("/api/v1/admin/shops/").status_code == 403
        assert client.get("/api/v1/auth/me/").json()["shop_is_active"] is False

        assert admin_client.post(url).json() == {"is_active": True}
        assert list(AuditLog.objects.order_by("created_at").values_list("action", flat=True)) == [
            "shop.blocked",
            "shop.unblocked",
        ]


class TestSubscription:
    def url(self, shop):
        return f"{BASE}{shop.id}/subscription/"

    def test_extends_from_now_when_expired(self, admin_client_at):
        with time_machine.travel("2026-11-09 12:00:00+05:00", tick=False):
            admin_client = admin_client_at()
            shop = ShopFactory(plan_expires_at=timezone.now() - timedelta(days=10))
            response = admin_client.post(self.url(shop), {"period": "1m", "amount": "150000"}, format="json")
        assert response.status_code == 200
        assert response.json()["plan_expires_at"] == "2026-12-09T12:00:00+05:00"
        payment = SubscriptionPayment.objects.get(shop=shop)
        assert payment.amount == Decimal("150000.00") and payment.plan == "1m"

    def test_extends_from_current_end_when_active(self, admin_client_at):
        with time_machine.travel("2026-11-09 12:00:00+05:00", tick=False):
            admin_client = admin_client_at()
            shop = ShopFactory(plan_expires_at=timezone.now() + timedelta(days=5))
            response = admin_client.post(self.url(shop), {"period": "3m"}, format="json")
        assert response.json()["plan_expires_at"] == "2027-02-14T12:00:00+05:00"

    def test_one_year_and_unlimited(self, admin_client_at):
        with time_machine.travel("2026-11-09 12:00:00+05:00", tick=False):
            admin_client = admin_client_at()
            shop = ShopFactory(plan_expires_at=timezone.now())
            assert (
                admin_client.post(self.url(shop), {"period": "1y"}, format="json").json()["plan_expires_at"]
                == "2027-11-09T12:00:00+05:00"
            )
            body = admin_client.post(self.url(shop), {"period": "unlimited"}, format="json").json()
        assert body["plan_expires_at"] is None
        assert body["subscription_status"] == "unlimited"

    @pytest.mark.parametrize(
        "data", [{"period": "trial"}, {"period": "2w"}, {"period": "1m", "amount": "-1"}]
    )
    def test_validation(self, admin_client, data):
        shop = ShopFactory()
        response = admin_client.post(self.url(shop), data, format="json")
        assert response.status_code == 400

    def test_expired_admin_becomes_writable_again(self, admin_client, auth_client, shop_admin):
        shop_admin.shop.plan_expires_at = timezone.now() - timedelta(days=1)
        shop_admin.shop.save()
        client = auth_client(shop_admin)
        assert client.get("/api/v1/auth/me/").json()["subscription_read_only"] is True
        admin_client.post(self.url(shop_admin.shop), {"period": "1m"}, format="json")
        assert client.get("/api/v1/auth/me/").json()["subscription_read_only"] is False

    def test_audit(self, admin_client):
        shop = ShopFactory()
        admin_client.post(self.url(shop), {"period": "1m", "amount": "100000.50"}, format="json")
        log = AuditLog.objects.get(action="shop.subscription_extended")
        assert log.new["amount"] == "100000.50"


class TestMap:
    def test_only_shops_with_coordinates_and_cache_invalidation(
        self, admin_client, django_capture_on_commit_callbacks
    ):
        with_coords = ShopFactory(latitude=Decimal("41.311081"), longitude=Decimal("69.240562"))
        ShopFactory()
        first = admin_client.get(f"{BASE}map/").json()
        assert first == [
            {
                "id": str(with_coords.id),
                "name": with_coords.name,
                "latitude": "41.311081",
                "longitude": "69.240562",
                "region": "tashkent_city",
                "is_active": True,
            }
        ]
        with django_capture_on_commit_callbacks(execute=True):
            admin_client.post(BASE, payload(), format="json")
        assert len(admin_client.get(f"{BASE}map/").json()) == 2


class TestPayments:
    def test_list_filters_and_money_strings(self, admin_client, admin_client_at):
        shop = ShopFactory()
        other = ShopFactory()
        with time_machine.travel("2026-10-01 10:00:00+05:00", tick=False):
            admin_client_at().post(
                f"{BASE}{shop.id}/subscription/", {"period": "1m", "amount": "50000"}, format="json"
            )
        with time_machine.travel("2026-11-05 10:00:00+05:00", tick=False):
            admin_client_at().post(
                f"{BASE}{other.id}/subscription/", {"period": "1m", "amount": "70000"}, format="json"
            )

        rows = admin_client.get(PAYMENTS).json()["results"]
        assert [r["amount"] for r in rows] == ["70000.00", "50000.00"]
        assert rows[0]["shop_name"] == other.name

        assert len(admin_client.get(f"{PAYMENTS}?shop={shop.id}").json()["results"]) == 1
        november = admin_client.get(f"{PAYMENTS}?date_from=2026-11-01&date_to=2026-11-30").json()["results"]
        assert [r["amount"] for r in november] == ["70000.00"]
