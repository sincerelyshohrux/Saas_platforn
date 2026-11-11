from datetime import datetime

from rest_framework import serializers

from apps.accounts.models import User
from apps.analytics.serializers import DailySerializer, MonthQuerySerializer
from apps.core.phone import normalize_phone
from apps.shops.serializers import USERNAME_RE

__all__ = ["MonthQuerySerializer"]


def _money():
    return serializers.DecimalField(max_digits=20, decimal_places=2)


class AgentSerializer(serializers.ModelSerializer):
    last_seen_at = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "full_name",
            "phone",
            "is_active",
            "must_change_password",
            "last_seen_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_last_seen_at(self, agent: User) -> datetime | None:
        last = getattr(agent, "last_location", None)
        return last.recorded_at if last else None


class _AgentFields(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate_full_name(self, value: str) -> str:
        return " ".join(value.split())

    def validate_phone(self, value: str) -> str:
        if not value.strip():
            return ""
        normalized = normalize_phone(value)
        if normalized is None:
            raise serializers.ValidationError("Telefon raqami +998XXXXXXXXX formatida bo'lishi kerak.")
        return normalized


class AgentCreateSerializer(_AgentFields):
    username = serializers.CharField(max_length=150)

    def validate_username(self, value: str) -> str:
        value = value.strip()
        if not USERNAME_RE.match(value):
            raise serializers.ValidationError("3–150 belgi: lotin harflari, raqamlar, '.', '_' yoki '-'.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Bu login band.")
        return value


class AgentUpdateSerializer(_AgentFields):
    pass


class AgentCreatedSerializer(serializers.Serializer):
    agent = AgentSerializer()
    temp_password = serializers.CharField()


class LocationInputSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    accuracy = serializers.FloatField(min_value=0, required=False, default=0)
    recorded_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_accuracy(self, value: float) -> int:
        return min(100_000, round(value))


class LiveLocationSerializer(serializers.Serializer):
    agent_id = serializers.UUIDField()
    name = serializers.CharField()
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    accuracy = serializers.IntegerField()
    recorded_at = serializers.DateTimeField()
    online = serializers.BooleanField()


class RoutePointSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    accuracy = serializers.IntegerField()
    recorded_at = serializers.DateTimeField()
    accurate = serializers.BooleanField()


class ActiveAgentSerializer(serializers.Serializer):
    agent_id = serializers.UUIDField()
    name = serializers.CharField()
    username = serializers.CharField()
    phone = serializers.CharField()
    orders_today = serializers.IntegerField()
    total_today = _money()
    last_seen_at = serializers.DateTimeField(allow_null=True)
    online = serializers.BooleanField()


class AgentStatsSerializer(serializers.Serializer):
    agent_id = serializers.UUIDField()
    name = serializers.CharField()
    is_active = serializers.BooleanField()
    orders_count = serializers.IntegerField()
    revenue = _money()
    profit = _money()
    prev_orders_count = serializers.IntegerField()
    prev_revenue = _money()
    prev_profit = _money()
    revenue_change_pct = serializers.FloatField(allow_null=True)
    profit_change_pct = serializers.FloatField(allow_null=True)


class AgentReportSerializer(serializers.Serializer):
    agent_id = serializers.UUIDField()
    name = serializers.CharField()
    month = serializers.CharField()
    orders_count = serializers.IntegerField()
    revenue = _money()
    profit = _money()
    prev_revenue = _money()
    revenue_change_pct = serializers.FloatField(allow_null=True)
    daily = DailySerializer(many=True)
