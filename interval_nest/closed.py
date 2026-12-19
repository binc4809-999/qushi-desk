# -*- coding: utf-8 -*-
"""Algorithm 1: closed bars, gaps, warmup, clock. source=F / S."""
from __future__ import annotations

from typing import Optional, Sequence

from interval_nest.config import BAR_MS, CONFIG
from interval_nest.models import GapResult, RawBar


def is_closed(bar: RawBar, now_utc_ms: int, bar_ms: int) -> bool:
    return now_utc_ms >= bar.t + bar_ms


def expected_last_open(now_utc_ms: int, bar_ms: int) -> int:
    return (now_utc_ms // bar_ms) * bar_ms - bar_ms


def filter_closed(bars: Sequence[RawBar], now_utc_ms: int, tf: str) -> list:
    bar_ms = BAR_MS[tf]
    return [b for b in bars if is_closed(b, now_utc_ms, bar_ms)]


def check_closed_and_gaps(
    bars: Sequence[RawBar],
    tf: str,
    now_utc_ms: int,
    *,
    local_utc_ms: Optional[int] = None,
    exchange_time_ms: Optional[int] = None,
    rest_backfill_status: str = "idle",
    warmup_required: Optional[int] = None,
    check_expected: bool = True,
) -> GapResult:
    bar_ms = BAR_MS[tf]
    local = local_utc_ms if local_utc_ms is not None else now_utc_ms
    clock_skew = None
    if exchange_time_ms is not None:
        clock_skew = abs(local - exchange_time_ms)
        if clock_skew > CONFIG.CLOCK_SKEW_MAX_MS:
            closed = filter_closed(bars, now_utc_ms, tf)
            return GapResult(
                ok=False,
                closed=closed,
                data_gap=True,
                reason="clock_skew",
                expected_last_bar_ts=expected_last_open(now_utc_ms, bar_ms),
                clock_skew_ms=clock_skew,
                exchange_time_ms=exchange_time_ms,
                local_utc_ms=local,
            )

    closed = filter_closed(bars, now_utc_ms, tf)
    closed = sorted(closed, key=lambda b: b.t)
    missing = 0
    for i in range(1, len(closed)):
        if closed[i].t - closed[i - 1].t != bar_ms:
            missing += 1

    expected = expected_last_open(now_utc_ms, bar_ms)
    if check_expected:
        have = {b.t for b in closed}
        if expected not in have:
            missing += 1

    if warmup_required is not None and len(closed) < warmup_required:
        return GapResult(
            ok=False,
            closed=closed,
            data_gap=True,
            reason="warmup_short",
            expected_last_bar_ts=expected,
            clock_skew_ms=clock_skew,
            exchange_time_ms=exchange_time_ms,
            local_utc_ms=local,
            missing=missing,
        )

    if missing >= CONFIG.GAP_MISS_BARS:
        reason = "gap"
        if rest_backfill_status == "failed":
            reason = "gap_backfill_failed"
        return GapResult(
            ok=False,
            closed=closed,
            data_gap=True,
            reason=reason,
            expected_last_bar_ts=expected,
            clock_skew_ms=clock_skew,
            exchange_time_ms=exchange_time_ms,
            local_utc_ms=local,
            missing=missing,
        )

    return GapResult(
        ok=True,
        closed=closed,
        data_gap=False,
        reason="",
        expected_last_bar_ts=expected,
        clock_skew_ms=clock_skew,
        exchange_time_ms=exchange_time_ms,
        local_utc_ms=local,
        missing=0,
    )


def warmup_window_ok(n_1m: int, n_5m: int, n_30m: int) -> tuple:
    """Three TFs must cover the same UTC window. source=F algorithm 1.10."""
    if n_30m < CONFIG.WARMUP_30M_BARS:
        return False, "warmup_short"
    if n_1m < CONFIG.WARMUP_1M_BARS or n_5m < CONFIG.WARMUP_5M_BARS:
        return False, "warmup_short"
    if n_1m < 30 * CONFIG.WARMUP_30M_BARS or n_5m < 6 * CONFIG.WARMUP_30M_BARS:
        return False, "warmup_window_mismatch"
    # Old counts 3000/800 covering 300 of 30m fail this even if someone lowered mins.
    if n_1m < 30 * n_30m or n_5m < 6 * n_30m:
        return False, "warmup_window_mismatch"
    return True, ""


def recover_after_backfill(prev_gap: bool, gap_now: GapResult) -> bool:
    """REST backfill success + algorithm 1 pass clears data_gap. source=F."""
    if gap_now.ok and not gap_now.data_gap:
        return False
    return True if prev_gap or gap_now.data_gap else False
