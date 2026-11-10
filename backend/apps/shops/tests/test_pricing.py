from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.shops import pricing
from apps.shops.models import PlatformPricing, SubscriptionPayment
from apps.shops.tests.factories import ShopFactory

PRICING = "/api/v1/admin/pricing/"
SHOPS = "/api/v1/admin/shops/"
MINE = "/api/v1/shop/subscription/"


def set_prices(monthly="100000", d3="5", d6="10", d1y="20"):
    PlatformPricing.objects.update_or_create(
        pk=1,
        defaults={
            "monthly_price": D(monthly),
            "discount_3m": D(d3),
            "discount_6m": D(d6),
            "discount_1y": D(d1y),
        },
    )


class TestQuote:
    def test_quote_math(self):
        offer = pricing.quote(D("100000"), "3m", D("5"))
        assert (offer.list_price, offer.discount_amount, offer.price) == (
            D("300000.00"),
            D("15000.00"),
            D("285000.00"),
        )
        assert offer.monthly_effective == D("95000.00")
        rounded = pricing.quote(D("99999.99"), "1y", D("12.5"))
        assert rounded.list_price == D("1199999.88") and rounded.discount_amount == D("149999.99")
        assert rounded.price == D("1049999.89")
        assert pricing.quote(D("0"), "6m", D("10")).price == D("0.00")


@pytest.mark.django_db
class TestPricingApi:
    def test_get_and_patch(self, auth_client, super_admin):
        client = auth_client(super_admin)
        body = client.get(PRICING).json()
        assert body["monthly_price"] == "0.00" and len(body["quotes"]) == 4
        response = client.patch(PRICING, {"monthly_price": "100000", "discount_3m": "5", "discount_1y": "20"})
        assert response.status_code == 200
        quotes = {q["period"]: q for q in response.json()["quotes"]}
        assert quotes["1m"]["price"] == "100000.00"
        assert quotes["3m"]["price"] == "285000.00" and quotes["3m"]["discount_amount"] == "15000.00"
        assert quotes["6m"]["price"] == "600000.00"
        assert quotes["1y"]["price"] == "960000.00" and quotes["1y"]["monthly_effective"] == "80000.00"
        log = AuditLog.objects.get(action="platform.pricing_updated")
        assert log.new == {"monthly_price": "100000.00", "discount_3m": "5.00", "discount_1y": "20.00"}

    @pytest.mark.parametrize("data", [{"discount_3m": "91"}, {"discount_6m": "-1"}, {"monthly_price": "-5"}])
    def test_validation(self, auth_client, super_admin, data):
        assert auth_client(super_admin).patch(PRICING, data).status_code == 400

    def test_only_super_admin(self, auth_client, shop_admin):
        assert auth_client(shop_admin).get(PRICING).status_code == 403


@pytest.mark.django_db
class TestDiscountedExtension:
    def test_amount_defaults_to_discounted_price_and_is_snapshotted(self, auth_client, super_admin):
        set_prices()
        shop = ShopFactory(plan_expires_at=timezone.now())
        client = auth_client(super_admin)
        assert client.post(f"{SHOPS}{shop.id}/subscription/", {"period": "6m"}).status_code == 200
        payment = SubscriptionPayment.objects.get(shop=shop)
        assert payment.amount == D("540000.00")
        assert payment.list_amount == D("600000.00") and payment.discount_percent == D("10.00")
        # explicit amount wins, price list still recorded; later price changes do not rewrite history
        client.post(f"{SHOPS}{shop.id}/subscription/", {"period": "3m", "amount": "250000"})
        set_prices(monthly="200000")
        latest = SubscriptionPayment.objects.filter(shop=shop).order_by("-paid_at").first()
        assert latest.amount == D("250000.00") and latest.list_amount == D("300000.00")
        payments = client.get("/api/v1/admin/subscription-payments/").json()["results"]
        assert {p["discount_percent"] for p in payments} == {"10.00", "5.00"}

    def test_unlimited_has_no_price_list(self, auth_client, super_admin):
        set_prices()
        shop = ShopFactory()
        auth_client(super_admin).post(
            f"{SHOPS}{shop.id}/subscription/", {"period": "unlimited", "amount": "5000000"}
        )
        payment = SubscriptionPayment.objects.get(shop=shop)
        assert payment.amount == D("5000000.00") and payment.list_amount is None


@pytest.mark.django_db
class TestGiftDays:
    def test_gift_extends_from_end(self, auth_client, super_admin):
        end = timezone.now() + timedelta(days=5)
        shop = ShopFactory(plan_expires_at=end)
        response = auth_client(super_admin).post(
            f"{SHOPS}{shop.id}/gift-days/", {"days": 15, "note": "Aksiya"}
        )
        assert response.status_code == 200
        shop.refresh_from_db()
        assert shop.plan_expires_at == end + timedelta(days=15)
        payment = SubscriptionPayment.objects.get(shop=shop)
        assert (payment.plan, payment.amount, payment.gift_days) == ("gift", D("0.00"), 15)
        assert AuditLog.objects.filter(action="shop.subscription_gift").count() == 1

    def test_gift_for_expired_starts_now_and_unlimited_refused(self, auth_client, super_admin):
        client = auth_client(super_admin)
        expired = ShopFactory(plan_expires_at=timezone.now() - timedelta(days=30))
        client.post(f"{SHOPS}{expired.id}/gift-days/", {"days": 7})
        expired.refresh_from_db()
        assert expired.plan_expires_at > timezone.now() + timedelta(days=6)
        unlimited = ShopFactory(plan_expires_at=None)
        assert client.post(f"{SHOPS}{unlimited.id}/gift-days/", {"days": 7}).status_code == 400
        assert client.post(f"{SHOPS}{expired.id}/gift-days/", {"days": 0}).status_code == 400
        assert client.post(f"{SHOPS}{expired.id}/gift-days/", {"days": 366}).status_code == 400


@pytest.mark.django_db
class TestShopSubscription:
    def test_shop_admin_sees_offers_and_history(self, auth_client, shop_admin, agent, super_admin):
        set_prices()
        auth_client(super_admin).post(f"{SHOPS}{shop_admin.shop_id}/subscription/", {"period": "3m"})
        body = auth_client(shop_admin).get(MINE).json()
        assert body["status"] in ("active", "expiring") and body["days_left"] > 60
        assert [q["period"] for q in body["quotes"]] == ["1m", "3m", "6m", "1y"]
        assert body["payments"][0]["amount"] == "285000.00"
        assert auth_client(agent).get(MINE).status_code == 403

    def test_expired_shop_admin_can_still_read(self, auth_client, shop_admin):
        shop_admin.shop.plan_expires_at = timezone.now() - timedelta(days=1)
        shop_admin.shop.save()
        body = auth_client(shop_admin).get(MINE).json()
        assert body["status"] == "expired" and body["days_left"] == 0
