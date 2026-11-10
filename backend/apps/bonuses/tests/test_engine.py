"""Exhaustive tests for the pure bonus engine (no database)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from apps.bonuses.engine import (
    LineInput,
    RuleView,
    TierUse,
    calculate_bonus,
    merge_lines,
    plan,
    select_rules,
)

NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


def rule(rid, buy, bonus, *, product=None, category=None, repeat=True, budget=None, used="0", **kw):
    return RuleView(
        id=rid,
        product_id=product,
        category_id=category,
        buy_qty=D(buy),
        bonus_qty=D(bonus),
        is_repeatable=repeat,
        budget_total=None if budget is None else D(budget),
        budget_used=D(used),
        **kw,
    )


class TestCalculateBonus:
    def test_spec_example_25_items_10_to_1_repeatable(self):
        total, uses = calculate_bonus(D(25), [rule(1, 10, 1)])
        assert total == D(2)
        assert uses == [TierUse(1, D(10), D(1), True, 2, D(2))]

    def test_spec_example_60_items_tiers_50_to_7_once_and_10_to_1(self):
        tiers = [rule("small", 10, 1), rule("big", 50, 7, repeat=False)]
        total, uses = calculate_bonus(D(60), tiers)
        assert total == D(8)
        assert [(u.rule_id, u.times, u.bonus_qty) for u in uses] == [("big", 1, D(7)), ("small", 1, D(1))]

    def test_non_repeatable_applies_once(self):
        total, uses = calculate_bonus(D(35), [rule(1, 10, 2, repeat=False)])
        assert total == D(2) and uses[0].times == 1

    def test_ten_to_two(self):
        assert calculate_bonus(D(30), [rule(1, 10, 2)])[0] == D(6)

    def test_below_threshold(self):
        assert calculate_bonus(D(9), [rule(1, 10, 1)]) == (D(0), [])

    def test_no_tiers(self):
        assert calculate_bonus(D(100), []) == (D(0), [])

    def test_repeatable_big_tier_then_small_tier(self):
        tiers = [rule("a", 50, 7), rule("b", 10, 1)]
        total, uses = calculate_bonus(D(125), tiers)  # 2×50 → 14, then 25 → 2×10 → 2
        assert total == D(16)
        assert [(u.rule_id, u.times) for u in uses] == [("a", 2), ("b", 2)]

    def test_equal_buy_qty_prefers_bigger_bonus(self):
        tiers = [rule("low", 10, 1), rule("high", 10, 2)]
        total, uses = calculate_bonus(D(10), tiers)
        assert total == D(2) and uses[0].rule_id == "high"

    def test_budget_caps_bonus_partially(self):
        total, uses = calculate_bonus(D(100), [rule(1, 10, 1, budget=5)])
        assert total == D(5)
        assert uses[0].times == 10 and uses[0].bonus_qty == D(5)

    def test_budget_partly_used(self):
        total, _ = calculate_bonus(D(100), [rule(1, 10, 1, budget=5, used=3)])
        assert total == D(2)

    def test_exhausted_tier_does_not_consume_quantity(self):
        tiers = [rule("big", 50, 7, budget=7, used=7), rule("small", 10, 1)]
        total, uses = calculate_bonus(D(60), tiers)
        assert total == D(6)
        assert [u.rule_id for u in uses] == ["small"]

    def test_shared_budget_dict_is_consumed(self):
        tier = rule(1, 10, 1, budget=3)
        budgets = {1: D(3)}
        assert calculate_bonus(D(20), [tier], budgets=budgets)[0] == D(2)
        assert budgets[1] == D(1)
        assert calculate_bonus(D(20), [tier], budgets=budgets)[0] == D(1)
        assert budgets[1] == D(0)
        assert calculate_bonus(D(20), [tier], budgets=budgets) == (D(0), [])

    def test_whole_units_floor_partial_budget(self):
        # budget 2.5 pieces is impossible for pieces: grant 2
        total, _ = calculate_bonus(D(50), [rule(1, 10, 1, budget="2.5")], whole=True)
        assert total == D(2)

    def test_fractional_units(self):
        total, uses = calculate_bonus(D("25.5"), [rule(1, "10", "0.5")], whole=False)
        assert total == D("1.0") and uses[0].times == 2

    def test_fractional_budget_remainder(self):
        total, _ = calculate_bonus(D(100), [rule(1, 10, 1, budget="0.75")], whole=False)
        assert total == D("0.750")

    def test_whole_floor_to_zero_skips_tier(self):
        total, uses = calculate_bonus(D(10), [rule(1, 10, 1, budget="0.5")], whole=True)
        assert total == D(0) and uses == []

    def test_invalid_tier_values_are_ignored(self):
        assert calculate_bonus(D(100), [rule(1, 0, 1), rule(2, 10, 0)]) == (D(0), [])


class TestValidity:
    def test_inactive_archived_window_budget(self):
        assert rule(1, 10, 1).is_valid(NOW)
        assert not rule(1, 10, 1, is_active=False).is_valid(NOW)
        assert not rule(1, 10, 1, is_archived=True).is_valid(NOW)
        assert not rule(1, 10, 1, starts_at=NOW + timedelta(seconds=1)).is_valid(NOW)
        assert rule(1, 10, 1, starts_at=NOW).is_valid(NOW)
        assert not rule(1, 10, 1, ends_at=NOW).is_valid(NOW)
        assert rule(1, 10, 1, ends_at=NOW + timedelta(seconds=1)).is_valid(NOW)
        assert not rule(1, 10, 1, budget=5, used=5).is_valid(NOW)
        assert rule(1, 10, 1, budget=5, used=4).is_valid(NOW)

    def test_budget_left(self):
        assert rule(1, 10, 1).budget_left() is None
        assert rule(1, 10, 1, budget=5, used=7).budget_left() == D(0)


class TestSelectRules:
    def test_product_rule_overrides_global(self):
        rules = [rule("g", 10, 1), rule("p", 5, 1, product="P")]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert [r.id for r in selected] == ["p"] and scope == "product"

    def test_inactive_product_rule_still_blocks_global(self):
        rules = [rule("g", 10, 1), rule("p", 5, 1, product="P", is_active=False)]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert selected == [] and scope == "product"

    def test_archived_product_rule_does_not_block_global(self):
        rules = [rule("g", 10, 1), rule("p", 5, 1, product="P", is_archived=True)]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert [r.id for r in selected] == ["g"] and scope == "global"

    def test_exclude_from_global(self):
        selected, scope = select_rules("P", [rule("g", 10, 1)], exclude_from_global=True, now=NOW)
        assert selected == [] and scope == "none"

    def test_other_products_rules_are_ignored(self):
        rules = [rule("q", 5, 1, product="Q"), rule("g", 10, 1)]
        selected, _ = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert [r.id for r in selected] == ["g"]

    def test_invalid_global_rules_filtered(self):
        rules = [rule("g1", 10, 1, ends_at=NOW), rule("g2", 20, 3)]
        selected, _ = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert [r.id for r in selected] == ["g2"]


class TestCategoryScope:
    def test_category_rule_beats_global(self):
        rules = [rule("g", 10, 1), rule("c", 10, 2, category="soap")]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW, category_id="soap")
        assert [r.id for r in selected] == ["c"] and scope == "category"

    def test_product_rule_beats_category(self):
        rules = [rule("c", 10, 2, category="soap"), rule("p", 5, 1, product="P")]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW, category_id="soap")
        assert [r.id for r in selected] == ["p"] and scope == "product"

    def test_inactive_category_rule_still_blocks_global(self):
        rules = [rule("g", 10, 1), rule("c", 10, 2, category="soap", is_active=False)]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW, category_id="soap")
        assert selected == [] and scope == "category"

    def test_category_rule_applies_even_when_excluded_from_global(self):
        rules = [rule("c", 10, 2, category="soap")]
        selected, _ = select_rules("P", rules, exclude_from_global=True, now=NOW, category_id="soap")
        assert [r.id for r in selected] == ["c"]

    def test_other_category_falls_back_to_global(self):
        rules = [rule("g", 10, 1), rule("c", 10, 2, category="soap")]
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW, category_id="tea")
        assert [r.id for r in selected] == ["g"] and scope == "global"
        selected, scope = select_rules("P", rules, exclude_from_global=False, now=NOW)
        assert [r.id for r in selected] == ["g"] and scope == "global"

    def test_category_budget_is_shared_and_duplicates_merge(self):
        lines = [
            LineInput("a", "A", D(6), category_id="soap"),
            LineInput("a", "A", D(6), category_id="soap"),
            LineInput("b", "B", D(30), category_id="soap"),
        ]
        result = plan(lines, [rule("c", 10, 1, category="soap", budget=3)], now=NOW)
        assert {r.code: (r.bonus_qty, r.scope) for r in result} == {
            "A": (D(1), "category"),
            "B": (D(2), "category"),
        }


class TestPlan:
    def test_merges_duplicate_lines_before_computing(self):
        lines = [LineInput("P", "A1", D(6)), LineInput("P", "A1", D(6))]
        result = plan(lines, [rule("g", 10, 1)], now=NOW)
        assert len(result) == 1
        assert result[0].quantity == D(12) and result[0].bonus_qty == D(1)

    def test_shared_global_budget_in_code_order(self):
        lines = [LineInput("pb", "B", D(30)), LineInput("pa", "A", D(30))]
        result = plan(lines, [rule("g", 10, 1, budget=4)], now=NOW)
        by_code = {r.code: r.bonus_qty for r in result}
        assert by_code == {"A": D(3), "B": D(1)}  # A first (code order), B gets the remainder

    def test_scopes_and_exclusion(self):
        lines = [
            LineInput("p1", "A", D(10)),
            LineInput("p2", "B", D(10), exclude_from_global=True),
            LineInput("p3", "C", D(10)),
        ]
        rules = [rule("g", 10, 1), rule("own", 10, 3, product="p3")]
        result = {r.code: (r.bonus_qty, r.scope) for r in plan(lines, rules, now=NOW)}
        assert result == {"A": (D(1), "global"), "B": (D(0), "none"), "C": (D(3), "product")}

    def test_no_rules(self):
        result = plan([LineInput("p", "A", D(100))], [], now=NOW)
        assert result[0].bonus_qty == D(0) and result[0].scope == "none"

    def test_product_specific_budget_independent_per_rule(self):
        lines = [LineInput("p1", "A", D(20)), LineInput("p2", "B", D(20))]
        rules = [rule("r1", 10, 1, product="p1", budget=1), rule("r2", 10, 1, product="p2", budget=5)]
        result = {r.code: r.bonus_qty for r in plan(lines, rules, now=NOW)}
        assert result == {"A": D(1), "B": D(2)}

    def test_merge_lines_order_is_deterministic(self):
        merged = merge_lines(
            [LineInput("2", "B", D(1)), LineInput("1", "A", D(1)), LineInput("3", "A", D(1))]
        )
        assert [(m.code, m.product_id) for m in merged] == [("A", "1"), ("A", "3"), ("B", "2")]


@pytest.mark.parametrize(
    ("quantity", "expected"),
    [(0, 0), (9, 0), (10, 1), (19, 1), (20, 2), (49, 4), (50, 7), (59, 7), (60, 8), (100, 12), (110, 13)],
)
def test_tier_table(quantity, expected):
    """50→7 once, 10→1 repeatable."""
    tiers = [rule("big", 50, 7, repeat=False), rule("small", 10, 1)]
    assert calculate_bonus(D(quantity), tiers)[0] == D(expected)
