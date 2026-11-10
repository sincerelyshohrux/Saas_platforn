"""Bonus rules from Excel/CSV: one row = one product rule ("kod | nechta olsa | bonus | takroriy | budjet").

Parsing is pure (no DB); services.import_rules applies the parsed rows.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from apps.catalog.importers.parsing import HEADER_ALIASES as PRODUCT_ALIASES
from apps.catalog.importers.parsing import normalize_code, normalize_header, normalize_text

ALIASES: dict[str, tuple[str, ...]] = {
    "code": PRODUCT_ALIASES["code"],
    "buy_qty": (
        "buy",
        "buy_qty",
        "nechta olsa",
        "olsa",
        "nechta",
        "miqdor",
        "shart",
        "купить",
        "от",
        "количество",
    ),
    "bonus_qty": (
        "bonus",
        "bonus_qty",
        "bonus soni",
        "bonus miqdori",
        "nechta bonus",
        "бонус",
        "get",
        "free",
    ),
    "is_repeatable": ("takroriy", "takror", "takrorlansin", "repeat", "repeatable", "повтор", "повторять"),
    "budget_total": ("budjet", "budget", "budget_total", "бюджет", "limit"),
}
_LOOKUP = {normalize_header(alias): key for key, aliases in ALIASES.items() for alias in aliases}
REQUIRED = ("code", "buy_qty", "bonus_qty")
HINT = "kod, nechta olsa, bonus"
MAX_QTY = Decimal("100000")
MAX_BUDGET = Decimal("100000000")
YES = {"ha", "1", "true", "yes", "да", "+", "x", "har safar"}
NO = {"yo'q", "yoq", "0", "false", "no", "нет", "-", "bir marta"}


def map_headers(headers: Iterable) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, header in enumerate(headers):
        key = _LOOKUP.get(normalize_header(header))
        if key and key not in mapping:
            mapping[key] = index
    return mapping


def missing_required(mapping: dict[str, int]) -> list[str]:
    return [key for key in REQUIRED if key not in mapping]


def _number(value, *, maximum: Decimal) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError
    if isinstance(value, float):
        value = repr(value)
    try:
        number = Decimal(str(value).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError from exc
    if (
        not number.is_finite()
        or number <= 0
        or number > maximum
        or number != number.quantize(Decimal("0.001"))
    ):
        raise ValueError
    return number


def _flag(value) -> bool | None:
    text = normalize_header(value)
    if not text:
        return None
    if text in YES:
        return True
    if text in NO:
        return False
    raise ValueError


@dataclass
class RuleRow:
    line: int
    code: str
    buy_qty: Decimal
    bonus_qty: Decimal
    is_repeatable: bool = True
    budget_total: Decimal | None = None


@dataclass
class RowError:
    line: int
    code: str
    reason: str

    def as_dict(self) -> dict:
        return {"line": self.line, "code": self.code, "reason": self.reason}


@dataclass
class ParsedRules:
    rows: list[RuleRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    total: int = 0  # non-empty data rows


def _cell(row: tuple, mapping: dict[str, int], key: str):
    index = mapping.get(key)
    return row[index] if index is not None and index < len(row) else None


def parse_rule_rows(rows: Iterable[tuple], mapping: dict[str, int], *, first_line: int = 2) -> ParsedRules:
    """Validate rows. A later row for the same (code, buy quantity) replaces an earlier one."""
    result = ParsedRules()
    seen: dict[tuple[str, Decimal], int] = {}
    for offset, row in enumerate(rows):
        line = first_line + offset
        if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        result.total += 1
        code = normalize_code(_cell(row, mapping, "code"))
        if not code:
            result.errors.append(RowError(line, "", "Kod kiritilmagan"))
            continue
        try:
            buy = _number(_cell(row, mapping, "buy_qty"), maximum=MAX_QTY)
        except ValueError:
            result.errors.append(RowError(line, code, "\"Nechta olsa\" noto'g'ri"))
            continue
        try:
            bonus = _number(_cell(row, mapping, "bonus_qty"), maximum=MAX_QTY)
        except ValueError:
            result.errors.append(RowError(line, code, "\"Bonus\" noto'g'ri"))
            continue
        try:
            repeat = _flag(_cell(row, mapping, "is_repeatable"))
        except ValueError:
            result.errors.append(RowError(line, code, '"Takroriy" ustunida ha/yo\'q yozing'))
            continue
        raw_budget = _cell(row, mapping, "budget_total")
        budget = None
        if raw_budget is not None and normalize_text(raw_budget):
            try:
                budget = _number(raw_budget, maximum=MAX_BUDGET)
            except ValueError:
                result.errors.append(RowError(line, code, "Budjet noto'g'ri"))
                continue
        key = (code, buy)
        if key in seen:
            previous = result.rows[seen[key]]
            result.errors.append(RowError(previous.line, code, f"Takroriy qator: {line}-qator ishlatildi"))
            result.rows[seen[key]] = RuleRow(line, code, buy, bonus, repeat is not False, budget)
            continue
        seen[key] = len(result.rows)
        result.rows.append(RuleRow(line, code, buy, bonus, repeat is not False, budget))
    result.errors.sort(key=lambda error: error.line)
    return result
