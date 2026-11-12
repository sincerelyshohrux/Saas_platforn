"""Telegram Mini App sign-in: initData → the invited Customer of that shop → its CUSTOMER user → JWTs."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.core.authentication import TOKEN_VERSION_CLAIM
from apps.core.errors import AccessDenied
from apps.core.roles import Role
from apps.customers.models import Customer
from apps.debts.services import lock_customer
from apps.shops.models import Shop

from . import initdata
from .switch import require_enabled

NOT_INVITED = ("not_invited", "Siz bu do'konga ulanmagansiz. Do'kondan taklif havolasini so'rang.")


def tma_tokens(user: User) -> tuple[str, str]:
    """Mini App tokens: access 15 min, refresh 1 day (kept in memory by the webview, never in cookies)."""
    refresh = RefreshToken.for_user(user)
    refresh.set_exp(lifetime=timedelta(seconds=settings.TMA_REFRESH_LIFETIME_SECONDS))
    refresh[TOKEN_VERSION_CLAIM] = user.token_version
    refresh["tma"] = True
    access = refresh.access_token
    access.set_exp(lifetime=timedelta(seconds=settings.TMA_ACCESS_LIFETIME_SECONDS))
    return str(access), str(refresh)


def _check_shop(shop: Shop) -> None:
    require_enabled(shop)
    if not shop.is_active:
        raise AccessDenied("shop_blocked", "Do'kon vaqtincha ishlamayapti.")
    if not shop.is_subscription_active:
        raise AccessDenied("subscription_expired", "Do'kon vaqtincha buyurtma qabul qilmayapti.")


@transaction.atomic
def authenticate(init_data: str, shop_slug: str) -> tuple[User, Customer]:
    tg_user = initdata.validate(init_data)
    shop = Shop.objects.filter(slug=shop_slug).first()
    found = (
        shop
        and Customer.objects.filter(shop=shop, telegram_id=tg_user["id"]).values_list("id", flat=True).first()
    )
    if not found:
        raise AccessDenied(*NOT_INVITED)
    _check_shop(shop)
    customer = lock_customer(shop.id, found)
    if not customer.is_active or customer.telegram_id != tg_user["id"]:
        raise AccessDenied(*NOT_INVITED)
    username = (tg_user.get("username") or "")[:64]
    if username != customer.telegram_username:
        customer.telegram_username = username
        customer.save(update_fields=["telegram_username", "updated_at"])
    user = User.objects.filter(pk=customer.user_id).first() if customer.user_id else None
    if user is None:
        user = User(
            username=f"tg_{customer.id.hex}",
            role=Role.CUSTOMER,
            shop_id=shop.id,
            full_name=customer.name[:150],
            phone=customer.phone,
        )
        user.set_unusable_password()
        user.save()
        customer.user = user
        customer.save(update_fields=["user", "updated_at"])
    elif not user.is_active:
        raise AccessDenied(*NOT_INVITED)
    language = (tg_user.get("language_code") or "")[:2]
    if language in ("uz", "ru", "en") and user.language != language:
        user.language = language
        user.save(update_fields=["language", "updated_at"])
    return user, customer


def customer_of(user: User) -> Customer:
    """The Mini App user's own customer row; access ends the moment the shop unlinks Telegram."""
    customer = (
        Customer.objects.filter(user=user, shop_id=user.shop_id, is_active=True, telegram_id__isnull=False)
        .select_related("shop")
        .first()
    )
    if customer is None:
        raise AccessDenied(*NOT_INVITED)
    require_enabled(customer.shop)  # a running Mini App closes as soon as either switch goes off
    return customer


@transaction.atomic
def refresh(raw: str) -> tuple[str, str]:
    from rest_framework_simplejwt.exceptions import TokenError

    try:
        token = RefreshToken(raw)
    except TokenError as exc:
        raise AccessDenied("token_not_valid", "Sessiya tugagan. Mini ilovani qayta oching.") from exc
    user = User.objects.select_related("shop").filter(pk=token.get("user_id"), role=Role.CUSTOMER).first()
    if (
        user is None
        or not user.is_active
        or not token.get("tma")
        or token.get(TOKEN_VERSION_CLAIM) != user.token_version
    ):
        raise AccessDenied("token_not_valid", "Sessiya tugagan. Mini ilovani qayta oching.")
    customer_of(user)
    _check_shop(user.shop)
    token.blacklist()
    return tma_tokens(user)


@transaction.atomic
def unlink_customer(customer: Customer, actor, request=None) -> Customer:
    """Shop admin removes the Telegram link: Mini App access ends immediately (token_version bump)."""
    from apps.audit.services import record

    customer = lock_customer(customer.shop_id, customer.id)
    previous = customer.telegram_id
    customer.telegram_id = None
    customer.telegram_username = ""
    customer.save(update_fields=["telegram_id", "telegram_username", "updated_at"])
    if customer.user_id:
        user = User.objects.select_for_update(no_key=True).get(pk=customer.user_id)
        user.bump_token_version()
    record(
        "customer.telegram_unlinked",
        user=actor,
        obj=customer,
        old={"telegram_id": previous},
        request=request,
    )
    return customer
