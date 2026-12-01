import math
import re
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.phone import normalize_phone

from .models import PaymentMethod, PlatformPricing, Region, Shop, SubscriptionPayment, SubscriptionPlan

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,150}$")
EXPIRING_DAYS = 14


def subscription_status(shop: Shop) -> str:
    if shop.plan_expires_at is None:
        return "unlimited"
    now = timezone.now()
    if shop.plan_expires_at <= now:
        return "expired"
    if shop.plan_expires_at <= now + timedelta(days=EXPIRING_DAYS):
        return "expiring"
    return "active"


def days_left(shop: Shop) -> int | None:
    if shop.plan_expires_at is None:
        return None
    seconds = (shop.plan_expires_at - timezone.now()).total_seconds()
    return max(0, math.ceil(seconds / 86400))


class ShopAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "full_name", "must_change_password"]
        read_only_fields = fields


class ShopSerializer(serializers.ModelSerializer):
    region_display = serializers.CharField(source="get_region_display", read_only=True)
    subscription_status = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()
    admin = serializers.SerializerMethodField()

    class Meta:
        model = Shop
        fields = [
            "id",
            "name",
            "slug",
            "phone",
            "region",
            "region_display",
            "address",
            "latitude",
            "longitude",
            "is_active",
            "plan_expires_at",
            "subscription_status",
            "days_left",
            "admin",
            "created_at",
        ]
        read_only_fields = fields

    def get_subscription_status(self, shop: Shop) -> str:
        return subscription_status(shop)

    def get_days_left(self, shop: Shop) -> int | None:
        return days_left(shop)

    def get_admin(self, shop: Shop) -> dict | None:
        admins = getattr(shop, "admins", None)
        if admins is None:  # not prefetched (e.g. right after create)
            admins = list(shop.users.filter(role="SHOP_ADMIN").order_by("created_at")[:1])
        return ShopAdminSerializer(admins[0]).data if admins else None


class _ShopFieldsMixin(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=200)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    region = serializers.ChoiceField(choices=Region.choices, required=False, allow_blank=True)
    address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False, allow_null=True
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False, allow_null=True
    )

    def validate_phone(self, value: str) -> str:
        if not value:
            return ""
        normalized = normalize_phone(value)
        if normalized is None:
            raise serializers.ValidationError("Telefon raqami +998XXXXXXXXX formatida bo'lishi kerak.")
        return normalized

    def validate(self, attrs):
        lat = attrs.get("latitude", getattr(self.instance, "latitude", None))
        lng = attrs.get("longitude", getattr(self.instance, "longitude", None))
        if (lat is None) != (lng is None):
            field = "longitude" if lng is None else "latitude"
            raise serializers.ValidationError({field: ["Kenglik va uzunlik birga kiritilishi kerak."]})
        return attrs


class ShopCreateSerializer(_ShopFieldsMixin):
    slug = serializers.CharField(max_length=40)
    username = serializers.CharField(max_length=150)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_slug(self, value: str) -> str:
        value = value.strip()
        if not SLUG_RE.match(value):
            raise serializers.ValidationError(
                "3–40 belgi: kichik lotin harflari, raqamlar va '-' (boshida va oxirida emas)."
            )
        if Shop.objects.filter(slug=value).exists():
            raise serializers.ValidationError("Bu slug band.")
        return value

    def validate_username(self, value: str) -> str:
        value = value.strip()
        if not USERNAME_RE.match(value):
            raise serializers.ValidationError("3–150 belgi: lotin harflari, raqamlar, '.', '_' yoki '-'.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Bu login band.")
        return value


class ShopUpdateSerializer(_ShopFieldsMixin):
    name = serializers.CharField(min_length=2, max_length=200, required=False)
    slug = serializers.CharField(required=False)

    def validate_slug(self, value: str) -> str:
        if self.instance is not None and value != self.instance.slug:
            raise serializers.ValidationError("Slug o'zgartirib bo'lmaydi.")
        return value


class SubscriptionExtendSerializer(serializers.Serializer):
    period = serializers.ChoiceField(
        choices=[
            c for c in SubscriptionPlan.choices if c[0] not in (SubscriptionPlan.TRIAL, SubscriptionPlan.GIFT)
        ]
    )
    # Omitted → the price list amount (with the multi-month discount).
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    method = serializers.ChoiceField(choices=PaymentMethod.choices, required=False, allow_blank=True)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class ShopMapSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shop
        fields = ["id", "name", "latitude", "longitude", "region", "is_active"]
        read_only_fields = fields


class SubscriptionPaymentSerializer(serializers.ModelSerializer):
    shop_name = serializers.CharField(source="shop.name", read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SubscriptionPayment
        fields = [
            "id",
            "shop",
            "shop_name",
            "plan",
            "amount",
            "period_start",
            "period_end",
            "paid_at",
            "method",
            "list_amount",
            "discount_percent",
            "gift_days",
            "note",
            "created_by_name",
        ]
        read_only_fields = fields

    def get_created_by_name(self, payment: SubscriptionPayment) -> str | None:
        user = payment.created_by
        return (user.full_name or user.username) if user else None


class ShopSettingsSerializer(serializers.ModelSerializer):
    """What a shop admin sees about their own shop."""

    region_display = serializers.CharField(source="get_region_display", read_only=True)

    class Meta:
        model = Shop
        fields = [
            "id",
            "name",
            "slug",
            "phone",
            "region",
            "region_display",
            "address",
            "latitude",
            "longitude",
            "plan_expires_at",
            "debt_term_days",
            "debt_reminders_enabled",
            "daily_report_enabled",
        ]
        read_only_fields = fields


class ShopSettingsUpdateSerializer(_ShopFieldsMixin):
    """Shop admins may edit contact and location data and their credit terms; name and slug belong to
    the platform owner."""

    name = None
    debt_term_days = serializers.IntegerField(min_value=1, max_value=365, required=False)
    debt_reminders_enabled = serializers.BooleanField(required=False)
    daily_report_enabled = serializers.BooleanField(required=False)


class GiftDaysSerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=365)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class QuoteSerializer(serializers.Serializer):
    period = serializers.CharField()
    months = serializers.IntegerField()
    list_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    discount_percent = serializers.DecimalField(max_digits=5, decimal_places=2)
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    price = serializers.DecimalField(max_digits=14, decimal_places=2)
    monthly_effective = serializers.DecimalField(max_digits=14, decimal_places=2)


_PERCENT = {"max_digits": 5, "decimal_places": 2, "min_value": 0, "max_value": 90}


class PricingSerializer(serializers.ModelSerializer):
    discount_3m = serializers.DecimalField(**_PERCENT, required=False)
    discount_6m = serializers.DecimalField(**_PERCENT, required=False)
    discount_1y = serializers.DecimalField(**_PERCENT, required=False)
    monthly_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False)
    quotes = serializers.SerializerMethodField()
    pay_card_number = serializers.CharField(max_length=19, required=False, allow_blank=True)
    pay_card_holder = serializers.CharField(max_length=100, required=False, allow_blank=True)
    pay_details = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    class Meta:
        model = PlatformPricing
        fields = [
            "monthly_price",
            "discount_3m",
            "discount_6m",
            "discount_1y",
            "pay_card_number",
            "pay_card_holder",
            "pay_details",
            "quotes",
            "updated_at",
        ]
        read_only_fields = ["quotes", "updated_at"]

    def validate_pay_card_number(self, value: str) -> str:
        digits = re.sub(r"[\s-]", "", value)
        if digits and not re.fullmatch(r"\d{16}", digits):
            raise serializers.ValidationError("Karta raqami 16 ta raqamdan iborat bo'lishi kerak.")
        return " ".join(digits[i : i + 4] for i in range(0, len(digits), 4))

    def get_quotes(self, current: PlatformPricing) -> list[dict]:
        from .pricing import all_quotes

        return QuoteSerializer(all_quotes(current), many=True).data


class ShopSubscriptionSerializer(serializers.Serializer):
    """What a shop admin sees about their subscription (read-only; payments are made to the platform)."""

    plan_expires_at = serializers.DateTimeField(allow_null=True)
    status = serializers.CharField()
    days_left = serializers.IntegerField(allow_null=True)
    quotes = QuoteSerializer(many=True)
    payments = SubscriptionPaymentSerializer(many=True)
