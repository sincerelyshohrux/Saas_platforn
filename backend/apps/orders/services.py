"""Orders: preview, create, edit, status changes, cancel and returns.

Every write is ONE transaction. Lock order (docs/PROMPT.md §3.7):
order row (edits/returns) → customer → products by id → bonus rules by id → order counter (last).
Stock, customer balance and bonus budgets change only through their own services
(inventory.apply_stock_changes, debts.add_debt_entry, bonuses.commit_plan / release_applications).
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import partial
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.analytics.pipeline import mark_dirty, tashkent_date
from apps.audit.services import record
from apps.bonuses import engine
from apps.bonuses import services as bonus_services
from apps.bonuses.models import BonusApplication
from apps.catalog.models import Product
from apps.core.errors import BusinessError
from apps.core.money import MoneyParseError, q2, q3
from apps.core.roles import Role
from apps.core.units import is_fractional, validate_quantity
from apps.customers.models import Customer
from apps.debts.models import DebtKind
from apps.debts.services import add_debt_entry, lock_customer
from apps.inventory.models import MovementKind
from apps.inventory.services import StockChange, apply_stock_changes, shortage_message

from .events import order_created
from .models import (
    Order,
    OrderCounter,
    OrderItem,
    OrderReturn,
    OrderReturnItem,
    OrderSource,
    OrderStatus,
    ReturnMode,
)

MAX_LINES = 200
MAX_QTY = Decimal("100000")
ZERO = Decimal("0")
ZERO2 = Decimal("0.00")

TRANSITIONS: dict[str, set[str]] = {
    OrderStatus.NEW: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.DELIVERED, OrderStatus.CANCELLED},
    OrderStatus.IN_DELIVERY: set(),  # driven by the delivery module (phase 8)
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


# ---------------------------------------------------------------------------------------------- input


def source_for(user) -> str:
    if user.role == Role.CUSTOMER:
        return OrderSource.TELEGRAM
    return OrderSource.AGENT if user.role == Role.AGENT else OrderSource.ADMIN


def merge_items(items: list[dict]) -> OrderedDict[UUID, Decimal]:
    """[{product_id, quantity}] → {product_id: total quantity} keeping the first-seen order."""
    if not items:
        raise ValidationError({"items": ["Kamida bitta mahsulot qo'shing."]})
    if len(items) > MAX_LINES:
        raise ValidationError({"items": [f"Ko'pi bilan {MAX_LINES} ta qator."]})
    merged: OrderedDict[UUID, Decimal] = OrderedDict()
    for item in items:
        try:
            quantity = Decimal(str(item["quantity"]))
        except (InvalidOperation, KeyError) as exc:
            raise ValidationError({"items": ["Miqdor noto'g'ri."]}) from exc
        if not quantity.is_finite() or quantity <= 0:
            raise ValidationError({"items": ["Miqdor 0 dan katta bo'lishi kerak."]})
        merged[item["product_id"]] = merged.get(item["product_id"], ZERO) + quantity
    return merged


def _load_products(shop_id, ids, *, lock: bool, require_active: set | None = None) -> dict[UUID, Product]:
    """Products of the shop by id (locked in id order when `lock`). Unknown id → 404.

    `require_active`: ids that must be active (new order lines); old lines of an edited order may refer
    to products deactivated since.
    """
    queryset = Product.objects.filter(shop_id=shop_id, id__in=list(ids))
    if lock:
        queryset = queryset.select_for_update(no_key=True).order_by("id")
    products = {product.id: product for product in queryset}
    if len(products) != len(set(ids)):
        raise NotFound()
    inactive = [
        f"{products[pid].code} {products[pid].name}: faol emas"
        for pid in (require_active or ())
        if not products[pid].is_active
    ]
    if inactive:
        raise ValidationError({"items": inactive})
    return products


def _validate_quantities(merged: dict[UUID, Decimal], products: dict[UUID, Product]) -> dict[UUID, Decimal]:
    errors, clean = [], {}
    for pid, quantity in merged.items():
        product = products[pid]
        try:
            clean[pid] = validate_quantity(quantity, product.unit, max_value=MAX_QTY)
        except MoneyParseError as exc:
            errors.append(f"{product.code} {product.name}: {exc}")
    if errors:
        raise ValidationError({"items": errors})
    return clean


@dataclass
class CartLine:
    product: Product
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    bonus_qty: Decimal = ZERO


@dataclass
class Cart:
    lines: list[CartLine]
    plan: bonus_services.BonusPlan
    total: Decimal = ZERO2

    def needs(self) -> dict[UUID, Decimal]:
        return {line.product.id: line.quantity + line.bonus_qty for line in self.lines}


def _cart(shop_id, merged, products, *, lock: bool) -> Cart:
    plan = bonus_services.plan_bonuses(
        shop_id, [(products[pid], qty) for pid, qty in merged.items()], lock=lock
    )
    lines = [
        CartLine(
            product=products[pid],
            quantity=qty,
            unit_price=products[pid].price,
            line_total=q2(products[pid].price * qty),
            bonus_qty=plan.bonus_for(pid),
        )
        for pid, qty in merged.items()
    ]
    return Cart(lines=lines, plan=plan, total=q2(sum((line.line_total for line in lines), ZERO2)))


def _check_stock(products: dict[UUID, Product], needs: dict[UUID, Decimal], returning=None) -> None:
    """Main + bonus quantity together, all shortages at once. `returning`: stock that an edit gives back."""
    returning = returning or {}
    shortages = [
        shortage_message(products[pid], need - returning.get(pid, ZERO))
        for pid, need in sorted(needs.items(), key=lambda item: products[item[0]].code)
        if products[pid].stock + returning.get(pid, ZERO) < need
    ]
    if shortages:
        raise BusinessError(
            "insufficient_stock", "Omborda yetarli mahsulot yo'q.", fields={"items": shortages}
        )


def _paid(value, total: Decimal) -> Decimal:
    paid = q2(value or 0)
    if paid < 0:
        raise ValidationError({"paid_amount": ["To'lov manfiy bo'lishi mumkin emas."]})
    if paid > total:
        raise ValidationError({"paid_amount": [f"To'lov buyurtma summasidan ({total:f}) oshmasin."]})
    return paid


def _check_credit_limit(user, customer: Customer, balance_after: Decimal, allow_over: bool) -> None:
    """Refuse an order that leaves the customer owing more than their credit limit.

    Only a growing debt is checked (paying down an old debt is always fine). A shop admin may confirm
    it with `allow_over_limit`; agents and Mini App customers cannot."""
    limit = customer.credit_limit
    if limit is None or balance_after <= limit or balance_after <= customer.balance:
        return
    if allow_over and user.role == Role.SHOP_ADMIN:
        return
    from .receipt import money

    if user.role == Role.CUSTOMER:
        message = "Nasiya limitingiz yetmaydi. Do'kon bilan bog'laning."
    elif user.role == Role.SHOP_ADMIN:
        message = (
            f"Nasiya limiti oshadi: limit {money(limit)}, buyurtmadan keyin qarz {money(balance_after)}."
        )
    else:
        message = (
            f"Mijozning nasiya limiti ({money(limit)}) oshib ketadi. "
            "To'lovni oshiring yoki admin bilan bog'laning."
        )
    raise BusinessError(
        "credit_limit_exceeded",
        message,
        fields={"paid_amount": [message]},
        status_code=409,
    )


def _active_customer(user, customer_id, *, lock: bool) -> Customer:
    if lock:
        customer = lock_customer(user.shop_id, customer_id)
    else:
        customer = Customer.objects.filter(shop_id=user.shop_id, id=customer_id).first()
        if customer is None:
            raise NotFound()
    if not customer.is_active:
        raise ValidationError({"customer_id": ["Mijoz faol emas."]})
    return customer


# ---------------------------------------------------------------------------------------------- preview


def preview(user, items: list[dict], customer_id=None) -> dict:
    """Cart preview: prices, bonus per line, stock shortage, total. Writes nothing."""
    merged = merge_items(items)
    products = _load_products(user.shop_id, merged.keys(), lock=False, require_active=set(merged))
    merged = _validate_quantities(merged, products)
    cart = _cart(user.shop_id, merged, products, lock=False)
    customer = _active_customer(user, customer_id, lock=False) if customer_id else None
    return {
        "lines": [
            {
                "product_id": line.product.id,
                "code": line.product.code,
                "name": line.product.name,
                "unit": line.product.unit,
                "quantity": line.quantity,
                "unit_price": line.unit_price,
                "line_total": line.line_total,
                "bonus_qty": line.bonus_qty,
                "stock": line.product.stock,
                "shortage": max(ZERO, line.quantity + line.bonus_qty - line.product.stock),
            }
            for line in cart.lines
        ],
        "total": cart.total,
        "customer_balance": customer.balance if customer else None,
        "customer_credit_limit": customer.credit_limit if customer else None,
    }


# ---------------------------------------------------------------------------------------------- create


def _next_number(shop_id) -> int:
    OrderCounter.objects.bulk_create([OrderCounter(shop_id=shop_id)], ignore_conflicts=True)
    counter = OrderCounter.objects.select_for_update().get(shop_id=shop_id)
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return counter.last_number


def _write_items(order: Order, cart: Cart) -> list[OrderItem]:
    rows: list[OrderItem] = []
    for line in cart.lines:
        product = line.product
        common = {
            "order": order,
            "shop_id": order.shop_id,
            "product": product,
            "product_code": product.code,
            "product_name": product.name,
            "unit": product.unit,
            "unit_cost": product.cost_price,
        }
        rows.append(
            OrderItem(
                **common,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_total=line.line_total,
                position=len(rows),
            )
        )
        if line.bonus_qty > 0:
            rows.append(
                OrderItem(
                    **common,
                    quantity=line.bonus_qty,
                    unit_price=ZERO2,
                    line_total=ZERO2,
                    is_bonus=True,
                    position=len(rows),
                )
            )
    return OrderItem.objects.bulk_create(rows)


def _sale_changes(cart: Cart, number: int) -> list[StockChange]:
    note = f"Buyurtma #{number}"
    changes = [StockChange(line.product.id, -line.quantity, MovementKind.SALE, note) for line in cart.lines]
    changes += [
        StockChange(line.product.id, -line.bonus_qty, MovementKind.BONUS, note)
        for line in cart.lines
        if line.bonus_qty > 0
    ]
    return changes


def _items_snapshot(order: Order) -> list[dict]:
    return [
        {
            "code": item.product_code,
            "quantity": item.quantity,
            "price": item.unit_price,
            "bonus": item.is_bonus,
        }
        for item in order.items.all()
    ]


@transaction.atomic
def create_order(user, data: dict, request=None) -> Order:
    customer = _active_customer(user, data["customer_id"], lock=True)
    merged = merge_items(data["items"])
    products = _load_products(user.shop_id, merged.keys(), lock=True, require_active=set(merged))
    merged = _validate_quantities(merged, products)
    cart = _cart(user.shop_id, merged, products, lock=True)
    paid = _paid(data.get("paid_amount"), cart.total)
    _check_stock(products, cart.needs())
    _check_credit_limit(
        user, customer, customer.balance + cart.total - paid, bool(data.get("allow_over_limit"))
    )

    # Queue the stats day BEFORE the counter lock so the hot counter row is never held while waiting.
    sale_day = tashkent_date(timezone.now())
    mark_dirty(user.shop_id, sale_day)
    number = _next_number(user.shop_id)
    previous = customer.balance
    order = Order.objects.create(
        shop_id=user.shop_id,
        number=number,
        customer=customer,
        created_by=user,
        source=source_for(user),
        comment=(data.get("comment") or "")[:500],
        # Delivery point sent by the customer from the Telegram Mini App (empty for staff orders).
        latitude=data.get("latitude"),
        longitude=data.get("longitude"),
        location_accuracy=data.get("location_accuracy"),
        address=(data.get("address") or "")[:300],
        total=cart.total,
        paid_amount=paid,
        debt_amount=cart.total - paid,
        previous_balance=previous,
        new_balance=previous,
    )
    _write_items(order, cart)
    apply_stock_changes(user.shop_id, _sale_changes(cart, number), user=user, order=order)
    bonus_services.commit_plan(cart.plan, user=user, request=request, order=order)
    note = f"Buyurtma #{number}"
    if cart.total > 0:
        add_debt_entry(customer, DebtKind.SALE, cart.total, user=user, note=note, order=order)
    if paid > 0:
        add_debt_entry(customer, DebtKind.PAYMENT, paid, user=user, note=note, order=order)
    order.new_balance = customer.balance
    order.save(update_fields=["new_balance", "updated_at"])
    customer.last_order_at = order.created_at
    customer.save(update_fields=["last_order_at", "updated_at"])
    if tashkent_date(order.created_at) != sale_day:  # crossed midnight between the two calls
        mark_dirty(order.shop_id, tashkent_date(order.created_at))
    # Dashboard push + Telegram notification, only once the order is really committed.
    transaction.on_commit(partial(order_created, order.id))
    record(
        "order.created",
        user=user,
        obj=order,
        new={"number": number, "total": cart.total, "paid": paid, "items": _items_snapshot(order)},
        request=request,
    )
    return order


# ---------------------------------------------------------------------------------------------- access


@transaction.atomic
def create_telegram_order(user, customer: Customer, data: dict, request=None) -> Order:
    """Mini App order: the customer's own, unpaid, with the delivery point they chose on the map.

    If the customer has no pin yet, that point becomes their pin (used by delivery planning)."""
    order = create_order(
        user,
        {
            "customer_id": customer.id,
            "items": data["items"],
            "paid_amount": 0,
            "comment": data.get("comment") or "",
            "latitude": data["latitude"],
            "longitude": data["longitude"],
            "location_accuracy": data.get("accuracy"),
            "address": data.get("address") or "",
        },
        request,
    )
    if customer.latitude is None:
        changes = {
            "latitude": data["latitude"],
            "longitude": data["longitude"],
            "location_accuracy": data.get("accuracy"),
            "updated_at": timezone.now(),
        }
        if not customer.address and data.get("address"):
            changes["address"] = data["address"][:300]
        Customer.objects.filter(pk=customer.pk).update(**changes)
    return order


def visible_orders(user):
    queryset = Order.objects.filter(shop_id=user.shop_id)
    if user.role == Role.AGENT:
        queryset = queryset.filter(created_by=user)
    elif user.role == Role.CUSTOMER:
        queryset = queryset.filter(customer__user=user)
    elif user.role != Role.SHOP_ADMIN:
        queryset = queryset.none()
    return queryset


def _lock_order(user, order_id) -> Order:
    order = visible_orders(user).select_for_update(no_key=True, of=("self",)).filter(id=order_id).first()
    if order is None:
        raise NotFound()
    return order


# ---------------------------------------------------------------------------------------------- edit


@transaction.atomic
def edit_order(user, order_id, data: dict, request=None) -> Order:
    """Status `new` only. Reverse the old effects and apply the new ones, keeping the number."""
    order = _lock_order(user, order_id)
    if order.status != OrderStatus.NEW:
        raise BusinessError("order_not_editable", "Faqat yangi buyurtmani o'zgartirish mumkin.")
    customer = lock_customer(user.shop_id, order.customer_id)
    old_items = list(order.items.all())
    old_snapshot = _items_snapshot(order)
    merged = (
        merge_items(data["items"])
        if "items" in data
        else OrderedDict((item.product_id, item.quantity) for item in old_items if not item.is_bonus)
    )
    product_ids = set(merged) | {item.product_id for item in old_items}
    new_ids = set(merged) - {item.product_id for item in old_items if not item.is_bonus}
    products = _load_products(user.shop_id, product_ids, lock=True, require_active=new_ids)
    merged = _validate_quantities(merged, products)

    # Lock every rule that can matter (old and new products) before touching budgets.
    bonus_services.load_rules(
        user.shop_id, product_ids, category_ids={p.category_id for p in products.values()}, lock=True
    )
    old_applications = list(BonusApplication.objects.filter(order=order))
    bonus_services.release_applications(old_applications)
    BonusApplication.objects.filter(order=order).delete()

    cart = _cart(user.shop_id, merged, products, lock=True)
    paid = _paid(data.get("paid_amount", order.paid_amount), cart.total)
    returning: dict[UUID, Decimal] = {}
    for item in old_items:
        returning[item.product_id] = returning.get(item.product_id, ZERO) + item.quantity
    _check_stock(products, cart.needs(), returning)
    balance_after = customer.balance - (order.total - order.paid_amount) + (cart.total - paid)
    _check_credit_limit(user, customer, balance_after, bool(data.get("allow_over_limit")))

    note = f"Buyurtma #{order.number} o'zgartirildi"
    changes = [
        StockChange(item.product_id, item.quantity, MovementKind.CANCEL, note) for item in old_items
    ] + _sale_changes(cart, order.number)
    apply_stock_changes(user.shop_id, changes, user=user, order=order)
    order.items.all().delete()
    _write_items(order, cart)
    bonus_services.commit_plan(cart.plan, user=user, request=request, order=order)

    # The reversal below can pass through a zero balance, which clears the due date, and the new sale then
    # sets a fresh one. An edit is not a new debt: a customer who still owes keeps the old date.
    due_before, reminded_before = customer.debt_due_date, customer.debt_reminded_on
    if order.total > 0:
        add_debt_entry(customer, DebtKind.SALE_REVERSAL, order.total, user=user, note=note, order=order)
    if cart.total > 0:
        add_debt_entry(customer, DebtKind.SALE, cart.total, user=user, note=note, order=order)
    delta = paid - order.paid_amount
    if delta > 0:
        add_debt_entry(customer, DebtKind.PAYMENT, delta, user=user, note=note, order=order)
    elif delta < 0:
        add_debt_entry(customer, DebtKind.REFUND, -delta, user=user, note=note, order=order)
    if customer.balance > 0 and due_before is not None and customer.debt_due_date != due_before:
        customer.debt_due_date, customer.debt_reminded_on = due_before, reminded_before
        customer.save(update_fields=["debt_due_date", "debt_reminded_on", "updated_at"])

    old = {"total": order.total, "paid": order.paid_amount, "comment": order.comment, "items": old_snapshot}
    order.total = cart.total
    order.paid_amount = paid
    order.debt_amount = cart.total - paid
    if "comment" in data:
        order.comment = (data.get("comment") or "")[:500]
    order.new_balance = customer.balance
    order.save()
    mark_dirty(order.shop_id, tashkent_date(order.created_at))
    record(
        "order.updated",
        user=user,
        obj=order,
        old=old,
        new={"total": order.total, "paid": paid, "comment": order.comment, "items": _items_snapshot(order)},
        request=request,
    )
    return order


# ---------------------------------------------------------------------------------------------- status


def _cancel(order: Order, user) -> None:
    customer = lock_customer(order.shop_id, order.customer_id)
    items = list(order.items.all())
    note = f"Buyurtma #{order.number} bekor qilindi"
    changes = [
        StockChange(item.product_id, item.quantity - item.returned_quantity, MovementKind.CANCEL, note)
        for item in items
        if item.quantity - item.returned_quantity > 0
    ]
    product_ids = {item.product_id for item in items}
    _load_products(order.shop_id, product_ids, lock=True)
    applications = list(BonusApplication.objects.filter(order=order))
    bonus_services.release_applications(applications)
    apply_stock_changes(order.shop_id, changes, user=user, order=order)
    if order.total > 0:
        add_debt_entry(customer, DebtKind.SALE_REVERSAL, order.total, user=user, note=note, order=order)
    order.new_balance = customer.balance
    order.cancelled_at = timezone.now()
    from apps.delivery.services import release_order

    release_order(order)
    mark_dirty(order.shop_id, tashkent_date(order.created_at))


@transaction.atomic
def change_status(user, order_id, status: str, request=None) -> Order:
    order = _lock_order(user, order_id)
    old = order.status
    if status not in TRANSITIONS.get(old, set()):
        raise BusinessError(
            "invalid_transition",
            "Bu holatga o'tkazib bo'lmaydi.",
            fields={"status": [f"{old} → {status} mumkin emas."]},
        )
    now = timezone.now()
    if status == OrderStatus.CANCELLED:
        _cancel(order, user)
    elif status == OrderStatus.CONFIRMED:
        order.confirmed_at = now
    elif status == OrderStatus.DELIVERED:
        order.delivered_at = now
    order.status = status
    order.save()
    record(
        "order.status_changed",
        user=user,
        obj=order,
        old={"status": old},
        new={"status": status},
        request=request,
    )
    return order


# ---------------------------------------------------------------------------------------------- returns


@dataclass
class ReturnLine:
    item: OrderItem
    quantity: Decimal
    value: Decimal


@dataclass
class ExcessBonus:
    product_id: UUID
    product_name: str
    bonus_item: OrderItem
    quantity: Decimal
    unit_price: Decimal
    applications: list[BonusApplication] = field(default_factory=list)


def _recomputed_bonus(applications: list[BonusApplication], remaining: Decimal, whole: bool) -> Decimal:
    """Bonus the customer would get for `remaining` with the SAME tiers as at sale time (no budget)."""
    tiers = {}
    for application in applications:
        key = (application.buy_qty, application.bonus_qty_per_time, application.is_repeatable)
        tiers[key] = engine.RuleView(
            id=application.id,
            product_id=application.product_id,
            buy_qty=application.buy_qty,
            bonus_qty=application.bonus_qty_per_time,
            is_repeatable=application.is_repeatable,
        )
    total, _ = engine.calculate_bonus(remaining, list(tiers.values()), whole=whole)
    return total


def _plan_return(order: Order, requested: list[dict]) -> tuple[list[ReturnLine], list[ExcessBonus]]:
    items = {item.id: item for item in order.items.all()}
    quantities: OrderedDict[UUID, Decimal] = OrderedDict()
    for row in requested:
        item = items.get(row["order_item_id"])
        if item is None or item.is_bonus:
            raise ValidationError({"items": ["Buyurtma qatori topilmadi."]})
        try:
            qty = Decimal(str(row["quantity"]))
        except InvalidOperation as exc:
            raise ValidationError({"items": ["Miqdor noto'g'ri."]}) from exc
        quantities[item.id] = quantities.get(item.id, ZERO) + qty
    if not quantities:
        raise ValidationError({"items": ["Qaytariladigan mahsulotni tanlang."]})

    lines, errors = [], []
    for item_id, qty in quantities.items():
        item = items[item_id]
        available = item.quantity - item.returned_quantity
        try:
            qty = validate_quantity(qty, item.unit, max_value=MAX_QTY)
        except MoneyParseError as exc:
            errors.append(f"{item.product_code} {item.product_name}: {exc}")
            continue
        if qty > available:
            errors.append(f"{item.product_code} {item.product_name}: ko'pi bilan {q3(available):f}")
            continue
        lines.append(ReturnLine(item=item, quantity=qty, value=q2(item.unit_price * qty)))
    if errors:
        raise ValidationError({"items": errors})

    bonus_items = {item.product_id: item for item in items.values() if item.is_bonus}
    applications: dict[UUID, list[BonusApplication]] = {}
    for application in BonusApplication.objects.filter(order=order).order_by("rule_id"):
        applications.setdefault(application.product_id, []).append(application)
    excess: list[ExcessBonus] = []
    for line in lines:
        bonus_item = bonus_items.get(line.item.product_id)
        if bonus_item is None:
            continue
        remaining = line.item.quantity - line.item.returned_quantity - line.quantity
        whole = not is_fractional(line.item.unit)
        allowed = _recomputed_bonus(applications.get(line.item.product_id, []), remaining, whole)
        settled = bonus_item.returned_quantity + bonus_item.charged_quantity
        extra = bonus_item.quantity - settled - allowed
        if extra > 0:
            excess.append(
                ExcessBonus(
                    product_id=line.item.product_id,
                    product_name=line.item.product_name,
                    bonus_item=bonus_item,
                    quantity=extra,
                    unit_price=line.item.unit_price,
                    applications=applications.get(line.item.product_id, []),
                )
            )
    return lines, excess


def preview_return(user, order_id, items: list[dict]) -> dict:
    order = visible_orders(user).filter(id=order_id).first()
    if order is None:
        raise NotFound()
    if order.status != OrderStatus.DELIVERED:
        raise BusinessError("order_not_returnable", "Faqat yetkazilgan buyurtmadan qaytarish mumkin.")
    lines, excess = _plan_return(order, items)
    value = q2(sum((line.value for line in lines), ZERO2))
    return {
        "lines": [
            {
                "order_item_id": line.item.id,
                "product_id": line.item.product_id,
                "product_name": line.item.product_name,
                "unit": line.item.unit,
                "quantity": line.quantity,
                "unit_price": line.item.unit_price,
                "value": line.value,
            }
            for line in lines
        ],
        "excess_bonus": [
            {
                "product_id": row.product_id,
                "product_name": row.product_name,
                "quantity": row.quantity,
                "unit_price": row.unit_price,
                "charge_value": q2(row.unit_price * row.quantity),
            }
            for row in excess
        ],
        "value": value,
    }


@transaction.atomic
def create_return(user, order_id, data: dict, request=None) -> OrderReturn:
    order = _lock_order(user, order_id)
    if order.status != OrderStatus.DELIVERED:
        raise BusinessError("order_not_returnable", "Faqat yetkazilgan buyurtmadan qaytarish mumkin.")
    customer = lock_customer(order.shop_id, order.customer_id)
    lines, excess = _plan_return(order, data["items"])
    _load_products(order.shop_id, {line.item.product_id for line in lines}, lock=True)

    modes = {row["product_id"]: row["mode"] for row in data.get("excess_bonus") or []}
    missing = [row.product_name for row in excess if row.product_id not in modes]
    if missing:
        raise ValidationError(
            {
                "excess_bonus": [
                    f"Ortiqcha bonus uchun tanlang (qaytarish yoki haqini olish): {', '.join(missing)}"
                ]
            }
        )

    number = order.returns.count() + 1
    value = q2(sum((line.value for line in lines), ZERO2))
    charged = q2(
        sum(
            (
                q2(row.unit_price * row.quantity)
                for row in excess
                if modes[row.product_id] == ReturnMode.CHARGE
            ),
            ZERO2,
        )
    )
    order_return = OrderReturn.objects.create(
        shop_id=order.shop_id,
        order=order,
        number=number,
        created_by=user,
        reason=(data.get("reason") or "")[:300],
        total_value=value,
        charged_bonus_value=charged,
    )
    note = f"Buyurtma #{order.number} qaytarish {number}"
    changes, return_items = [], []
    for line in lines:
        changes.append(StockChange(line.item.product_id, line.quantity, MovementKind.RETURN, note))
        return_items.append(
            OrderReturnItem(
                order_return=order_return, order_item=line.item, quantity=line.quantity, value=line.value
            )
        )
        line.item.returned_quantity += line.quantity
    for row in excess:
        mode = modes[row.product_id]
        item = row.bonus_item
        if mode == ReturnMode.RETURN:
            changes.append(StockChange(row.product_id, row.quantity, MovementKind.RETURN, note + " (bonus)"))
            item.returned_quantity += row.quantity
            row_value = ZERO2
        else:
            item.charged_quantity += row.quantity
            row_value = q2(row.unit_price * row.quantity)
        return_items.append(
            OrderReturnItem(
                order_return=order_return,
                order_item=item,
                quantity=row.quantity,
                is_bonus=True,
                mode=mode,
                value=row_value,
            )
        )
        # Budget goes back to the rules that granted this product's bonus.
        left, amounts = row.quantity, {}
        for application in row.applications:
            take = min(left, application.bonus_qty - application.released_qty)
            if take > 0:
                amounts[application.id] = take
                left -= take
        bonus_services.release_applications(row.applications, amounts)

    OrderItem.objects.bulk_update(
        [line.item for line in lines] + [row.bonus_item for row in excess],
        ["returned_quantity", "charged_quantity"],
    )
    OrderReturnItem.objects.bulk_create(return_items)
    apply_stock_changes(order.shop_id, changes, user=user, order=order)

    mark_dirty(order.shop_id, tashkent_date(order_return.created_at))
    net = value - charged
    if net > 0:
        add_debt_entry(
            customer, DebtKind.RETURN, net, user=user, note=note, order=order, order_return=order_return
        )
    elif net < 0:
        add_debt_entry(
            customer,
            DebtKind.MANUAL_DEBT,
            -net,
            user=user,
            note=note + ": ortiqcha bonus",
            order=order,
            order_return=order_return,
        )
    record(
        "order.returned",
        user=user,
        obj=order,
        new={"return": number, "value": value, "charged_bonus": charged, "reason": order_return.reason},
        request=request,
    )
    return order_return


# ---------------------------------------------------------------------------------------------- figures


def customer_figures(customer: Customer) -> dict:
    """Orders count, revenue and profit of one customer (cancelled orders excluded, returns subtracted).

    revenue = Σ order totals − Σ returns (returned value − charged excess bonus)
    profit  = Σ main lines (sold − returned) × (price − cost) − Σ bonus lines (given − returned) × cost
              + Σ charged excess bonus
    """
    from apps.core.dates import TASHKENT

    orders = Order.objects.filter(shop_id=customer.shop_id, customer=customer).exclude(
        status=OrderStatus.CANCELLED
    )
    revenue = ZERO2
    profit = ZERO2
    monthly: dict[str, dict[str, Decimal]] = {}

    def bucket(moment) -> dict[str, Decimal]:
        key = timezone.localtime(moment, TASHKENT).strftime("%Y-%m")
        return monthly.setdefault(key, {"revenue": ZERO2, "profit": ZERO2})

    items = OrderItem.objects.filter(order__in=orders).select_related("order")
    for item in items:
        kept = item.quantity - item.returned_quantity
        value = -q2(kept * item.unit_cost) if item.is_bonus else q2(kept * (item.unit_price - item.unit_cost))
        profit += value
        bucket(item.order.created_at)["profit"] += value
    for order in orders.only("total", "created_at"):
        revenue += order.total
        bucket(order.created_at)["revenue"] += order.total
    for order_return in OrderReturn.objects.filter(order__in=orders):
        returned = order_return.total_value - order_return.charged_bonus_value
        revenue -= returned
        profit += order_return.charged_bonus_value
        month = bucket(order_return.created_at)
        month["revenue"] -= returned
        month["profit"] += order_return.charged_bonus_value
    return {
        "orders_count": orders.count(),
        "revenue": revenue,
        "profit": profit,
        "monthly": [
            {"month": month, "revenue": f"{values['revenue']:.2f}", "profit": f"{values['profit']:.2f}"}
            for month, values in sorted(monthly.items())
        ],
    }
