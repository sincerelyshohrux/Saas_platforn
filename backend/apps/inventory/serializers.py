from rest_framework import serializers

from .models import MovementKind, StockMovement


class StockAddSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=0)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class StockAdjustSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    reason = serializers.CharField(max_length=300, min_length=3)


class StockMovementSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)
    product_code = serializers.CharField(source="product.code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "product_id",
            "product_code",
            "product_name",
            "unit",
            "kind",
            "quantity",
            "balance_after",
            "note",
            "created_by_name",
            "created_at",
        ]
        read_only_fields = fields

    def get_created_by_name(self, movement: StockMovement) -> str | None:
        user = movement.created_by
        return (user.full_name or user.username) if user else None


__all__ = ["MovementKind", "StockAddSerializer", "StockAdjustSerializer", "StockMovementSerializer"]
