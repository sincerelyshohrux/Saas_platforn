"""Pure bonus engine ("buy N, get M free"). No Django, no database: everything is passed in.

Rules (docs/PROMPT.md §7.5), most specific scope wins:
- A product with ANY non-archived product-specific rule uses only its own valid rules;
- otherwise, if its category has ANY non-archived category rule, only the category's valid rules apply;
- otherwise the global rules apply unless the product is excluded from global bonuses.
- Valid rule = active, not archived, inside [starts_at, ends_at), budget not exhausted.
- Tiers are applied greedily from the largest buy quantity; each tier is repeatable or once.
  times = floor(remaining / buy_qty).
- Budgets are counted in units of bonus goods and are shared by every product of one plan (one order).
  Products are processed in a deterministic order (code, then id). When the remaining budget is smaller
  than the computed bonus, the remainder is granted (floored to a whole number for piece products).
- Several lines of the same product are merged before computing the bonus.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal

ZERO = Decimal("0")
STEP = Decimal("0.001")


@dataclass(frozen=True)
class RuleView:
    id: object
    product_id: object | None  # None = global rule (all products)
    buy_qty: Decimal
    bonus_qty: Decimal
    is_repeatable: bool
    budget_total: Decimal | None = None  # None = unlimited
    budget_used: Decimal = ZERO
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True
    is_archived: bool = False
    category_id: object | None = None  # category rule (product_id must then be None)

    def budget_left(self) -> Decimal | None:
        if self.budget_total is None:
            return None
        return max(ZERO, self.budget_total - self.budget_used)

    def is_valid(self, now: datetime) -> bool:
        if not self.is_active or self.is_archived:
            return False
        if self.starts_at is not None and now < self.starts_at:
            return False
        if self.ends_at is not None and now >= self.ends_at:
            return False
        left = self.budget_left()
        return left is None or left > 0


@dataclass(frozen=True)
class LineInput:
    product_id: object
    code: str
    quantity: Decimal
    whole: bool = True  # piece-like unit: bonus quantities must be whole numbers
    exclude_from_global: bool = False
    category_id: object | None = None


@dataclass(frozen=True)
class TierUse:
    rule_id: object
    buy_qty: Decimal
    bonus_per_time: Decimal
    is_repeatable: bool
    times: int
    bonus_qty: Decimal  # granted (may be less than times × bonus_per_time when the budget ran out)


@dataclass
class ProductBonus:
    product_id: object
    code: str
    quantity: Decimal
    bonus_qty: Decimal = ZERO
    uses: list[TierUse] = field(default_factory=list)
    scope: str = "none"  # "product" | "category" | "global" | "none"


def _floor(value: Decimal, whole: bool) -> Decimal:
    if whole:
        return value.to_integral_value(rounding=ROUND_FLOOR)
    return value.quantize(STEP, rounding=ROUND_FLOOR)


def select_rules(
    product_id: object,
    rules: Iterable[RuleView],
    *,
    exclude_from_global: bool,
    now: datetime,
    category_id: object | None = None,
) -> tuple[list[RuleView], str]:
    """Rules that apply to one product, and the scope they come from."""
    rules = [rule for rule in rules if not rule.is_archived]
    own = [rule for rule in rules if rule.product_id is not None and rule.product_id == product_id]
    if own:
        return [rule for rule in own if rule.is_valid(now)], "product"
    if category_id is not None:
        group = [rule for rule in rules if rule.product_id is None and rule.category_id == category_id]
        if group:
            return [rule for rule in group if rule.is_valid(now)], "category"
    if exclude_from_global:
        return [], "none"
    return [
        rule for rule in rules if rule.product_id is None and rule.category_id is None and rule.is_valid(now)
    ], "global"


def calculate_bonus(
    quantity: Decimal,
    tiers: Sequence[RuleView],
    *,
    whole: bool = True,
    budgets: dict[object, Decimal | None] | None = None,
) -> tuple[Decimal, list[TierUse]]:
    """Greedy tier allocation for one product.

    `budgets` maps rule id → remaining budget (None = unlimited) and is UPDATED in place so a
    shared budget is consumed across several products of one plan.
    """
    if budgets is None:
        budgets = {tier.id: tier.budget_left() for tier in tiers}
    remaining = quantity
    total = ZERO
    uses: list[TierUse] = []
    for tier in sorted(tiers, key=lambda t: (-t.buy_qty, -t.bonus_qty, str(t.id))):
        if tier.buy_qty <= 0 or tier.bonus_qty <= 0 or remaining < tier.buy_qty:
            continue
        budget = budgets.get(tier.id, tier.budget_left())
        if budget is not None and budget <= 0:
            continue  # exhausted tiers do not consume quantity
        times = int((remaining / tier.buy_qty).to_integral_value(rounding=ROUND_FLOOR))
        if not tier.is_repeatable:
            times = min(times, 1)
        granted = tier.bonus_qty * times
        if budget is not None:
            granted = min(granted, budget)
        granted = _floor(granted, whole)
        if granted <= 0:
            continue
        if budget is not None:
            budgets[tier.id] = budget - granted
        remaining -= tier.buy_qty * times
        total += granted
        uses.append(
            TierUse(
                rule_id=tier.id,
                buy_qty=tier.buy_qty,
                bonus_per_time=tier.bonus_qty,
                is_repeatable=tier.is_repeatable,
                times=times,
                bonus_qty=granted,
            )
        )
    return total, uses


def merge_lines(lines: Iterable[LineInput]) -> list[LineInput]:
    """Sum quantities of the same product; deterministic order: code, then id."""
    merged: dict[object, LineInput] = {}
    for line in lines:
        previous = merged.get(line.product_id)
        if previous is None:
            merged[line.product_id] = line
        else:
            merged[line.product_id] = LineInput(
                product_id=line.product_id,
                code=line.code,
                quantity=previous.quantity + line.quantity,
                whole=line.whole,
                exclude_from_global=line.exclude_from_global,
                category_id=line.category_id,
            )
    return sorted(merged.values(), key=lambda line: (line.code, str(line.product_id)))


def plan(lines: Iterable[LineInput], rules: Iterable[RuleView], *, now: datetime) -> list[ProductBonus]:
    """Bonus for every product of one order, sharing budgets between products."""
    rules = list(rules)
    budgets: dict[object, Decimal | None] = {rule.id: rule.budget_left() for rule in rules}
    result: list[ProductBonus] = []
    for line in merge_lines(lines):
        tiers, scope = select_rules(
            line.product_id,
            rules,
            exclude_from_global=line.exclude_from_global,
            now=now,
            category_id=line.category_id,
        )
        bonus, uses = calculate_bonus(line.quantity, tiers, whole=line.whole, budgets=budgets)
        result.append(
            ProductBonus(
                product_id=line.product_id,
                code=line.code,
                quantity=line.quantity,
                bonus_qty=bonus,
                uses=uses,
                scope=scope if tiers else "none",
            )
        )
    return result
