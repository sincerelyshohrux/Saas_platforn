from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.ids import uuid7
from apps.core.models import TenantModel


class OrderSource(models.TextChoices):
    ADMIN = "admin", "Admin"
    AGENT = "agent", "Agent"
    TELEGRAM = "telegram", "Telegram"


class OrderStatus(models.TextChoices):
    NEW = "new", "Yangi"
    CONFIRMED = "confirmed", "Tasdiqlangan"
    IN_DELIVERY = "in_delivery", "Yetkazilmoqda"
    DELIVERED = "delivered", "Yetkazildi"
    CANCELLED = "cancelled", "Bekor qilingan"


class OrderCounter(models.Model):
    """Per-shop gapless order numbers. Locked LAST in an order transaction (short hot-row lock)."""

    shop = models.OneToOneField("shops.Shop", on_delete=models.CASCADE, primary_key=True, related_name="+")
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.shop_id}: {self.last_number}"


class Order(TenantModel):
    number = models.PositiveIntegerField()
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="orders")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    source = models.CharField(max_length=10, choices=OrderSource.choices)
    status = models.CharField(max_length=12, choices=OrderStatus.choices, default=OrderStatus.NEW)
    comment = models.CharField(max_length=500, blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    debt_amount = models.DecimalField(max_digits=14, decimal_places=2)
    previous_balance = models.DecimalField(max_digits=14, decimal_places=2)
    new_balance = models.DecimalField(max_digits=14, decimal_places=2)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_accuracy = models.PositiveIntegerField(null=True, blank=True)
    address = models.CharField(max_length=300, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["shop", "created_at"], name="order_shop_created_idx"),
            models.Index(fields=["shop", "customer", "created_at"], name="order_shop_customer_idx"),
            models.Index(fields=["shop", "created_by", "created_at"], name="order_shop_author_idx"),
            models.Index(fields=["shop", "status"], name="order_shop_status_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["shop", "number"], name="order_shop_number_uniq"),
            models.CheckConstraint(
                condition=Q(paid_amount__gte=0) & Q(paid_amount__lte=models.F("total")),
                name="order_paid_within_total",
            ),
            models.CheckConstraint(condition=Q(total__gte=0), name="order_total_non_negative"),
        ]

    def __str__(self) -> str:
        return f"#{self.number}"


class OrderItem(models.Model):
    """One order line with snapshots of the product at order time (later edits never change it)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    shop = models.ForeignKey("shops.Shop", on_delete=models.PROTECT, related_name="+")
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="+")
    product_code = models.CharField(max_length=64)
    product_name = models.CharField(max_length=255)
    unit = models.CharField(max_length=16)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    is_bonus = models.BooleanField(default=False)
    returned_quantity = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    # Bonus lines only: excess bonus that was charged (paid for) on a return instead of brought back.
    charged_quantity = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="orderitem_quantity_positive"),
            models.CheckConstraint(
                condition=Q(returned_quantity__gte=0) & Q(charged_quantity__gte=0),
                name="orderitem_settled_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=models.F("returned_quantity") + models.F("charged_quantity")),
                name="orderitem_settled_lte_quantity",
            ),
            models.UniqueConstraint(
                fields=["order", "product", "is_bonus"], name="orderitem_one_line_per_kind"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_code} × {self.quantity}{' (bonus)' if self.is_bonus else ''}"


class OrderReturn(TenantModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="returns")
    number = models.PositiveSmallIntegerField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=300, blank=True)
    total_value = models.DecimalField(max_digits=14, decimal_places=2)  # value of returned main goods
    charged_bonus_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["order", "number"], name="orderreturn_number_uniq")]
        indexes = [models.Index(fields=["shop", "created_at"], name="orderreturn_shop_created_idx")]

    def __str__(self) -> str:
        return f"#{self.order_id}/{self.number}"


class ReturnMode(models.TextChoices):
    RETURN = "return", "Qaytarildi"
    CHARGE = "charge", "Haqi olindi"


class OrderReturnItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    order_return = models.ForeignKey(OrderReturn, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(OrderItem, on_delete=models.PROTECT, related_name="return_items")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    is_bonus = models.BooleanField(default=False)
    mode = models.CharField(max_length=8, choices=ReturnMode.choices, default=ReturnMode.RETURN)
    value = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="orderreturnitem_qty_positive")
        ]

    def __str__(self) -> str:
        return f"{self.order_item_id} × {self.quantity}"
