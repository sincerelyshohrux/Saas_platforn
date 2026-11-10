"""Money and quantity helpers. Never use float for money or quantities."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MONEY_STEP = Decimal("0.01")
QUANTITY_STEP = Decimal("0.001")
MONEY_MAX = Decimal("999999999999.99")  # DecimalField(14, 2)

Numeric = Decimal | int | str


class MoneyParseError(ValueError):
    pass


def _to_decimal(value: Numeric) -> Decimal:
    if isinstance(value, float):
        raise TypeError("float is not allowed for money/quantity; pass Decimal, int or str")
    if isinstance(value, bool):
        raise TypeError("bool is not a number")
    try:
        return value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise MoneyParseError(f"Not a number: {value!r}") from exc


def q2(value: Numeric) -> Decimal:
    """Quantize to 2 decimals, ROUND_HALF_UP."""
    return _to_decimal(value).quantize(MONEY_STEP, rounding=ROUND_HALF_UP)


def q3(value: Numeric) -> Decimal:
    """Quantize to 3 decimals, ROUND_HALF_UP."""
    return _to_decimal(value).quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)


def m2(value: Numeric | None) -> str | None:
    """Money for hand-built API responses: always a 2-decimal string ("12500.00")."""
    if value is None:
        return None
    return f"{q2(value):f}"


def qty_str(value: Numeric | None) -> str | None:
    """Quantity for hand-built API responses: 3-decimal string ("2.500")."""
    if value is None:
        return None
    return f"{q3(value):f}"


def line_total(unit_price: Numeric, quantity: Numeric) -> Decimal:
    return q2(_to_decimal(unit_price) * _to_decimal(quantity))


_SPACES = re.compile(r"[\s   ']")


def parse_money(raw: Numeric) -> Decimal:
    """Parse user/import input like "12 500", "3000,50", "3,000.50", "12500".

    Rules:
    - spaces, NBSP, thin spaces and apostrophes are thousand separators;
    - if both "," and "." appear, the LAST one is the decimal separator;
    - a single separator followed by 1–2 digits is a decimal separator;
    - a single separator followed by exactly 3 digits is a THOUSAND separator ("12.500" → 12500):
      money has at most 2 decimals, so 3 digits can never be tiyin;
    - result must fit DecimalField(14,2) and have at most 2 decimals; negatives are rejected.
    """
    if isinstance(raw, (int, Decimal)) and not isinstance(raw, bool):
        value = _to_decimal(raw)
    else:
        text = _SPACES.sub("", str(raw).strip())
        if not text:
            raise MoneyParseError("Bo'sh qiymat")
        if not re.fullmatch(r"[0-9.,]+", text):
            raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
        has_comma, has_dot = "," in text, "." in text
        if has_comma and has_dot:
            decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
            thousand_sep = "." if decimal_sep == "," else ","
            int_part, _, frac = text.rpartition(decimal_sep)
            if decimal_sep in int_part:
                raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
            groups = int_part.split(thousand_sep)
            if not groups[0] or any(len(g) != 3 for g in groups[1:]):
                raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
            text = "".join(groups) + "." + frac
        elif has_comma or has_dot:
            sep = "," if has_comma else "."
            parts = text.split(sep)
            if len(parts) > 2:
                if all(len(p) == 3 for p in parts[1:]) and parts[0]:
                    text = "".join(parts)
                else:
                    raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
            else:
                head, frac = parts
                if not head and not frac:
                    raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
                if len(frac) == 3:
                    if not head:
                        raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
                    text = head + frac
                else:
                    text = f"{head or '0'}.{frac}"
        value = _to_decimal(text)
    if not value.is_finite():
        raise MoneyParseError(f"Noto'g'ri raqam: {raw!r}")
    if value < 0:
        raise MoneyParseError("Manfiy summa bo'lishi mumkin emas")
    if value != value.quantize(MONEY_STEP, rounding=ROUND_HALF_UP):
        raise MoneyParseError("Ko'pi bilan 2 ta kasr xonasi")
    if value > MONEY_MAX:
        raise MoneyParseError("Summa juda katta")
    return q2(value)
