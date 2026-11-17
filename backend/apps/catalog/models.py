from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TenantModel
from apps.core.storage import get_private_storage
from apps.core.units import Unit


class Category(TenantModel):
    """Product group (Sovun, Daftar, …). Used for filtering and for category-wide bonus rules."""

    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint("shop", Lower("name"), name="category_shop_name_ci_uniq"),
        ]

    def __str__(self) -> str:
        return self.name


class Product(TenantModel):
    """Catalog item. `stock` is a cached balance: change it ONLY through inventory.services."""

    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    price = models.DecimalField(max_digits=14, decimal_places=2)
    cost_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    unit = models.CharField(max_length=16, choices=Unit.choices, default=Unit.PIECE)
    stock = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    min_stock = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    image = models.CharField(max_length=255, blank=True)  # storage path of the 768px WebP
    thumbnail = models.CharField(max_length=255, blank=True)  # storage path of the 256px WebP
    # Optional, per unit of sale: used to plan delivery trips against vehicle capacity.
    weight_kg = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="products"
    )
    exclude_from_global_bonus = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["shop", "code"], name="product_shop_code_uniq"),
            models.CheckConstraint(condition=models.Q(stock__gte=0), name="product_stock_non_negative"),
            models.CheckConstraint(condition=models.Q(price__gte=0), name="product_price_non_negative"),
            models.CheckConstraint(condition=models.Q(cost_price__gte=0), name="product_cost_non_negative"),
            models.CheckConstraint(
                condition=models.Q(min_stock__gte=0), name="product_min_stock_non_negative"
            ),
        ]
        indexes = [
            models.Index(fields=["shop", "is_active", "name"], name="product_shop_active_name_idx"),
            models.Index(fields=["shop", "stock"], name="product_shop_stock_idx"),
            models.Index(fields=["shop", "category"], name="product_shop_category_idx"),
            GinIndex(name="product_name_trgm", fields=["name"], opclasses=["gin_trgm_ops"]),
            GinIndex(name="product_code_trgm", fields=["code"], opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class ImportStatus(models.TextChoices):
    PENDING = "pending", "Navbatda"
    PROCESSING = "processing", "Bajarilmoqda"
    DONE = "done", "Tayyor"
    FAILED = "failed", "Xato"


class ImportJob(TenantModel):
    status = models.CharField(max_length=16, choices=ImportStatus.choices, default=ImportStatus.PENDING)
    original_name = models.CharField(max_length=255)
    file = models.FileField(upload_to="imports/%Y/%m/", storage=get_private_storage)
    total = models.PositiveIntegerField(default=0)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)
    preview_rows = models.JSONField(default=list, blank=True)
    error_message = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["shop", "created_at"], name="importjob_shop_created_idx")]

    def __str__(self) -> str:
        return f"{self.original_name} ({self.status})"
