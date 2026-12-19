# -*- coding: utf-8 -*-
"""Algorithm 4: unique bi. source=P62, P65, P77 + F."""
from __future__ import annotations

from typing import Sequence

from interval_nest.config import CONFIG
from interval_nest.models import Bi, Fractal, ProcessedBar


def _interval_high_low(processed: Sequence[ProcessedBar], j0: int, j1: int) -> tuple:
    hs = [processed[j].h for j in range(j0, j1 + 1)]
    ls = [processed[j].l for j in range(j0, j1 + 1)]
    return max(hs), min(ls)


def can_form_bi(
    fa: Fractal,
    fb: Fractal,
    processed: Sequence[ProcessedBar],
) -> bool:
    if fa.kind == fb.kind:
        return False
    if fb.j - fa.j < CONFIG.BI_MIN_PROCESSED_SPAN:
        return False
    if CONFIG.BI_REQUIRE_INDEPENDENT_BAR:
        # Independent processed bar between the two fractals: span >= 4 already
        # implies at least one bar that belongs to neither fractal (each fractal
        # occupies 3 bars, adjacent would share). source=P77
        if fb.j - fa.j < 4:
            return False
    top = fa if fa.kind == "T" else fb
    bot = fa if fa.kind == "B" else fb
    if top.price <= bot.price:
        return False
    # P77: top K high > bottom K low
    if top.high_bar_h <= bot.low_bar_l:
        return False
    hi, lo = _interval_high_low(processed, fa.j, fb.j)
    if fa.kind == "B":
        if hi != top.price or lo != bot.price:
            return False
    else:
        if hi != top.price or lo != bot.price:
            return False
    return True


def _better_same(old: Fractal, new: Fractal) -> str:
    """Return keep_old | replace | drop_new."""
    if old.kind == "T":
        if new.price > old.price:
            return "replace"
        if new.price < old.price:
            return "drop_new"
        return "keep_old"
    if new.price < old.price:
        return "replace"
    if new.price > old.price:
        return "drop_new"
    return "keep_old"


def build_bis(
    fractals: Sequence[Fractal],
    processed: Sequence[ProcessedBar],
    *,
    confirmed_endpoint_keys: Sequence[tuple] | None = None,
) -> dict:
    """Endpoint total order. Only confirmed fractals enter. source=P77+F."""
    flags: list = []
    confirmed = [f for f in fractals if f.status == "confirmed"]
    chain: list = []
    locked = set(confirmed_endpoint_keys or [])

    def key_of(f: Fractal) -> tuple:
        return (f.kind, f.j, f.price)

    for fx in confirmed:
        if not chain:
            chain.append(fx)
            continue
        last = chain[-1]
        if fx.kind == last.kind:
            action = _better_same(last, fx)
            if action == "replace":
                if key_of(last) in locked:
                    flags.append("bi_rewrite_blocked")
                    continue
                chain[-1] = fx
            continue
        if can_form_bi(last, fx, processed):
            chain.append(fx)
        # else wait; do not skip this opposite fractal to a later one

    bis: list = []
    for i in range(len(chain) - 1):
        a, b = chain[i], chain[i + 1]
        direction = "up" if a.kind == "B" else "down"
        high = a.price if a.kind == "T" else b.price
        low = a.price if a.kind == "B" else b.price
        status = "candidate" if i == len(chain) - 2 else "confirmed"
        bis.append(
            Bi(
                id=f"bi-{a.j}-{b.j}",
                direction=direction,
                start=a,
                end=b,
                high=high,
                low=low,
                status=status,
            )
        )
    # A bi is confirmed once a reverse bi that satisfies 4.1 is confirmed.
    if len(bis) >= 2:
        for i in range(len(bis) - 1):
            bis[i].status = "confirmed"
        bis[-1].status = "candidate"
    return {"endpoints": chain, "bis": bis, "flags": flags}


def confirmed_bis(bis: Sequence[Bi]) -> list:
    return [b for b in bis if b.status == "confirmed"]
