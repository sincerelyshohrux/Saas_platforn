"""Subscription price quotes (pure). Discount applies to paying several months at once."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from apps.core.money import q2

MONTHS = {"1m": 1, "3m": 3, "6m": 6, "1y": 12}


@dataclass(frozen=True)
class Quote:
    period: str
    months: int
    list_price: Decimal
    discount_percent: Decimal
    discount_amount: Decimal
    price: Decimal
    monthly_effective: Decimal


def discount_for(pricing, period: str) -> Decimal:
    return {
        "1m": Decimal("0"),
        "3m": pricing.discount_3m,
        "6m": pricing.discount_6m,
        "1y": pricing.discount_1y,
    }[period]


def quote(monthly_price: Decimal, period: str, discount_percent: Decimal) -> Quote:
    months = MONTHS[period]
    list_price = q2(monthly_price * months)
    discount_amount = q2(list_price * discount_percent / 100)
    price = list_price - discount_amount
    return Quote(
        period=period,
        months=months,
        list_price=list_price,
        discount_percent=q2(discount_percent),
        discount_amount=discount_amount,
        price=price,
        monthly_effective=q2(price / months),
    )


def all_quotes(pricing) -> list[Quote]:
    return [quote(pricing.monthly_price, period, discount_for(pricing, period)) for period in MONTHS]
