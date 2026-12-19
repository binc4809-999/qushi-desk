# -*- coding: utf-8 -*-
"""Algorithm 3: fractals on processed bars. source=P62 + F strict inequality."""
from __future__ import annotations

from typing import Sequence

from interval_nest.models import Fractal, ProcessedBar


def find_fractals(processed: Sequence[ProcessedBar], include_status: str) -> list:
    out: list = []
    n = len(processed)
    if n < 3:
        return out
    provisional = include_status != "confirmed"
    for j in range(1, n - 1):
        a, b, c = processed[j - 1], processed[j], processed[j + 1]
        top = b.h > a.h and b.h > c.h and b.l > a.l and b.l > c.l
        bot = b.l < a.l and b.l < c.l and b.h < a.h and b.h < c.h
        if not top and not bot:
            continue
        # Right wing must exist (already) — closed bars only enter here.
        status = "provisional" if provisional or b.status == "provisional" else "confirmed"
        kind = "T" if top else "B"
        price = b.h if top else b.l
        # Highest / lowest bar inside the fractal is the middle processed bar
        # under the strict predicate.
        out.append(
            Fractal(
                kind=kind,
                j=j,
                price=price,
                t=b.t,
                status=status,
                high_bar_h=b.h,
                high_bar_l=b.l,
                low_bar_h=b.h,
                low_bar_l=b.l,
            )
        )
    return out


def confirmed_fractals(fractals: Sequence[Fractal]) -> list:
    return [f for f in fractals if f.status == "confirmed"]
