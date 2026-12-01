from decimal import Decimal

from rest_framework import serializers

from apps.core.money import MONEY_MAX

from .models import DebtEntry


class ManualEntrySerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    type = serializers.ChoiceField(choices=["debt", "payment", "refund"])
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), max_value=MONEY_MAX
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class DebtEntrySerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DebtEntry
        fields = ["id", "kind", "amount", "balance_after", "note", "created_by_name", "created_at"]
        read_only_fields = fields

    def get_created_by_name(self, entry: DebtEntry) -> str | None:
        user = entry.created_by
        return (user.full_name or user.username) if user else None


class DebtorSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField(source="id")
    customer_name = serializers.CharField(source="name")
    phone = serializers.CharField()
    region = serializers.CharField()
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    credit_limit = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)
    debt_due_date = serializers.DateField(allow_null=True)
    telegram_linked = serializers.SerializerMethodField()
    last_payment_at = serializers.DateTimeField(allow_null=True)
    last_order_at = serializers.DateTimeField(allow_null=True)

    def get_telegram_linked(self, customer) -> bool:
        return customer.telegram_id is not None


class DebtStatsSerializer(serializers.Serializer):
    total_debt = serializers.DecimalField(max_digits=20, decimal_places=2)
    debtors_count = serializers.IntegerField()
    total_advance = serializers.DecimalField(max_digits=20, decimal_places=2)
    advances_count = serializers.IntegerField()
    overdue_debt = serializers.DecimalField(max_digits=20, decimal_places=2)
    overdue_count = serializers.IntegerField()
