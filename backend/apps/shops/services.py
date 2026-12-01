from decimal import Decimal

from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User
from apps.accounts.passwords import generate_temp_password
from apps.accounts.services import reset_password
from apps.audit.services import record
from apps.core.roles import Role

from . import pricing
from .models import PlatformPricing, Shop, SubscriptionPayment, SubscriptionPlan

MAP_CACHE_KEY = "admin:shops:map"
AUDITED_FIELDS = (
    "name",
    "phone",
    "region",
    "address",
    "latitude",
    "longitude",
    "debt_term_days",
    "debt_reminders_enabled",
    "daily_report_enabled",
)

PERIODS = {
    SubscriptionPlan.MONTH_1: relativedelta(months=1),
    SubscriptionPlan.MONTH_3: relativedelta(months=3),
    SubscriptionPlan.MONTH_6: relativedelta(months=6),
    SubscriptionPlan.YEAR_1: relativedelta(years=1),
}


def invalidate_map_cache() -> None:
    transaction.on_commit(lambda: cache.delete(MAP_CACHE_KEY))


def _snapshot(shop: Shop) -> dict:
    return {field: getattr(shop, field) for field in AUDITED_FIELDS}


@transaction.atomic
def create_shop(actor: User, data: dict, request=None) -> tuple[Shop, User, str]:
    """Create the shop, its SHOP_ADMIN and the trial record in one transaction.

    The temporary password is returned once and stored only as a hash.
    """
    now = timezone.now()
    shop = Shop.objects.create(
        name=data["name"].strip(),
        slug=data["slug"],
        phone=data.get("phone", ""),
        region=data.get("region", ""),
        address=data.get("address", ""),
        latitude=data.get("latitude"),
        longitude=data.get("longitude"),
        plan_expires_at=now + relativedelta(days=settings.SHOP_TRIAL_DAYS),
    )
    temp_password = generate_temp_password()
    admin = User(
        username=data["username"],
        full_name=data.get("full_name", "").strip(),
        role=Role.SHOP_ADMIN,
        shop=shop,
        phone=data.get("phone", ""),
        must_change_password=True,
    )
    admin.set_password(temp_password)
    admin.save()

    SubscriptionPayment.objects.create(
        shop=shop,
        plan=SubscriptionPlan.TRIAL,
        amount=Decimal("0.00"),
        period_start=now,
        period_end=shop.plan_expires_at,
        paid_at=now,
        note="Sinov muddati",
        created_by=actor,
    )
    record(
        "shop.created",
        user=actor,
        shop=shop,
        obj=shop,
        new={**_snapshot(shop), "slug": shop.slug, "admin_username": admin.username},
        request=request,
    )
    invalidate_map_cache()
    return shop, admin, temp_password


@transaction.atomic
def update_shop(shop: Shop, data: dict, actor: User, request=None) -> Shop:
    shop = Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)
    old = _snapshot(shop)
    for field in AUDITED_FIELDS:
        if field in data:
            value = data[field]
            setattr(shop, field, value.strip() if isinstance(value, str) else value)
    shop.save()
    new = _snapshot(shop)
    changed_old = {k: v for k, v in old.items() if new[k] != v}
    if changed_old:
        record(
            "shop.updated",
            user=actor,
            shop=shop,
            obj=shop,
            old=changed_old,
            new={k: new[k] for k in changed_old},
            request=request,
        )
        invalidate_map_cache()
    return shop


@transaction.atomic
def toggle_active(shop: Shop, actor: User, request=None) -> Shop:
    shop = Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)
    shop.is_active = not shop.is_active
    shop.save(update_fields=["is_active", "updated_at"])
    record(
        "shop.unblocked" if shop.is_active else "shop.blocked",
        user=actor,
        shop=shop,
        obj=shop,
        old={"is_active": not shop.is_active},
        new={"is_active": shop.is_active},
        request=request,
    )
    invalidate_map_cache()
    return shop


@transaction.atomic
def extend_subscription(
    shop: Shop,
    *,
    period: str,
    amount: Decimal | None,
    actor: User,
    method: str = "",
    note: str = "",
    request=None,
) -> Shop:
    """Extend from the later of now and the current end. 'unlimited' sets plan_expires_at = NULL.

    amount=None → the price list amount (monthly price × months − multi-month discount). The price list
    used is stored on the payment either way, so later price changes never rewrite history.
    """
    shop = Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)
    list_amount = discount = None
    if period in pricing.MONTHS:
        offer = pricing.quote(
            PlatformPricing.current().monthly_price,
            period,
            pricing.discount_for(PlatformPricing.current(), period),
        )
        list_amount, discount = offer.list_price, offer.discount_percent
        if amount is None:
            amount = offer.price
    if amount is None:  # unlimited has no list price: the owner types the agreed sum (0 if omitted)
        amount = Decimal("0.00")
    now = timezone.now()
    old_end = shop.plan_expires_at
    start = max(now, old_end) if old_end is not None else now
    new_end = None if period == SubscriptionPlan.UNLIMITED else start + PERIODS[period]

    shop.plan_expires_at = new_end
    shop.save(update_fields=["plan_expires_at", "updated_at"])
    SubscriptionPayment.objects.create(
        shop=shop,
        plan=period,
        amount=amount,
        period_start=start,
        period_end=new_end,
        paid_at=now,
        method=method,
        note=note,
        list_amount=list_amount,
        discount_percent=discount,
        created_by=actor,
    )
    record(
        "shop.subscription_extended",
        user=actor,
        shop=shop,
        obj=shop,
        old={"plan_expires_at": old_end},
        new={"plan_expires_at": new_end, "period": period, "amount": amount},
        request=request,
    )
    return shop


@transaction.atomic
def gift_days(shop: Shop, *, days: int, actor: User, note: str = "", request=None) -> Shop:
    """Free extension (bonus) by the platform owner: recorded as a 0-sum 'gift' payment."""
    shop = Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)
    if shop.plan_expires_at is None:
        raise ValidationError({"days": ["Do'kon obunasi cheksiz."]})
    now = timezone.now()
    old_end = shop.plan_expires_at
    start = max(now, old_end)
    shop.plan_expires_at = start + relativedelta(days=days)
    shop.save(update_fields=["plan_expires_at", "updated_at"])
    SubscriptionPayment.objects.create(
        shop=shop,
        plan=SubscriptionPlan.GIFT,
        amount=Decimal("0.00"),
        period_start=start,
        period_end=shop.plan_expires_at,
        paid_at=now,
        gift_days=days,
        note=note,
        created_by=actor,
    )
    record(
        "shop.subscription_gift",
        user=actor,
        shop=shop,
        obj=shop,
        old={"plan_expires_at": old_end},
        new={"plan_expires_at": shop.plan_expires_at, "days": days},
        request=request,
    )
    return shop


PRICING_FIELDS = (
    "monthly_price",
    "discount_3m",
    "discount_6m",
    "discount_1y",
    "pay_card_number",
    "pay_card_holder",
    "pay_details",
)


@transaction.atomic
def update_pricing(data: dict, actor: User, request=None) -> PlatformPricing:
    current = PlatformPricing.objects.select_for_update().get_or_create(pk=1)[0]
    old = {name: getattr(current, name) for name in PRICING_FIELDS}
    for name, value in data.items():
        setattr(current, name, value)
    current.updated_by = actor
    current.save()
    changed = {k: getattr(current, k) for k in PRICING_FIELDS if getattr(current, k) != old[k]}
    if changed:
        record(
            "platform.pricing_updated",
            user=actor,
            obj=current,
            old={k: old[k] for k in changed},
            new=changed,
            request=request,
        )
    return current


def shop_admin_of(shop: Shop) -> User:
    admin = User.objects.filter(shop=shop, role=Role.SHOP_ADMIN).order_by("created_at").first()
    if admin is None:
        raise NotFound()
    return admin


def reset_shop_admin_password(shop: Shop, actor: User, request=None) -> str:
    return reset_password(shop_admin_of(shop), actor, request=request)
