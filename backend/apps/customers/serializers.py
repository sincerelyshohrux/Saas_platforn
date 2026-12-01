from decimal import Decimal

from rest_framework import serializers

from apps.core.money import MONEY_MAX
from apps.core.phone import normalize_phone
from apps.shops.models import Region

from .models import Customer

READ_FIELDS = [
    "id",
    "name",
    "phone",
    "address",
    "region",
    "latitude",
    "longitude",
    "location_accuracy",
    "telegram_username",
    "balance",
    "credit_limit",
    "debt_due_date",
    "last_order_at",
    "note",
    "is_active",
    "created_at",
]


class CustomerSerializer(serializers.ModelSerializer):
    """Shop admin view (includes the balance)."""

    has_location = serializers.SerializerMethodField()
    telegram_linked = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [*READ_FIELDS, "has_location", "telegram_linked"]
        read_only_fields = fields

    def get_has_location(self, customer: Customer) -> bool:
        return customer.latitude is not None

    def get_telegram_linked(self, customer: Customer) -> bool:
        return customer.telegram_id is not None


class AgentCustomerSerializer(CustomerSerializer):
    """Agents never see balances, notes or the ledger."""

    class Meta(CustomerSerializer.Meta):
        fields = [
            f
            for f in CustomerSerializer.Meta.fields
            if f not in ("balance", "note", "credit_limit", "debt_due_date")
        ]
        read_only_fields = fields


class CustomerWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    region = serializers.ChoiceField(choices=Region.choices, required=False, allow_blank=True)
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False, allow_null=True
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False, allow_null=True
    )
    location_accuracy = serializers.IntegerField(
        min_value=0, max_value=100_000, required=False, allow_null=True
    )
    telegram_username = serializers.CharField(max_length=64, required=False, allow_blank=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    # Shop admin only (dropped for agents in the view).
    credit_limit = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=MONEY_MAX,
        required=False,
        allow_null=True,
    )
    debt_due_date = serializers.DateField(required=False, allow_null=True)

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Kamida 2 belgi.")
        return value

    def validate_phone(self, value: str) -> str:
        if not value.strip():
            return ""
        normalized = normalize_phone(value)
        if normalized is None:
            raise serializers.ValidationError("Telefon raqami +998XXXXXXXXX formatida bo'lishi kerak.")
        return normalized

    def validate_telegram_username(self, value: str) -> str:
        return value.strip().lstrip("@")

    def validate(self, attrs):
        lat = attrs.get("latitude", getattr(self.instance, "latitude", None))
        lng = attrs.get("longitude", getattr(self.instance, "longitude", None))
        if (lat is None) != (lng is None):
            field = "longitude" if lng is None else "latitude"
            raise serializers.ValidationError({field: ["Kenglik va uzunlik birga kiritilishi kerak."]})
        if "latitude" in attrs and attrs["latitude"] is None:
            attrs["location_accuracy"] = None
        return attrs


class CustomerSummarySerializer(serializers.Serializer):
    orders_count = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=20, decimal_places=2)
    profit = serializers.DecimalField(max_digits=20, decimal_places=2)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_debited = serializers.DecimalField(max_digits=20, decimal_places=2)
    total_paid = serializers.DecimalField(max_digits=20, decimal_places=2)
    last_payment_at = serializers.DateTimeField(allow_null=True)
    last_order_at = serializers.DateTimeField(allow_null=True)
    monthly = serializers.ListField(child=serializers.DictField())


class CustomerMapSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "latitude", "longitude", "balance"]
        read_only_fields = fields
