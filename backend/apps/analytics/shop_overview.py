"""Everything the platform owner sees about one shop on its profile page (read-only)."""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Count, DecimalField, Max, Q, Sum
from django.db.models.functions import Coalesce

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.catalog.services import catalog_stats
from apps.core.roles import Role
from apps.customers.models import Customer
from apps.orders.models import Order

from . import services

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=20, decimal_places=2)
STAFF_ROLES = (Role.SHOP_ADMIN, Role.AGENT, Role.DRIVER)


def receivables(shop_id) -> dict:
    """Debt customers owe the shop and advances the shop holds (signed balance, one query)."""
    totals = Customer.objects.filter(shop_id=shop_id).aggregate(
        customers=Count("id"),
        active_customers=Count("id", filter=Q(is_active=True)),
        debtors=Count("id", filter=Q(balance__gt=0)),
        debt_total=Coalesce(Sum("balance", filter=Q(balance__gt=0)), ZERO, output_field=MONEY),
        advance_total=Coalesce(Sum("balance", filter=Q(balance__lt=0)), ZERO, output_field=MONEY),
    )
    totals["advance_total"] = -totals["advance_total"]
    return totals


def staff(shop_id) -> list[dict]:
    users = User.objects.filter(shop_id=shop_id, role__in=STAFF_ROLES).order_by(
        "role", "full_name", "username"
    )
    return [
        {
            "id": user.id,
            "username": user.username,
            "name": user.full_name or user.username,
            "role": user.role,
            "is_active": user.is_active,
            "last_login": user.last_login,
            "telegram_linked": user.telegram_chat_id is not None,
        }
        for user in users.only(
            "id", "username", "full_name", "role", "is_active", "last_login", "telegram_chat_id"
        )
    ]


def overview(shop, month: str | None) -> dict:
    shop_id = shop.id
    orders = Order.objects.filter(shop_id=shop_id).aggregate(total=Count("id"), last_at=Max("created_at"))
    recent = (
        Order.objects.filter(shop_id=shop_id)
        .select_related("customer", "created_by")
        .order_by("-created_at")[:10]
    )
    last_activity = (
        AuditLog.objects.filter(shop_id=shop_id)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    return {
        "summary": services.summary(shop_id, month),
        "monthly": services.monthly(shop_id, 6),
        "top_products": services.top_products(shop_id, month, 5),
        "top_customers": services.top_customers(shop_id, month, 5),
        "sources": services.sources(shop_id, month),
        "receivables": receivables(shop_id),
        "catalog": catalog_stats(shop_id),
        "orders_total": orders["total"],
        "last_order_at": orders["last_at"],
        "last_activity_at": last_activity,
        "recent_orders": list(recent),
        "staff": staff(shop_id),
        "telegram_enabled": shop.telegram_enabled,
    }
