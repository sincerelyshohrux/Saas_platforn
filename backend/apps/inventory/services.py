"""The ONLY place where Product.stock changes.

Every change writes an append-only StockMovement in the same transaction while the product row is
locked (SELECT … FOR UPDATE), so Product.stock always equals the sum of its movements.
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record
from apps.catalog.models import Product
from apps.core.errors import BusinessError
from apps.core.money import MoneyParseError, q3
from apps.core.units import validate_quantity

from .models import MovementKind, StockMovement

STOCK_ADD_MAX = Decimal("1000000")


@dataclass(frozen=True)
class StockChange:
    product_id: UUID
    delta: Decimal  # signed
    kind: str
    note: str = ""


def _format_qty(value: Decimal) -> str:
    text = f"{q3(value):f}".rstrip("0").rstrip(".")
    return text or "0"


def shortage_message(product: Product, needed: Decimal) -> str:
    return f"{product.code} {product.name}: kerak {_format_qty(needed)}, bor {_format_qty(product.stock)}"


@transaction.atomic
def apply_stock_changes(shop_id, changes: list[StockChange], *, user=None, order=None) -> dict[UUID, Product]:
    """Apply several signed changes atomically.

    - locks the products ordered by id (global lock order → no deadlocks);
    - several changes for one product are summed for the shortage check;
    - ALL shortages are collected and raised together as `insufficient_stock`.
    Returns {product_id: locked & updated Product}.
    """
    if not changes:
        return {}
    product_ids = sorted({change.product_id for change in changes})
    products = {
        p.id: p
        for p in Product.objects.select_for_update(no_key=True)
        .filter(shop_id=shop_id, id__in=product_ids)
        .order_by("id")
    }
    if len(products) != len(product_ids):
        raise NotFound()

    totals: dict[UUID, Decimal] = {}
    for change in changes:
        if change.delta == 0:
            raise ValidationError({"quantity": ["Miqdor 0 bo'lishi mumkin emas."]})
        totals[change.product_id] = totals.get(change.product_id, Decimal(0)) + change.delta

    shortages = [
        shortage_message(products[pid], -total)
        for pid, total in sorted(totals.items(), key=lambda item: products[item[0]].code)
        if products[pid].stock + total < 0
    ]
    if shortages:
        raise BusinessError(
            "insufficient_stock", "Omborda yetarli mahsulot yo'q.", fields={"items": shortages}
        )

    movements = []
    for change in changes:
        product = products[change.product_id]
        product.stock = q3(product.stock + change.delta)
        movements.append(
            StockMovement(
                shop_id=shop_id,
                product=product,
                kind=change.kind,
                quantity=q3(change.delta),
                balance_after=product.stock,
                note=change.note[:300],
                order=order,
                created_by=user,
            )
        )
    StockMovement.objects.bulk_create(movements)
    Product.objects.bulk_update(products.values(), ["stock", "updated_at"])
    return products


def change_stock(shop_id, product_id, delta: Decimal, kind: str, *, user=None, note: str = "") -> Product:
    return apply_stock_changes(shop_id, [StockChange(product_id, delta, kind, note)], user=user)[product_id]


def _active_product(user, product_id) -> Product:
    product = Product.objects.filter(shop_id=user.shop_id, id=product_id).first()
    if product is None:
        raise NotFound()
    if not product.is_active:
        raise ValidationError({"product_id": ["Mahsulot faol emas."]})
    return product


def _validated(quantity, unit: str, *, max_value: Decimal = STOCK_ADD_MAX) -> Decimal:
    try:
        return validate_quantity(quantity, unit, max_value=max_value)
    except MoneyParseError as exc:
        raise ValidationError({"quantity": [str(exc)]}) from exc


@transaction.atomic
def add_stock(user, product_id, quantity, note: str = "", request=None) -> Product:
    product = _active_product(user, product_id)
    qty = _validated(quantity, product.unit)
    product = change_stock(user.shop_id, product.id, qty, MovementKind.IN, user=user, note=note)
    return product


@transaction.atomic
def adjust_stock(user, product_id, quantity, reason: str, request=None) -> Product:
    """Signed manual correction (inventory count, damage, write-off). Reason is required and audited."""
    product = _active_product(user, product_id)
    raw = Decimal(str(quantity))
    if raw == 0:
        raise ValidationError({"quantity": ["Miqdor 0 bo'lishi mumkin emas."]})
    magnitude = _validated(abs(raw), product.unit)
    delta = magnitude if raw > 0 else -magnitude
    old_stock = product.stock
    product = change_stock(user.shop_id, product.id, delta, MovementKind.ADJUST, user=user, note=reason)
    record(
        "stock.adjusted",
        user=user,
        obj=product,
        old={"stock": old_stock},
        new={"stock": product.stock, "delta": delta, "reason": reason},
        request=request,
    )
    return product
