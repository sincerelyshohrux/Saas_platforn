"""Pre-aggregated daily statistics (Asia/Tashkent days). Rebuilt idempotently from orders and returns.

Definitions (docs/PROMPT.md §7.9):
- revenue = Σ main line totals of non-cancelled orders created that day
            − (returned value − charged excess bonus) of returns made that day;
- cost    = Σ quantity × unit cost of every line (bonus lines included) − cost of goods returned that day;
- profit  = revenue − cost.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.ids import uuid7

MONEY = {"max_digits": 16, "decimal_places": 2, "default": 0}
QTY = {"max_digits": 16, "decimal_places": 3, "default": 0}


class StatsDirtyDay(models.Model):
    """Queue of (shop, day) pairs whose statistics must be recomputed."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    # Touched by every new mark (UPSERT): a mark arriving while a worker holds the row waits for it.
    marked_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["shop", "date"], name="statsdirty_shop_date_uniq")]

    def __str__(self) -> str:
        return f"{self.shop_id} {self.date}"


class _DailyStat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    orders_count = models.PositiveIntegerField(default=0)
    revenue = models.DecimalField(**MONEY)
    cost = models.DecimalField(**MONEY)
    profit = models.DecimalField(**MONEY)

    class Meta:
        abstract = True


class DailyShopStat(_DailyStat):
    items_sold = models.DecimalField(**QTY)
    returns_value = models.DecimalField(**MONEY)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["shop", "date"], name="dailyshop_shop_date_uniq")]
        indexes = [models.Index(fields=["date"], name="dailyshop_date_idx")]

    def __str__(self) -> str:
        return f"{self.shop_id} {self.date}: {self.revenue}"


class DailyAgentStat(_DailyStat):
    """Per order author (agent or shop admin)."""

    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["shop", "agent", "date"], name="dailyagent_shop_agent_date_uniq")
        ]
        indexes = [models.Index(fields=["shop", "date"], name="dailyagent_shop_date_idx")]

    def __str__(self) -> str:
        return f"{self.agent_id} {self.date}"


class DailyProductStat(_DailyStat):
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="+")
    quantity = models.DecimalField(**QTY)  # main (non-bonus) quantity, net of returns that day
    bonus_quantity = models.DecimalField(**QTY)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "product", "date"], name="dailyproduct_shop_product_date_uniq"
            )
        ]
        indexes = [models.Index(fields=["shop", "date"], name="dailyproduct_shop_date_idx")]

    def __str__(self) -> str:
        return f"{self.product_id} {self.date}"


class DailyCustomerStat(_DailyStat):
    customer = models.ForeignKey("customers.Customer", on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "customer", "date"], name="dailycustomer_shop_customer_date_uniq"
            )
        ]
        indexes = [models.Index(fields=["shop", "date"], name="dailycustomer_shop_date_idx")]

    def __str__(self) -> str:
        return f"{self.customer_id} {self.date}"
