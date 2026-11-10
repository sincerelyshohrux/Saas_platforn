"""Bonus rules: CRUD with audit, planning (no writes) and committing (writes + budget).

The ONLY places where BonusRule.budget_used changes are commit_plan and release_budget, both under a row
lock. Lock order for orders (phase 5): customer → products by id → bonus rules by id → order counter.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record
from apps.catalog.models import Product
from apps.core.units import is_fractional

from . import engine
from .models import BonusApplication, BonusRule

ZERO = Decimal("0")
IMMUTABLE_FIELDS = ("product", "category", "buy_qty", "bonus_qty", "is_repeatable")
AUDIT_FIELDS = (
    "product_id",
    "category_id",
    "buy_qty",
    "bonus_qty",
    "is_repeatable",
    "budget_total",
    "starts_at",
    "ends_at",
    "is_active",
    "is_archived",
)


# ---------------------------------------------------------------------------------------------- status


def rule_status(rule: BonusRule, now=None) -> str:
    """archived | exhausted | inactive | scheduled | expired | active."""
    now = now or timezone.now()
    if rule.is_archived:
        return "archived"
    if rule.budget_total is not None and rule.budget_used >= rule.budget_total:
        return "exhausted"
    if not rule.is_active:
        return "inactive"
    if rule.starts_at and now < rule.starts_at:
        return "scheduled"
    if rule.ends_at and now >= rule.ends_at:
        return "expired"
    return "active"


def budget_remaining(rule: BonusRule) -> Decimal | None:
    if rule.budget_total is None:
        return None
    return max(ZERO, rule.budget_total - rule.budget_used)


def to_view(rule: BonusRule) -> engine.RuleView:
    return engine.RuleView(
        id=rule.id,
        product_id=rule.product_id,
        category_id=rule.category_id,
        buy_qty=rule.buy_qty,
        bonus_qty=rule.bonus_qty,
        is_repeatable=rule.is_repeatable,
        budget_total=rule.budget_total,
        budget_used=rule.budget_used,
        starts_at=rule.starts_at,
        ends_at=rule.ends_at,
        is_active=rule.is_active,
        is_archived=rule.is_archived,
    )


# ---------------------------------------------------------------------------------------------- planning


@dataclass
class BonusPlan:
    shop_id: object
    products: dict  # product id → Product
    rules: dict  # rule id → BonusRule (locked when locked=True)
    lines: list[engine.ProductBonus] = field(default_factory=list)
    locked: bool = False

    def bonus_for(self, product_id) -> Decimal:
        for line in self.lines:
            if line.product_id == product_id:
                return line.bonus_qty
        return ZERO

    @property
    def total_bonus(self) -> Decimal:
        return sum((line.bonus_qty for line in self.lines), ZERO)


def load_rules(
    shop_id, product_ids: Iterable, *, category_ids: Iterable = (), lock: bool = False
) -> list[BonusRule]:
    """Non-archived rules relevant to the products (own, their categories', global), ordered by id."""
    queryset = BonusRule.objects.filter(shop_id=shop_id, is_archived=False).filter(
        Q(product__isnull=True, category__isnull=True)
        | Q(product_id__in=list(product_ids))
        | Q(category_id__in=[c for c in category_ids if c is not None])
    )
    if lock:
        queryset = queryset.select_for_update(no_key=True)
    return list(queryset.order_by("id"))


def plan_bonuses(
    shop_id,
    items: Sequence[tuple[Product, Decimal]],
    *,
    lock: bool = False,
    now=None,
) -> BonusPlan:
    """Compute the bonus for a cart/order. Writes nothing.

    lock=True locks the relevant rules (sorted by id) and must run inside transaction.atomic(); use it
    when the plan will be committed so a shared budget cannot be over-spent by concurrent orders.
    """
    if lock and not transaction.get_connection().in_atomic_block:
        raise RuntimeError("plan_bonuses(lock=True) must run inside transaction.atomic()")
    products = {product.id: product for product, _ in items}
    category_ids = {product.category_id for product in products.values()}
    rules = load_rules(shop_id, products.keys(), category_ids=category_ids, lock=lock)
    lines = [
        engine.LineInput(
            product_id=product.id,
            code=product.code,
            quantity=Decimal(quantity),
            whole=not is_fractional(product.unit),
            exclude_from_global=product.exclude_from_global_bonus,
            category_id=product.category_id,
        )
        for product, quantity in items
    ]
    result = engine.plan(lines, [to_view(rule) for rule in rules], now=now or timezone.now())
    return BonusPlan(
        shop_id=shop_id,
        products=products,
        rules={rule.id: rule for rule in rules},
        lines=result,
        locked=lock,
    )


@transaction.atomic
def commit_plan(plan: BonusPlan, *, user=None, request=None, order=None) -> list[BonusApplication]:
    """Spend the budget and write one BonusApplication per used tier. The plan must be locked."""
    if not plan.locked:
        raise RuntimeError("commit_plan needs a plan created with lock=True")
    applications: list[BonusApplication] = []
    touched: dict = {}
    for line in plan.lines:
        for use in line.uses:
            rule = plan.rules[use.rule_id]
            rule.budget_used += use.bonus_qty
            touched[rule.id] = rule
            applications.append(
                BonusApplication(
                    shop_id=plan.shop_id,
                    rule=rule,
                    order=order,
                    product_id=line.product_id,
                    buy_qty=use.buy_qty,
                    bonus_qty_per_time=use.bonus_per_time,
                    is_repeatable=use.is_repeatable,
                    times=use.times,
                    bonus_qty=use.bonus_qty,
                )
            )
    for rule in touched.values():
        fields = ["budget_used", "updated_at"]
        exhausted = rule.budget_total is not None and rule.budget_used >= rule.budget_total
        if exhausted and rule.is_active:
            rule.is_active = False
            fields.append("is_active")
        rule.save(update_fields=fields)
        if exhausted and "is_active" in fields:
            record(
                "bonus_budget_exhausted",
                user=user,
                shop=plan.shop_id,
                obj=rule,
                new={"budget_total": rule.budget_total, "budget_used": rule.budget_used},
                request=request,
            )
    return BonusApplication.objects.bulk_create(applications)


@transaction.atomic
def release_budget(shop_id, rule_id, quantity: Decimal) -> BonusRule:
    """Give budget back (order cancelled / bonus goods returned). Never re-activates the rule."""
    rule = BonusRule.objects.select_for_update(no_key=True).get(shop_id=shop_id, id=rule_id)
    rule.budget_used = max(ZERO, rule.budget_used - Decimal(quantity))
    rule.save(update_fields=["budget_used", "updated_at"])
    return rule


def release_applications(applications: Iterable[BonusApplication], amounts: dict | None = None) -> None:
    """Give budget back for an order's applications (cancel / edit / excess bonus on a return).

    `amounts` maps application id → quantity to release (default: everything not yet released).
    Rules are locked in id order; must run inside the caller's transaction. Never re-activates a rule.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("release_applications must run inside transaction.atomic()")
    todo = []
    for application in applications:
        left = application.bonus_qty - application.released_qty
        qty = min(left, amounts.get(application.id, ZERO)) if amounts is not None else left
        if qty > 0:
            todo.append((application, qty))
    if not todo:
        return
    rules = {
        rule.id: rule
        for rule in BonusRule.objects.select_for_update(no_key=True)
        .filter(id__in={application.rule_id for application, _ in todo})
        .order_by("id")
    }
    for application, qty in todo:
        rule = rules[application.rule_id]
        rule.budget_used = max(ZERO, rule.budget_used - qty)
        application.released_qty += qty
    BonusRule.objects.bulk_update(rules.values(), ["budget_used"])
    BonusApplication.objects.bulk_update([application for application, _ in todo], ["released_qty"])


def simulate(shop_id, product: Product | None, quantity: Decimal, now=None) -> dict:
    """What a customer buying `quantity` of a product (or of any product, for global rules) would get."""
    now = now or timezone.now()
    if product is None:
        rules = [
            to_view(r)
            for r in BonusRule.objects.filter(shop_id=shop_id, is_archived=False, product=None, category=None)
        ]
        tiers = [rule for rule in rules if rule.is_valid(now)]
        total, uses = engine.calculate_bonus(Decimal(quantity), tiers, whole=True)
    else:
        bonus_plan = plan_bonuses(shop_id, [(product, Decimal(quantity))], now=now)
        total, uses = bonus_plan.lines[0].bonus_qty, bonus_plan.lines[0].uses
    return {
        "total_bonus": total,
        "breakdown": [
            {"rule_id": use.rule_id, "buy_qty": use.buy_qty, "times": use.times, "bonus_qty": use.bonus_qty}
            for use in uses
        ],
    }


def report(shop_id, date_from=None, date_to=None) -> list[dict]:
    """Per rule: times used and bonus given in the period, plus the current budget."""
    window = Q()
    if date_from is not None:
        window &= Q(applications__created_at__gte=date_from)
    if date_to is not None:
        window &= Q(applications__created_at__lt=date_to)
    rules = (
        BonusRule.objects.filter(shop_id=shop_id)
        .select_related("product", "category")
        .annotate(
            times_used=Sum("applications__times", filter=window, default=0),
            bonus_given=Sum("applications__bonus_qty", filter=window, default=ZERO),
        )
        .order_by("is_archived", "-bonus_given", "id")
    )
    return [
        {
            "rule_id": rule.id,
            "product_id": rule.product_id,
            "product_name": rule.product.name if rule.product else None,
            "category_id": rule.category_id,
            "category_name": rule.category.name if rule.category else None,
            "buy_qty": rule.buy_qty,
            "bonus_qty": rule.bonus_qty,
            "is_repeatable": rule.is_repeatable,
            "times_used": rule.times_used,
            "bonus_given": rule.bonus_given,
            "budget_total": rule.budget_total,
            "budget_used": rule.budget_used,
            "budget_remaining": budget_remaining(rule),
            "is_active": rule.is_active,
            "is_archived": rule.is_archived,
            "status": rule_status(rule),
        }
        for rule in rules
    ]


# ---------------------------------------------------------------------------------------------- CRUD


def annotated_rules(shop_id):
    return (
        BonusRule.objects.filter(shop_id=shop_id)
        .select_related("product", "category")
        .annotate(applications_count=Count("applications"))
    )


def _snapshot(rule: BonusRule) -> dict:
    return {name: getattr(rule, name) for name in AUDIT_FIELDS}


def _duplicates(shop_id, product, category, buy_qty):
    return BonusRule.objects.filter(
        shop_id=shop_id, is_archived=False, product=product, category=category, buy_qty=buy_qty
    )


def _check_duplicate(shop_id, product, category, buy_qty, exclude_id=None) -> None:
    queryset = _duplicates(shop_id, product, category, buy_qty)
    if exclude_id is not None:
        queryset = queryset.exclude(id=exclude_id)
    if queryset.exists():
        raise ValidationError({"buy_qty": ["Shu miqdor uchun qoida allaqachon bor."]})


def _check_budget_allows_active(rule: BonusRule) -> None:
    if rule.is_active and rule.budget_total is not None and rule.budget_used >= rule.budget_total:
        raise ValidationError({"is_active": ["Budjet tugagan: avval budjetni oshiring."]})


def _save(rule: BonusRule) -> None:
    try:
        with transaction.atomic():
            rule.save()
    except IntegrityError as exc:  # concurrent duplicate that slipped past _check_duplicate
        raise ValidationError({"buy_qty": ["Shu miqdor uchun qoida allaqachon bor."]}) from exc


@transaction.atomic
def create_rule(user, data: dict, request=None) -> BonusRule:
    rule = BonusRule(shop_id=user.shop_id, created_by=user, **data)
    _check_duplicate(user.shop_id, rule.product, rule.category, rule.buy_qty)
    _save(rule)
    record("bonus_rule.created", user=user, obj=rule, new=_snapshot(rule), request=request)
    return rule


@transaction.atomic
def update_rule(user, rule_id, data: dict, request=None) -> BonusRule:
    rule = BonusRule.objects.select_for_update(no_key=True).get(shop_id=user.shop_id, id=rule_id)
    if rule.is_archived:
        raise ValidationError({"non_field_errors": ["Arxivlangan qoidani o'zgartirib bo'lmaydi."]})
    old = _snapshot(rule)
    if rule.applications.exists():
        locked = [name for name in IMMUTABLE_FIELDS if name in data and data[name] != getattr(rule, name)]
        if locked:
            raise ValidationError(
                {
                    name: ["Qoida ishlatilgan: o'zgartirish uchun arxivlab yangisini yarating."]
                    for name in locked
                }
            )
    for name, value in data.items():
        setattr(rule, name, value)
    if rule.budget_total is not None and rule.budget_total < rule.budget_used:
        raise ValidationError(
            {"budget_total": [f"Budjet ishlatilganidan ({rule.budget_used}) kam bo'lmasin."]}
        )
    if rule.starts_at and rule.ends_at and rule.starts_at >= rule.ends_at:
        raise ValidationError({"ends_at": ["Tugash vaqti boshlanishidan keyin bo'lsin."]})
    if "is_active" in data:
        _check_budget_allows_active(rule)
    _check_duplicate(user.shop_id, rule.product, rule.category, rule.buy_qty, exclude_id=rule.id)
    _save(rule)
    new = _snapshot(rule)
    changed = {key: value for key, value in new.items() if old[key] != value}
    if changed:
        record(
            "bonus_rule.updated",
            user=user,
            obj=rule,
            old={key: old[key] for key in changed},
            new=changed,
            request=request,
        )
    return rule


@transaction.atomic
def archive_rule(user, rule_id, request=None) -> BonusRule:
    rule = BonusRule.objects.select_for_update(no_key=True).get(shop_id=user.shop_id, id=rule_id)
    if not rule.is_archived:
        rule.is_archived = True
        rule.is_active = False
        rule.save(update_fields=["is_archived", "is_active", "updated_at"])
        record("bonus_rule.archived", user=user, obj=rule, request=request)
    return rule


# ---------------------------------------------------------------------------------------------- bulk


@dataclass
class BulkResult:
    created: int = 0
    replaced: int = 0
    skipped: list[dict] = field(default_factory=list)


def _archive_silently(rule: BonusRule, user, request, reason: str) -> None:
    rule.is_archived = True
    rule.is_active = False
    rule.save(update_fields=["is_archived", "is_active", "updated_at"])
    record("bonus_rule.archived", user=user, obj=rule, new={"reason": reason}, request=request)


def _bulk_create(user, items: Sequence[dict], *, replace: bool, request=None) -> BulkResult:
    """items: {"product", "category", **rule fields}. Must run inside transaction.atomic()."""
    result = BulkResult()
    to_create: list[BonusRule] = []
    for item in items:
        fields = dict(item)
        product, category = fields.pop("product", None), fields.pop("category", None)
        existing = list(
            _duplicates(user.shop_id, product, category, fields["buy_qty"]).select_for_update(no_key=True)
        )
        if existing and not replace:
            result.skipped.append(
                {
                    "product_id": product.id if product else None,
                    "code": product.code if product else "",
                    "buy_qty": fields["buy_qty"],
                    "reason": "exists",
                }
            )
            continue
        for old in existing:
            _archive_silently(old, user, request, "replaced")
            result.replaced += 1
        to_create.append(
            BonusRule(shop_id=user.shop_id, created_by=user, product=product, category=category, **fields)
        )
    BonusRule.objects.bulk_create(to_create)
    result.created = len(to_create)
    if to_create or result.replaced:
        record(
            "bonus_rule.bulk_created",
            user=user,
            object_type="bonuses.bonusrule",
            new={"created": result.created, "replaced": result.replaced, "skipped": len(result.skipped)},
            request=request,
        )
    return result


@transaction.atomic
def bulk_create_rules(
    user,
    *,
    targets: Sequence[dict],
    tiers: Sequence[dict],
    common: dict,
    replace: bool,
    request=None,
) -> BulkResult:
    """One rule per (target, tier) in one transaction.

    `targets` are {"product": Product|None, "category": Category|None}. An existing non-archived rule
    with the same scope and buy quantity is archived and replaced when `replace` is true, otherwise the
    pair is skipped and reported.
    """
    items = [{**target, **tier, **common} for target in targets for tier in tiers]
    return _bulk_create(user, items, replace=replace, request=request)


IMPORT_MAX_BYTES = 5 * 1024 * 1024
IMPORT_MAX_ROWS = 5000


@dataclass
class ImportResult(BulkResult):
    errors: list[dict] = field(default_factory=list)
    total: int = 0


def import_rules(user, upload, *, request=None) -> ImportResult:
    """Excel/CSV → product rules. Rows replace existing rules with the same product and buy quantity."""
    from apps.catalog.importers.readers import ImportFileError, detect_kind, read_csv, read_xlsx

    from . import importer

    if upload.size > IMPORT_MAX_BYTES:
        raise ValidationError({"file": ["Fayl hajmi 5 MB dan oshmasligi kerak."]})
    head = upload.read(8192)
    upload.seek(0)
    try:
        kind = detect_kind(upload.name, head)
        reader = read_xlsx if kind == "xlsx" else read_csv
        mapping, rows, header_line = reader(
            upload, importer.map_headers, importer.missing_required, importer.HINT
        )
        data_rows = []
        for count, row in enumerate(rows, start=1):
            if count > IMPORT_MAX_ROWS:
                raise ImportFileError(f"Faylda {IMPORT_MAX_ROWS} tadan ortiq qator bor.")
            data_rows.append(row)
    except ImportFileError as exc:
        raise ValidationError({"file": [str(exc)]}) from exc

    parsed = importer.parse_rule_rows(data_rows, mapping, first_line=header_line + 1)
    errors = [error.as_dict() for error in parsed.errors]
    products = {
        product.code: product
        for product in Product.objects.filter(shop_id=user.shop_id, code__in={r.code for r in parsed.rows})
    }
    items = []
    for row in parsed.rows:
        product = products.get(row.code)
        if product is None:
            errors.append({"line": row.line, "code": row.code, "reason": "Bu kodli mahsulot topilmadi"})
            continue
        if not is_fractional(product.unit) and any(
            value is not None and value != value.to_integral_value()
            for value in (row.buy_qty, row.bonus_qty, row.budget_total)
        ):
            errors.append(
                {"line": row.line, "code": row.code, "reason": f"'{product.unit}' uchun butun son kerak"}
            )
            continue
        items.append(
            {
                "product": product,
                "buy_qty": row.buy_qty,
                "bonus_qty": row.bonus_qty,
                "is_repeatable": row.is_repeatable,
                "budget_total": row.budget_total,
            }
        )
    with transaction.atomic():
        bulk = _bulk_create(user, items, replace=True, request=request)
    errors.sort(key=lambda error: error["line"])
    return ImportResult(
        created=bulk.created,
        replaced=bulk.replaced,
        skipped=bulk.skipped,
        errors=errors,
        total=parsed.total,
    )
