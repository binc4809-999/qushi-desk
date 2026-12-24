# -*- coding: utf-8 -*-
"""Price integerization. source=F section 3.

Compare only integer ticks. JSON may restore decimal prices.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from typing import Optional, Union

Number = Union[str, int, float, Decimal]


class TickError(ValueError):
    """Price is not an integer multiple of tick_size."""


def to_decimal(value: Number) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    return Decimal(str(value))


def price_to_ticks(price: Number, tick_size: Number) -> int:
    tick = to_decimal(tick_size)
    if tick <= 0:
        raise TickError("tick_size must be > 0")
    px = to_decimal(price)
    quot = px / tick
    integral = quot.to_integral_value(rounding=ROUND_HALF_EVEN)
    if quot != integral:
        raise TickError("price_off_tick")
    return int(integral)


def ticks_to_price(ticks: int, tick_size: Number) -> Decimal:
    return to_decimal(ticks) * to_decimal(tick_size)


def ticks_to_json_number(ticks: int, tick_size: Number) -> float:
    """Decimal restore for JSON display. Equality still uses ticks."""
    return float(ticks_to_price(ticks, tick_size))


def try_price_to_ticks(price: Number, tick_size: Number) -> Optional[int]:
    try:
        return price_to_ticks(price, tick_size)
    except (TickError, InvalidOperation, ValueError):
        return None
