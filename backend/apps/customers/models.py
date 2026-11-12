from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TenantModel
from apps.shops.models import Region


class Customer(TenantModel):
    """A shop's buyer (retail store / person).

    `balance` is a cached, SIGNED value changed ONLY by debts.services.add_debt_entry:
    > 0 the customer owes the shop (debt), < 0 the shop owes the customer (advance), 0 settled.
    """

    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=13, blank=True)  # E.164 +998XXXXXXXXX
    address = models.CharField(max_length=300, blank=True)
    region = models.CharField(max_length=20, choices=Region.choices, blank=True)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    location_accuracy = models.PositiveIntegerField(null=True, blank=True)  # metres
    telegram_id = models.BigIntegerField(null=True, blank=True)
    telegram_username = models.CharField(max_length=64, blank=True)
    # CUSTOMER login used by the Telegram Mini App (created on first Mini App sign-in).
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_profile",
    )
    balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    last_order_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "telegram_id"],
                condition=models.Q(telegram_id__isnull=False),
                name="customer_shop_telegram_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(latitude__isnull=True, longitude__isnull=True)
                    | models.Q(latitude__isnull=False, longitude__isnull=False)
                ),
                name="customer_coords_pair",
            ),
        ]
        indexes = [
            models.Index(fields=["shop", "is_active", "name"], name="customer_shop_active_name_idx"),
            models.Index(fields=["shop", "balance"], name="customer_shop_balance_idx"),
            models.Index(fields=["shop", "phone"], name="customer_shop_phone_idx"),
            models.Index(fields=["shop", "last_order_at"], name="customer_shop_last_order_idx"),
            # Bot: "which shops is this Telegram user a customer of" (no shop known yet).
            models.Index(
                fields=["telegram_id"],
                condition=models.Q(telegram_id__isnull=False),
                name="customer_telegram_idx",
            ),
            GinIndex(name="customer_name_trgm", fields=["name"], opclasses=["gin_trgm_ops"]),
            GinIndex(name="customer_phone_trgm", fields=["phone"], opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.name
