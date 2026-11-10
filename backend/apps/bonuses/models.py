from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantModel


class BonusRule(TenantModel):
    """ "Buy `buy_qty`, get `bonus_qty` free". product=NULL → global rule for every product.

    `budget_total` is counted in units of bonus goods (NULL = unlimited); `budget_used` is changed only by
    services.commit_plan / services.release_budget under a row lock. Never deleted: archived instead.
    """

    product = models.ForeignKey(
        "catalog.Product", on_delete=models.PROTECT, null=True, blank=True, related_name="bonus_rules"
    )
    category = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="bonus_rules"
    )
    buy_qty = models.DecimalField(max_digits=12, decimal_places=3)
    bonus_qty = models.DecimalField(max_digits=12, decimal_places=3)
    is_repeatable = models.BooleanField(default=True)
    budget_total = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    budget_used = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        indexes = [
            models.Index(fields=["shop", "is_archived", "product"], name="bonusrule_shop_arch_prod_idx")
        ]
        constraints = [
            models.CheckConstraint(condition=Q(buy_qty__gt=0), name="bonusrule_buy_qty_positive"),
            models.CheckConstraint(condition=Q(bonus_qty__gt=0), name="bonusrule_bonus_qty_positive"),
            models.CheckConstraint(
                condition=Q(budget_used__gte=0), name="bonusrule_budget_used_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(budget_total__isnull=True) | Q(budget_used__lte=models.F("budget_total")),
                name="bonusrule_budget_used_lte_total",
            ),
            models.CheckConstraint(
                condition=Q(starts_at__isnull=True)
                | Q(ends_at__isnull=True)
                | Q(starts_at__lt=models.F("ends_at")),
                name="bonusrule_window_order",
            ),
            models.UniqueConstraint(
                fields=["shop", "product", "buy_qty"],
                condition=Q(product__isnull=False, is_archived=False),
                name="uniq_bonusrule_product_buy_qty",
            ),
            models.UniqueConstraint(
                fields=["shop", "category", "buy_qty"],
                condition=Q(category__isnull=False, is_archived=False),
                name="uniq_bonusrule_category_buy_qty",
            ),
            models.UniqueConstraint(
                fields=["shop", "buy_qty"],
                condition=Q(product__isnull=True, category__isnull=True, is_archived=False),
                name="uniq_bonusrule_global_buy_qty",
            ),
            models.CheckConstraint(
                condition=Q(product__isnull=True) | Q(category__isnull=True),
                name="bonusrule_single_scope",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.buy_qty} → {self.bonus_qty} ({self.product_id or self.category_id or 'global'})"


class BonusApplication(TenantModel):
    """One use of a rule in one order, with a snapshot of the rule parameters.

    `released_qty` counts budget given back by returns of excess bonus (≤ bonus_qty).
    """

    rule = models.ForeignKey(BonusRule, on_delete=models.PROTECT, related_name="applications")
    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, null=True, blank=True, related_name="bonus_applications"
    )
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="+")
    buy_qty = models.DecimalField(max_digits=12, decimal_places=3)
    bonus_qty_per_time = models.DecimalField(max_digits=12, decimal_places=3)
    is_repeatable = models.BooleanField()
    times = models.PositiveIntegerField()
    bonus_qty = models.DecimalField(max_digits=12, decimal_places=3)
    # Budget already given back to the rule (returns of excess bonus); ≤ bonus_qty.
    released_qty = models.DecimalField(max_digits=12, decimal_places=3, default=0)

    class Meta:
        indexes = [
            models.Index(fields=["shop", "rule", "created_at"], name="bonusapp_shop_rule_created_idx"),
            models.Index(fields=["shop", "created_at"], name="bonusapp_shop_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(bonus_qty__gt=0), name="bonusapp_bonus_qty_positive"),
            models.CheckConstraint(condition=Q(times__gt=0), name="bonusapp_times_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.rule_id} × {self.times} = {self.bonus_qty}"
