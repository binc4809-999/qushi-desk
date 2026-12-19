# -*- coding: utf-8 -*-
"""Algorithm 6: MACD and force. source=P24 + F.

EMA here is only for MACD, not a buy/sell gate.
"""
from __future__ import annotations

from typing import Optional, Sequence

from interval_nest.config import CONFIG
from interval_nest.models import MacdPoint, RawBar


def _sma(values: Sequence[float], n: int) -> float:
    return sum(values[:n]) / float(n)


def compute_macd(bars: Sequence[RawBar]) -> list:
    closes = [float(b.c) for b in bars]
    n = len(closes)
    out: list = []
    ema_fast: list = [None] * n
    ema_slow: list = [None] * n
    dif: list = [None] * n
    dea: list = [None] * n
    hist: list = [None] * n

    af = 2.0 / (CONFIG.MACD_FAST + 1)
    aslow = 2.0 / (CONFIG.MACD_SLOW + 1)
    asig = 2.0 / (CONFIG.MACD_SIGNAL + 1)

    if n >= CONFIG.MACD_FAST:
        ema_fast[CONFIG.MACD_FAST - 1] = _sma(closes, CONFIG.MACD_FAST)
        for i in range(CONFIG.MACD_FAST, n):
            ema_fast[i] = af * closes[i] + (1 - af) * ema_fast[i - 1]
    if n >= CONFIG.MACD_SLOW:
        ema_slow[CONFIG.MACD_SLOW - 1] = _sma(closes, CONFIG.MACD_SLOW)
        for i in range(CONFIG.MACD_SLOW, n):
            ema_slow[i] = aslow * closes[i] + (1 - aslow) * ema_slow[i - 1]
        for i in range(CONFIG.MACD_SLOW - 1, n):
            if ema_fast[i] is not None and ema_slow[i] is not None:
                dif[i] = ema_fast[i] - ema_slow[i]

    # DEA: SMA of first 9 valid DIF, then EMA. First valid DIF index = 25.
    first_dif = CONFIG.MACD_SLOW - 1
    first_dea = first_dif + CONFIG.MACD_SIGNAL - 1  # index 33, bar 34
    if n > first_dea:
        window = [dif[i] for i in range(first_dif, first_dif + CONFIG.MACD_SIGNAL)]
        if all(v is not None for v in window):
            dea[first_dea] = sum(window) / float(CONFIG.MACD_SIGNAL)
            for i in range(first_dea + 1, n):
                if dif[i] is None or dea[i - 1] is None:
                    continue
                dea[i] = asig * dif[i] + (1 - asig) * dea[i - 1]
            for i in range(first_dea, n):
                if dif[i] is not None and dea[i] is not None:
                    hist[i] = CONFIG.MACD_HIST_MULT * (dif[i] - dea[i])

    for i, b in enumerate(bars):
        valid = hist[i] is not None
        out.append(
            MacdPoint(
                t=b.t,
                dif=dif[i],
                dea=dea[i],
                hist=hist[i],
                valid=valid,
            )
        )
    return out


def macd_ready(macd: Sequence[MacdPoint]) -> bool:
    return len(macd) >= 34 and macd[33].valid


def area_same_sign(
    macd: Sequence[MacdPoint],
    t_start: int,
    t_end: int,
    direction: str,
    *,
    exclude_end: bool = False,
) -> Optional[float]:
    """Sum abs same-sign HIST in [t_start, t_end]. Shared end belongs to later seg.

    Returns None if any bar in the window has invalid MACD.
    """
    total = 0.0
    seen = False
    for p in macd:
        if p.t < t_start:
            continue
        if p.t > t_end:
            break
        if exclude_end and p.t == t_end:
            continue
        if not p.valid or p.hist is None:
            return None
        seen = True
        if direction == "up" and p.hist > 0:
            total += abs(p.hist)
        elif direction == "down" and p.hist < 0:
            total += abs(p.hist)
    if not seen:
        return 0.0
    return total


def area_compare(area_a: Optional[float], area_c: Optional[float]) -> str:
    """Return shrunk | not_shrunk | not_evaluable. source=F."""
    if area_a is None or area_c is None:
        return "not_evaluable"
    if area_a <= 0 or area_c <= 0:
        return "not_evaluable"
    if CONFIG.MACD_AREA_STRICT_LT:
        if area_c < area_a:
            return "shrunk"
        return "not_shrunk"
    if area_c <= area_a:
        return "shrunk"
    return "not_shrunk"


def dif_pulled_zero(macd: Sequence[MacdPoint], t_start: int, t_end: int) -> bool:
    """Zero-axis cross only: DIF_t * DIF_{t-1} <= 0. source=F."""
    prev = None
    for p in macd:
        if p.t < t_start:
            if p.dif is not None:
                prev = p.dif
            continue
        if p.t > t_end:
            break
        if p.dif is None:
            continue
        if prev is not None and (p.dif * prev) <= 0:
            return True
        prev = p.dif
    return False


def research_hist_stats(
    macd: Sequence[MacdPoint], t_start: int, t_end: int, direction: str
) -> dict:
    """Log-only fields. Must not change veto. source=F."""
    vals = []
    for p in macd:
        if p.t < t_start or p.t > t_end or not p.valid or p.hist is None:
            continue
        if direction == "up" and p.hist > 0:
            vals.append(abs(p.hist))
        elif direction == "down" and p.hist < 0:
            vals.append(abs(p.hist))
    if not vals:
        return {"avg_hist": 0.0, "max_hist": 0.0, "same_sign_count": 0}
    return {
        "avg_hist": sum(vals) / len(vals),
        "max_hist": max(vals),
        "same_sign_count": len(vals),
    }


def assert_same_tf(tf_a: str, tf_c: str) -> None:
    if tf_a != tf_c:
        raise AssertionError("cross-timeframe MACD comparison is forbidden")
