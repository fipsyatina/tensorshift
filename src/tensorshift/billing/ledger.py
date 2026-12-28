"""Prices are USD per billable unit. Quantize once at the reservation boundary."""

from decimal import Decimal
from fractions import Fraction
from math import ceil

MAX_NUSD = (1 << 63) - 1


def amount(value: int | None) -> int:
    if type(value) is not int or not 0 <= value <= MAX_NUSD:
        raise ValueError("Invalid nUSD bound")
    return value


def quote(price_usd: Decimal | None, units: int) -> int:
    if (
        price_usd is None
        or not price_usd.is_finite()
        or price_usd < 0
        or type(units) is not int
        or units < 0
    ):
        raise ValueError("Unbounded quote")
    if not units or not price_usd:
        return 0
    if price_usd.adjusted() > 10:
        raise ValueError("Quote overflow")
    return amount(ceil(Fraction(price_usd) * units * 1_000_000_000))
