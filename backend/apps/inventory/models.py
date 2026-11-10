from django.conf import settings
from django.db import models

from apps.core.models import TenantModel


class MovementKind(models.TextChoices):
    IN = "IN", "Kirim"
    SALE = "SALE", "Sotuv"
    BONUS = "BONUS", "Bonus"
    CANCEL = "CANCEL", "Bekor qilish"
    RETURN = "RETURN", "Qaytarish"
    ADJUST = "ADJUST", "To'g'rilash"


class StockMovement(TenantModel):
    """Append-only stock ledger. Never updated or deleted; Product.stock == sum(quantity)."""

    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=8, choices=MovementKind.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)  # signed
    balance_after = models.DecimalField(max_digits=14, decimal_places=3)
    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, null=True, blank=True, related_name="stock_movements"
    )
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        indexes = [
            models.Index(fields=["shop", "product", "id"], name="stockmove_shop_product_idx"),
            models.Index(fields=["shop", "id"], name="stockmove_shop_id_idx"),
            models.Index(fields=["shop", "kind", "id"], name="stockmove_shop_kind_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=~models.Q(quantity=0), name="stockmove_quantity_non_zero"),
            models.CheckConstraint(
                condition=models.Q(balance_after__gte=0), name="stockmove_balance_non_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.quantity} → {self.balance_after}"
