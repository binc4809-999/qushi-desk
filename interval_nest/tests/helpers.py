# -*- coding: utf-8 -*-
from __future__ import annotations

from interval_nest.models import Fractal, Move, Pivot, ProcessedBar, RawBar, Segment


def bar(t, o, h, l, c, tf="1m") -> RawBar:
    return RawBar(t=t, o=o, h=h, l=l, c=c, closed=True, tf=tf)


def processed_from_hl(pairs, t0=0, step=60_000) -> list:
    out = []
    for i, (h, l) in enumerate(pairs):
        out.append(
            ProcessedBar(j=i, t=t0 + i * step, h=h, l=l, raw_start=i, raw_end=i, status="confirmed")
        )
    return out


def fractal(kind, j, price, t=0) -> Fractal:
    return Fractal(
        kind=kind,
        j=j,
        price=price,
        t=t or j * 60_000,
        status="confirmed",
        high_bar_h=price if kind == "T" else price + 5,
        high_bar_l=price - 2 if kind == "T" else price,
        low_bar_h=price + 2 if kind == "B" else price,
        low_bar_l=price if kind == "B" else price - 5,
    )


def move(id_, direction, high, low, t_start, t_end, status="confirmed", start_price=None, end_price=None) -> Move:
    sp = start_price if start_price is not None else (low if direction == "up" else high)
    ep = end_price if end_price is not None else (high if direction == "up" else low)
    return Move(
        id=id_,
        tf="5m",
        direction=direction,
        t_start=t_start,
        t_end=t_end,
        high=high,
        low=low,
        start_price=sp,
        end_price=ep,
        status=status,
    )


def segment(id_, direction, high, low, t_start, t_end, status="confirmed") -> Segment:
    return Segment(
        id=id_,
        tf="1m",
        direction=direction,
        start_bi=0,
        end_bi=2,
        t_start=t_start,
        t_end=t_end,
        high=high,
        low=low,
        start_price=low if direction == "up" else high,
        end_price=high if direction == "up" else low,
        status=status,
    )


def pivot(id_="Z30", zd=100, zg=110, gg=120, dd=90, lifecycle="confirmed") -> Pivot:
    return Pivot(
        id=id_,
        tf="30m",
        zd=zd,
        zg=zg,
        gg=gg,
        g=zg,
        d=zd,
        dd=dd,
        lifecycle=lifecycle,
        direction_form="up",
        z_ids=["A", "C"],
        sub_move_ids=["m1", "m2", "m3"],
        t_start=0,
        t_end=1000,
        status="confirmed",
    )


def s_buy_ctx(**over) -> dict:
    z = over.pop("pivot", pivot())
    zg = z.zg if z is not None else 110
    ctx = {
        "symbol": "BTCUSDT",
        "tick_size": "1",
        "data_gap": False,
        "skipped": False,
        "bars_closed": True,
        "pivots_30m": [z],
        "pivot": z,
        "pivot_traced": True,
        "leave_up_confirmed": True,
        "leave_confirmed": True,
        "later_5m_low_below_zg": False,
        "leave_id": "L5",
        "retest_id": "R5",
        "retest_low": zg,
        "retest_confirmed": True,
        "first_retest": True,
        "r5_high": zg + 8,
        "r5_low": zg,
        "a5_high": zg + 5,
        "a5_low": zg,  # typically no new low vs A5
        "area_r5": 10.0,
        "area_a5": 12.0,
        "area_tf_a5": "5m",
        "r5_t_start": 1000,
        "r5_t_end": 2000,
        "now_cut": 2000,
        "a1_t_start": 1100,
        "a1_t_end": 1400,
        "c1_t_start": 1500,
        "c1_t_end": 1900,
        "c1_high": 120,
        "c1_low": 108,
        "a1_high": 118,
        "a1_low": 112,
        "area_c1": 3.0,
        "area_a1": 8.0,
        "area_tf_a1": "1m",
        "div_1m_confirmed": True,
        "ids_traceable": True,
        "trigger_bar_ts": "2026-12-19T00:00:00.000Z",
        "first_seen_ts": "2026-12-19T00:00:00.000Z",
        "ts": "2026-12-19T00:01:00.000Z",
        "price": 111,
        "compare_seg_id": "A5",
        "compare_seg_1m_a": "A1",
        "compare_seg_1m_c": "C1",
    }
    ctx.update(over)
    return ctx
