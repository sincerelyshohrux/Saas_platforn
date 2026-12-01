from rest_framework import serializers

from .models import Order, OrderItem, OrderReturn, OrderStatus, ReturnMode


class ItemInputSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)


class OrderCreateSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    items = ItemInputSerializer(many=True, min_length=1, max_length=200)
    paid_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True)
    # Shop admin only: confirm an order that takes the customer over their credit limit.
    allow_over_limit = serializers.BooleanField(required=False, default=False)


class OrderEditSerializer(serializers.Serializer):
    items = ItemInputSerializer(many=True, min_length=1, max_length=200, required=False)
    paid_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True)
    allow_over_limit = serializers.BooleanField(required=False, default=False)


class PreviewInputSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    items = ItemInputSerializer(many=True, min_length=1, max_length=200)


class PreviewLineSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    unit = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    bonus_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    stock = serializers.DecimalField(max_digits=14, decimal_places=3)
    shortage = serializers.DecimalField(max_digits=14, decimal_places=3)


class PreviewSerializer(serializers.Serializer):
    lines = PreviewLineSerializer(many=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2)
    customer_balance = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)
    customer_credit_limit = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)


class StatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[OrderStatus.CONFIRMED, OrderStatus.DELIVERED, OrderStatus.CANCELLED]
    )


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


def _person(user) -> dict:
    return {"id": user.id, "name": user.full_name or user.username}


class OrderListSerializer(serializers.ModelSerializer):
    customer = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "customer",
            "created_by",
            "source",
            "status",
            "total",
            "paid_amount",
            "debt_amount",
            "created_at",
        ]
        read_only_fields = fields

    def get_customer(self, order: Order) -> dict:
        return {"id": order.customer_id, "name": order.customer.name, "phone": order.customer.phone}

    def get_created_by(self, order: Order) -> dict:
        return _person(order.created_by)


class OrderItemSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_id",
            "product_code",
            "product_name",
            "unit",
            "quantity",
            "unit_price",
            "line_total",
            "is_bonus",
            "returned_quantity",
            "charged_quantity",
        ]
        read_only_fields = fields


class ReturnBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderReturn
        fields = ["id", "number", "total_value", "charged_bonus_value", "reason", "created_at"]
        read_only_fields = fields


class OrderDetailSerializer(OrderListSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    returns = ReturnBriefSerializer(many=True, read_only=True)
    bonus_summary = serializers.SerializerMethodField()
    customer_balance = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = [
            *OrderListSerializer.Meta.fields,
            "comment",
            "previous_balance",
            "new_balance",
            "latitude",
            "longitude",
            "address",
            "confirmed_at",
            "delivered_at",
            "cancelled_at",
            "items",
            "bonus_summary",
            "returns",
            "customer_balance",
        ]
        read_only_fields = fields

    def get_bonus_summary(self, order: Order) -> list[dict]:
        rows: dict = {}
        for application in order.bonus_applications.all():
            row = rows.setdefault(
                application.product_id, {"product_id": application.product_id, "times": 0, "bonus_qty": 0}
            )
            row["times"] += application.times
            row["bonus_qty"] += application.bonus_qty
        names = {item.product_id: item.product_name for item in order.items.all()}
        return [
            {**row, "product_name": names.get(pid, ""), "bonus_qty": f"{row['bonus_qty']:.3f}"}
            for pid, row in rows.items()
        ]

    def get_customer_balance(self, order: Order) -> str | None:
        """Current balance (shop admin only; agents see balances only on the order form)."""
        request = self.context.get("request")
        if request is None or request.user.role != "SHOP_ADMIN":
            return None
        return f"{order.customer.balance:.2f}"


class ReturnItemInputSerializer(serializers.Serializer):
    order_item_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)


class ExcessModeSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    mode = serializers.ChoiceField(choices=ReturnMode.choices)


class ReturnPreviewInputSerializer(serializers.Serializer):
    items = ReturnItemInputSerializer(many=True, min_length=1, max_length=200)


class ReturnCreateSerializer(ReturnPreviewInputSerializer):
    excess_bonus = ExcessModeSerializer(many=True, required=False, default=list)
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True)


class ReturnPreviewLineSerializer(serializers.Serializer):
    order_item_id = serializers.UUIDField()
    product_id = serializers.UUIDField()
    product_name = serializers.CharField()
    unit = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    value = serializers.DecimalField(max_digits=14, decimal_places=2)


class ExcessBonusSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    product_name = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    charge_value = serializers.DecimalField(max_digits=14, decimal_places=2)


class ReturnPreviewSerializer(serializers.Serializer):
    lines = ReturnPreviewLineSerializer(many=True)
    excess_bonus = ExcessBonusSerializer(many=True)
    value = serializers.DecimalField(max_digits=14, decimal_places=2)


class CustomerOrderSerializer(OrderListSerializer):
    pass
