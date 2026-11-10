"""Product units. Unit decides whether fractional quantities are allowed."""

from decimal import Decimal

from django.db import models

from .money import QUANTITY_STEP, MoneyParseError, _to_decimal


class Unit(models.TextChoices):
    PIECE = "dona", "dona"
    BOX = "quti", "quti"
    BLOCK = "blok", "blok"
    PACK = "pachka", "pachka"
    KG = "kg", "kg"
    LITRE = "litr", "litr"
    METRE = "metr", "metr"


FRACTIONAL_UNITS = frozenset({Unit.KG, Unit.LITRE, Unit.METRE})
QUANTITY_MAX = Decimal("100000")


def is_fractional(unit: str) -> bool:
    return unit in FRACTIONAL_UNITS


def validate_quantity(value, unit: str, *, max_value: Decimal = QUANTITY_MAX) -> Decimal:
    """Return a Decimal quantity valid for the unit or raise MoneyParseError with an Uzbek message."""
    qty = _to_decimal(value)
    if not qty.is_finite() or qty <= 0:
        raise MoneyParseError("Miqdor 0 dan katta bo'lishi kerak")
    if qty > max_value:
        raise MoneyParseError(f"Miqdor {max_value} dan oshmasligi kerak")
    if is_fractional(unit):
        if qty != qty.quantize(QUANTITY_STEP):
            raise MoneyParseError("Ko'pi bilan 3 ta kasr xonasi")
    elif qty != qty.to_integral_value():
        raise MoneyParseError(f"'{unit}' uchun miqdor butun son bo'lishi kerak")
    return qty.quantize(QUANTITY_STEP)
