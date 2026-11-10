from django.conf import settings
from django.db import models

from apps.core.models import TenantModel


class DebtKind(models.TextChoices):
    SALE = "SALE", "Sotuv"  # +order total (Phase 5)
    PAYMENT = "PAYMENT", "To'lov (buyurtma)"  # −paid with an order / on delivery
    SALE_REVERSAL = "SALE_REVERSAL", "Sotuv bekor qilindi"  # −order total on cancel
    RETURN = "RETURN", "Qaytarish"  # −value of returned goods
    MANUAL_DEBT = "MANUAL_DEBT", "Qarz yozildi"  # +amount, written by the shop admin
    MANUAL_PAYMENT = "MANUAL_PAYMENT", "To'lov qabul qilindi"  # −amount
    REFUND = "REFUND", "Pul qaytarildi"  # +amount, cash given back from an advance


#: Sign every kind must have (+1: customer owes more, −1: owes less).
KIND_SIGN: dict[str, int] = {
    DebtKind.SALE: 1,
    DebtKind.MANUAL_DEBT: 1,
    DebtKind.REFUND: 1,
    DebtKind.PAYMENT: -1,
    DebtKind.MANUAL_PAYMENT: -1,
    DebtKind.SALE_REVERSAL: -1,
    DebtKind.RETURN: -1,
}
PAYMENT_KINDS = (DebtKind.PAYMENT, DebtKind.MANUAL_PAYMENT)


class DebtEntry(TenantModel):
    """Append-only customer balance ledger. Never updated or deleted; Customer.balance == sum(amount)."""

    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="debt_entries")
    kind = models.CharField(max_length=16, choices=DebtKind.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)  # signed
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, null=True, blank=True, related_name="debt_entries"
    )
    order_return = models.ForeignKey(
        "orders.OrderReturn", on_delete=models.PROTECT, null=True, blank=True, related_name="debt_entries"
    )
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        indexes = [
            models.Index(fields=["shop", "customer", "id"], name="debtentry_shop_customer_idx"),
            models.Index(fields=["shop", "kind", "id"], name="debtentry_shop_kind_idx"),
            models.Index(fields=["shop", "id"], name="debtentry_shop_id_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=~models.Q(amount=0), name="debtentry_amount_non_zero"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.amount} → {self.balance_after}"
