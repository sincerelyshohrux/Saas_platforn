"""Pure (DB-free) parsing of product import rows. Readers live in readers.py."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from apps.catalog.text_rules import code_error, name_error
from apps.core.money import MoneyParseError, parse_money, q2
from apps.core.units import Unit

APOSTROPHES = re.compile(r"[ʻʼ‘’`´']")
SPACES = re.compile(r"\s+")

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "code": (
        "code",
        "kod",
        "raqam",
        "artikul",
        "artikul raqami",
        "sku",
        "код",
        "артикул",
        "shtrix kod",
        "barcode",
    ),
    "name": (
        "name",
        "nom",
        "nomi",
        "mahsulot",
        "mahsulot nomi",
        "tovar",
        "название",
        "наименование",
        "товар",
    ),
    "price": ("price", "narx", "narxi", "sotuv narxi", "цена", "цена продажи"),
    "cost_price": (
        "cost_price",
        "cost price",
        "cost",
        "tannarx",
        "tan narx",
        "kelish narxi",
        "себестоимость",
    ),
    "unit": ("unit", "birlik", "o'lchov birligi", "olchov", "ед", "ед.", "ед. изм.", "единица"),
    "category": ("category", "kategoriya", "toifa", "guruh", "turi", "категория", "группа"),
}

UNIT_ALIASES: dict[str, str] = {
    **dict.fromkeys(("dona", "ta", "pcs", "pc", "шт", "шт.", "штука", "piece"), Unit.PIECE),
    **dict.fromkeys(("quti", "box", "коробка", "кор", "кор.", "karobka"), Unit.BOX),
    **dict.fromkeys(("blok", "block", "блок"), Unit.BLOCK),
    **dict.fromkeys(("pachka", "pack", "пачка", "упак", "упаковка"), Unit.PACK),
    **dict.fromkeys(("kg", "кг", "kilogramm", "kilo"), Unit.KG),
    **dict.fromkeys(("litr", "l", "л", "литр", "liter", "litre"), Unit.LITRE),
    **dict.fromkeys(("metr", "m", "м", "метр", "meter", "metre"), Unit.METRE),
}

CODE_MAX = 64
NAME_MAX = 255
CATEGORY_MAX = 100


def normalize_header(value) -> str:
    text = APOSTROPHES.sub("'", str(value or "")).strip().lower()
    return SPACES.sub(" ", text)


_ALIAS_LOOKUP = {normalize_header(alias): key for key, aliases in HEADER_ALIASES.items() for alias in aliases}


def map_headers(headers: Iterable) -> dict[str, int]:
    """Return {canonical_field: column_index}. The first matching column wins."""
    mapping: dict[str, int] = {}
    for index, header in enumerate(headers):
        key = _ALIAS_LOOKUP.get(normalize_header(header))
        if key and key not in mapping:
            mapping[key] = index
    return mapping


def missing_required(mapping: dict[str, int]) -> list[str]:
    return [key for key in ("code", "name", "price") if key not in mapping]


def normalize_code(value) -> str:
    """Excel turns codes like 123 into 123.0 → "123". Strings are trimmed."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, Decimal):
        return str(int(value)) if value == value.to_integral_value() else f"{value:f}"
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".")[0]
    return text


def normalize_text(value) -> str:
    if value is None:
        return ""
    return SPACES.sub(" ", str(value)).strip()


def parse_import_money(value) -> Decimal:
    """Excel numbers arrive as int/float; text cells go through the strict parser."""
    if isinstance(value, bool):
        raise MoneyParseError("Noto'g'ri raqam")
    if isinstance(value, int):
        return parse_money(value)
    if isinstance(value, float):
        try:
            # repr() gives the shortest round-tripping text, e.g. 12500.5 → "12500.5".
            return parse_money(q2(Decimal(repr(value))))
        except InvalidOperation as exc:
            raise MoneyParseError("Noto'g'ri raqam") from exc
    if isinstance(value, Decimal):
        return parse_money(q2(value))
    return parse_money(str(value))


def parse_unit(value) -> str | None:
    """None when the cell is empty; raises MoneyParseError for unknown units."""
    text = normalize_header(value)
    if not text:
        return None
    unit = UNIT_ALIASES.get(text) or UNIT_ALIASES.get(text.rstrip("."))
    if unit is None:
        raise MoneyParseError(f"Noma'lum birlik: {value}")
    return unit


def _display(value) -> str:
    return "" if value is None else str(value).strip()[:255]


@dataclass
class ParsedRow:
    line: int
    code: str
    name: str
    price: Decimal
    cost_price: Decimal | None = None
    unit: str | None = None
    category: str | None = None


@dataclass
class RowError:
    line: int
    reason: str
    code: str = ""
    name: str = ""
    price: str = ""

    def as_dict(self) -> dict:
        return {
            "line": self.line,
            "reason": self.reason,
            "code": self.code,
            "name": self.name,
            "price": self.price,
        }


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    total: int = 0  # non-empty data rows


def _cell(row: tuple, mapping: dict[str, int], key: str):
    index = mapping.get(key)
    if index is None or index >= len(row):
        return None
    return row[index]


def parse_rows(rows: Iterable[tuple], mapping: dict[str, int], *, first_line: int = 2) -> ParseResult:
    """Validate data rows. Only complete rows (code + name + price > 0) are kept.

    Duplicate codes inside the file: the LAST row wins; earlier ones are reported as skipped.
    """
    result = ParseResult()
    by_code: dict[str, ParsedRow] = {}

    for offset, row in enumerate(rows):
        line = first_line + offset
        if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        result.total += 1

        raw_code, raw_name, raw_price = (_cell(row, mapping, k) for k in ("code", "name", "price"))
        code, name = normalize_code(raw_code), normalize_text(raw_name)
        error = RowError(
            line=line, reason="", code=_display(raw_code), name=_display(raw_name), price=_display(raw_price)
        )

        if not code:
            error.reason = "Kod kiritilmagan"
        elif len(code) > CODE_MAX:
            error.reason = f"Kod {CODE_MAX} belgidan uzun"
        elif code_error(code):
            error.reason = code_error(code)
        elif not name:
            error.reason = "Nomi kiritilmagan"
        elif len(name) > NAME_MAX:
            error.reason = f"Nomi {NAME_MAX} belgidan uzun"
        elif name_error(name):
            error.reason = name_error(name)
        elif raw_price is None or str(raw_price).strip() == "":
            error.reason = "Narx kiritilmagan"
        if error.reason:
            result.errors.append(error)
            continue

        try:
            price = parse_import_money(raw_price)
        except MoneyParseError as exc:
            error.reason = f"Narx noto'g'ri: {exc}"
            result.errors.append(error)
            continue
        if price <= 0:
            error.reason = "Narx 0 dan katta bo'lishi kerak"
            result.errors.append(error)
            continue

        cost = None
        raw_cost = _cell(row, mapping, "cost_price")
        if raw_cost is not None and str(raw_cost).strip() != "":
            try:
                cost = parse_import_money(raw_cost)
            except MoneyParseError as exc:
                error.reason = f"Tannarx noto'g'ri: {exc}"
                result.errors.append(error)
                continue

        try:
            unit = parse_unit(_cell(row, mapping, "unit"))
        except MoneyParseError as exc:
            error.reason = str(exc)
            result.errors.append(error)
            continue

        category = normalize_text(_cell(row, mapping, "category"))[:CATEGORY_MAX] or None
        parsed = ParsedRow(
            line=line, code=code, name=name, price=price, cost_price=cost, unit=unit, category=category
        )
        previous = by_code.get(code)
        if previous is not None:
            result.errors.append(
                RowError(
                    line=previous.line,
                    reason=f"Fayldagi takroriy kod: {line}-qator ishlatildi",
                    code=previous.code,
                    name=previous.name,
                    price=f"{previous.price:f}",
                )
            )
        by_code[code] = parsed

    result.rows = sorted(by_code.values(), key=lambda r: r.line)
    result.errors.sort(key=lambda e: e.line)
    return result
