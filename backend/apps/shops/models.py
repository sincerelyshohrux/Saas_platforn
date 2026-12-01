from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.models import TimeStampedModel

slug_validator = RegexValidator(
    r"^[a-z0-9](?:[a-z0-9-]{1,38})[a-z0-9]$",
    "Slug 3–40 belgi: kichik lotin harflari, raqamlar va '-' (boshida/oxirida emas).",
)


class Region(models.TextChoices):
    TASHKENT_CITY = "tashkent_city", "Toshkent shahri"
    TASHKENT = "tashkent", "Toshkent viloyati"
    ANDIJAN = "andijan", "Andijon viloyati"
    BUKHARA = "bukhara", "Buxoro viloyati"
    FERGANA = "fergana", "Farg'ona viloyati"
    JIZZAKH = "jizzakh", "Jizzax viloyati"
    KHOREZM = "khorezm", "Xorazm viloyati"
    NAMANGAN = "namangan", "Namangan viloyati"
    NAVOI = "navoi", "Navoiy viloyati"
    KASHKADARYA = "kashkadarya", "Qashqadaryo viloyati"
    KARAKALPAKSTAN = "karakalpakstan", "Qoraqalpog'iston Respublikasi"
    SAMARKAND = "samarkand", "Samarqand viloyati"
    SYRDARYA = "syrdarya", "Sirdaryo viloyati"
    SURKHANDARYA = "surkhandarya", "Surxondaryo viloyati"


def trial_expiry():
    return timezone.now() + timedelta(days=settings.SHOP_TRIAL_DAYS)


class Shop(TimeStampedModel):
    name = models.CharField(max_length=200)
    slug = models.CharField(max_length=40, unique=True, validators=[slug_validator])
    phone = models.CharField(max_length=13, blank=True)
    region = models.CharField(max_length=20, choices=Region.choices, blank=True)
    address = models.CharField(max_length=300, blank=True)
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
    is_active = models.BooleanField(default=True)
    # Shop admin's own Telegram switch: off = no order alerts, no Mini App, no staff linking for this shop.
    telegram_enabled = models.BooleanField(default=True)
    # Credit (nasiya) terms: a customer whose balance goes from settled to debt gets a payment due date
    # this many days ahead; with reminders on, the bot reminds linked customers before and after it.
    debt_term_days = models.PositiveSmallIntegerField(
        default=14, validators=[MinValueValidator(1), MaxValueValidator(365)]
    )
    debt_reminders_enabled = models.BooleanField(default=False)
    # Evening summary (sales, overdue credit, stock running out) to linked shop admins in Telegram.
    daily_report_enabled = models.BooleanField(default=True)
    plan_expires_at = models.DateTimeField(null=True, blank=True, default=trial_expiry)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["is_active", "plan_expires_at"], name="shop_active_expiry_idx"),
            models.Index(fields=["region"], name="shop_region_idx"),
            models.Index(Lower("name"), name="shop_name_lower_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(slug__regex=r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"),
                name="shop_slug_format",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_subscription_active(self) -> bool:
        return self.plan_expires_at is None or self.plan_expires_at > timezone.now()


class SubscriptionPlan(models.TextChoices):
    TRIAL = "trial", "Sinov muddati"
    MONTH_1 = "1m", "1 oy"
    MONTH_3 = "3m", "3 oy"
    MONTH_6 = "6m", "6 oy"
    YEAR_1 = "1y", "1 yil"
    UNLIMITED = "unlimited", "Cheksiz"
    GIFT = "gift", "Sovg'a kunlar"


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Naqd"
    CARD = "card", "Karta"
    TRANSFER = "transfer", "Bank o'tkazmasi"
    OTHER = "other", "Boshqa"


class SubscriptionPayment(TimeStampedModel):
    """Owner revenue record. Written for the trial and for every extension (amount may be 0)."""

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name="subscription_payments")
    plan = models.CharField(max_length=16, choices=SubscriptionPlan.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    period_start = models.DateTimeField()
    period_end = models.DateTimeField(null=True, blank=True)  # NULL = unlimited
    paid_at = models.DateTimeField(default=timezone.now)
    method = models.CharField(max_length=16, choices=PaymentMethod.choices, blank=True)
    # Price list at payment time: list_amount = monthly price × months, discount_percent from PlatformPricing.
    list_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    gift_days = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-paid_at"]
        indexes = [
            models.Index(fields=["shop", "paid_at"], name="subpay_shop_paid_idx"),
            models.Index(fields=["paid_at"], name="subpay_paid_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gte=0), name="subpay_amount_non_negative"),
        ]

    def __str__(self) -> str:
        return f"{self.shop_id} {self.plan} {self.amount}"


class PlatformPricing(models.Model):
    """Single row (pk=1): monthly subscription price and the discount for paying several months at once."""

    monthly_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_3m = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    discount_6m = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    discount_1y = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    # Where shops send subscription money (shown on every invoice). Empty → online payment is hidden.
    pay_card_number = models.CharField(max_length=19, blank=True)
    pay_card_holder = models.CharField(max_length=100, blank=True)
    pay_details = models.TextField(max_length=1000, blank=True)  # bank account, INN, MFO, notes
    # Platform-wide Telegram bot switch (maintenance): off = the bot answers nobody, the Mini App closes.
    telegram_bot_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="platformpricing_singleton"),
            models.CheckConstraint(
                condition=models.Q(monthly_price__gte=0), name="platformpricing_price_gte_0"
            ),
            *[
                models.CheckConstraint(
                    condition=models.Q(**{f"{name}__gte": 0, f"{name}__lte": 90}),
                    name=f"platformpricing_{name}_range",
                )
                for name in ("discount_3m", "discount_6m", "discount_1y")
            ],
        ]

    def __str__(self) -> str:
        return f"{self.monthly_price}/oy"

    @classmethod
    def current(cls) -> "PlatformPricing":
        return cls.objects.get_or_create(pk=1)[0]
