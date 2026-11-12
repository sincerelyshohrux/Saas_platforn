from rest_framework import serializers

from apps.shops.models import PlatformPricing

from .models import PaymentRequest


class PaymentDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformPricing
        fields = ["pay_card_number", "pay_card_holder", "pay_details"]
        read_only_fields = fields


class PaymentRequestSerializer(serializers.ModelSerializer):
    has_receipt = serializers.SerializerMethodField()
    period_end = serializers.DateTimeField(source="payment.period_end", read_only=True, allow_null=True)

    class Meta:
        model = PaymentRequest
        fields = [
            "id",
            "reference",
            "period",
            "amount",
            "list_amount",
            "discount_percent",
            "provider",
            "status",
            "has_receipt",
            "receipt_type",
            "payer_note",
            "submitted_at",
            "reviewed_at",
            "reject_reason",
            "period_end",
            "created_at",
        ]
        read_only_fields = fields

    def get_has_receipt(self, item: PaymentRequest) -> bool:
        return bool(item.receipt)


class AdminPaymentRequestSerializer(PaymentRequestSerializer):
    shop = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta(PaymentRequestSerializer.Meta):
        fields = [*PaymentRequestSerializer.Meta.fields, "shop", "reviewed_by_name"]
        read_only_fields = fields

    def get_shop(self, item: PaymentRequest) -> dict:
        return {
            "id": str(item.shop_id),
            "name": item.shop.name,
            "slug": item.shop.slug,
            "plan_expires_at": item.shop.plan_expires_at,
        }

    def get_reviewed_by_name(self, item: PaymentRequest) -> str:
        user = item.reviewed_by
        return (user.full_name or user.username) if user else ""


class BillingStateSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    details = PaymentDetailsSerializer(allow_null=True)
    open = PaymentRequestSerializer(allow_null=True)
    history = PaymentRequestSerializer(many=True)


class CreateRequestSerializer(serializers.Serializer):
    period = serializers.ChoiceField(choices=["1m", "3m", "6m", "1y"])


class ReceiptSerializer(serializers.Serializer):
    file = serializers.FileField()
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=300)
