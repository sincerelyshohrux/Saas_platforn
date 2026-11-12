import re

from rest_framework import serializers

from apps.audit.models import AuditLog
from apps.catalog.serializers import CatalogStatsSerializer
from apps.orders.serializers import OrderListSerializer
from apps.shops.serializers import ShopSerializer

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _money():
    return serializers.DecimalField(max_digits=20, decimal_places=2)


def _qty():
    return serializers.DecimalField(max_digits=20, decimal_places=3)


class MonthQuerySerializer(serializers.Serializer):
    month = serializers.CharField(required=False, allow_blank=True)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=50, default=10)

    def validate_month(self, value: str) -> str | None:
        if not value:
            return None
        if not MONTH_RE.match(value):
            raise serializers.ValidationError("YYYY-MM formatida bo'lsin.")
        return value


class RangeQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        start, end = attrs.get("date_from"), attrs.get("date_to")
        if start and end:
            if start > end:
                raise serializers.ValidationError(
                    {"date_to": ["Tugash sanasi boshlanishidan oldin bo'lmasin."]}
                )
            if (end - start).days > 366:
                raise serializers.ValidationError({"date_from": ["Ko'pi bilan 367 kun."]})
        return attrs


class SummarySerializer(serializers.Serializer):
    month = serializers.CharField()
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    orders_count = serializers.IntegerField()
    items_sold = _qty()
    revenue = _money()
    cost = _money()
    profit = _money()
    returns_value = _money()
    average_order = _money()
    prev_orders_count = serializers.IntegerField()
    prev_revenue = _money()
    prev_profit = _money()
    orders_change_pct = serializers.FloatField(allow_null=True)
    revenue_change_pct = serializers.FloatField(allow_null=True)
    profit_change_pct = serializers.FloatField(allow_null=True)


class DailySerializer(serializers.Serializer):
    date = serializers.DateField()
    orders_count = serializers.IntegerField()
    revenue = _money()
    profit = _money()


class MonthlySerializer(serializers.Serializer):
    month = serializers.CharField()
    orders_count = serializers.IntegerField()
    revenue = _money()
    profit = _money()


class TopProductSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    unit = serializers.CharField()
    quantity = _qty()
    bonus_quantity = _qty()
    revenue = _money()
    profit = _money()


class TopCustomerSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    name = serializers.CharField()
    phone = serializers.CharField()
    balance = _money()
    orders_count = serializers.IntegerField()
    revenue = _money()
    profit = _money()


class SourceSerializer(serializers.Serializer):
    source = serializers.CharField()
    orders_count = serializers.IntegerField()
    total = _money()


class GmvDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    gmv = _money()


class TopShopSerializer(serializers.Serializer):
    shop_id = serializers.UUIDField()
    shop_name = serializers.CharField()
    gmv = _money()
    orders = serializers.IntegerField()


class NewShopsSerializer(serializers.Serializer):
    month = serializers.CharField()
    count = serializers.IntegerField()


class OverviewSerializer(serializers.Serializer):
    month = serializers.CharField()
    shops_total = serializers.IntegerField()
    shops_active = serializers.IntegerField()
    shops_blocked = serializers.IntegerField()
    shops_new_this_month = serializers.IntegerField()
    shops_expired = serializers.IntegerField()
    gmv = _money()
    gmv_change_pct = serializers.FloatField(allow_null=True)
    orders = serializers.IntegerField()
    orders_change_pct = serializers.FloatField(allow_null=True)
    subscription_revenue = _money()
    daily = GmvDaySerializer(many=True)
    top_shops = TopShopSerializer(many=True)
    monthly_new_shops = NewShopsSerializer(many=True)


class ExpiringSerializer(serializers.Serializer):
    shop_id = serializers.UUIDField()
    shop_name = serializers.CharField()
    plan_expires_at = serializers.DateTimeField()
    days_left = serializers.IntegerField()
    is_active = serializers.BooleanField()


class AuditLogSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    shop = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "created_at",
            "action",
            "object_type",
            "object_id",
            "old",
            "new",
            "ip",
            "user",
            "shop",
        ]
        read_only_fields = fields

    def get_user(self, log: AuditLog) -> dict | None:
        user = log.user
        return {"id": user.id, "name": user.full_name or user.username, "role": user.role} if user else None

    def get_shop(self, log: AuditLog) -> dict | None:
        return {"id": log.shop.id, "name": log.shop.name} if log.shop else None


class ReceivablesSerializer(serializers.Serializer):
    customers = serializers.IntegerField()
    active_customers = serializers.IntegerField()
    debtors = serializers.IntegerField()
    debt_total = _money()
    advance_total = _money()


class StaffMemberSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    username = serializers.CharField()
    name = serializers.CharField()
    role = serializers.CharField()
    is_active = serializers.BooleanField()
    last_login = serializers.DateTimeField(allow_null=True)
    telegram_linked = serializers.BooleanField()


class ShopOverviewSerializer(serializers.Serializer):
    shop = ShopSerializer()
    summary = SummarySerializer()
    monthly = MonthlySerializer(many=True)
    top_products = TopProductSerializer(many=True)
    top_customers = TopCustomerSerializer(many=True)
    sources = SourceSerializer(many=True)
    receivables = ReceivablesSerializer()
    catalog = CatalogStatsSerializer()
    orders_total = serializers.IntegerField()
    last_order_at = serializers.DateTimeField(allow_null=True)
    last_activity_at = serializers.DateTimeField(allow_null=True)
    recent_orders = OrderListSerializer(many=True)
    staff = StaffMemberSerializer(many=True)
    telegram_enabled = serializers.BooleanField()
