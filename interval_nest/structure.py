# -*- coding: utf-8 -*-
"""Per-TF diagnostic structure + full 1m→5m→30m recursion. source=P17/P18/P20+S."""
from __future__ import annotations

from interval_nest.bi import build_bis, confirmed_bis
from interval_nest.fractal import find_fractals
from interval_nest.include import process_inclusion
from interval_nest.macd import compute_macd
from interval_nest.models import RawBar, TfStructure
from interval_nest.move import build_1m_moves, build_upper_moves, confirmed_moves
from interval_nest.pivot import scan_pivots
from interval_nest.segment import build_segments, confirmed_segments


def diagnose_tf(bars: list, tf: str) -> TfStructure:
    st = TfStructure(tf=tf)
    inc = process_inclusion(bars)
    st.processed = inc["processed"]
    st.include_status = inc["status"]
    st.flags.extend(inc.get("flags") or [])
    st.fractals = find_fractals(st.processed, st.include_status)
    bi_res = build_bis(st.fractals, st.processed)
    st.bis = bi_res["bis"]
    st.flags.extend(bi_res.get("flags") or [])
    st.segments = build_segments(st.bis, tf)
    st.macd = compute_macd(bars)
    return st


def recurse_symbol(bars_1m: list, bars_5m: list, bars_30m: list) -> dict:
    d1 = diagnose_tf(bars_1m, "1m")
    d5 = diagnose_tf(bars_5m, "5m")
    d30 = diagnose_tf(bars_30m, "30m")

    segs_1m = confirmed_segments(d1.segments)
    piv_1m_res = scan_pivots(segs_1m, "1m")
    d1.pivots = piv_1m_res["pivots"]
    d1.flags.extend(piv_1m_res["flags"])
    d1.moves = build_1m_moves(d1.segments, d1.pivots, d1.macd)

    mv_1m = confirmed_moves(d1.moves)
    piv_5_res = scan_pivots(mv_1m, "5m")
    d5.pivots = piv_5_res["pivots"]
    d5.flags.extend(piv_5_res["flags"])
    d5.moves = build_upper_moves("5m", d1.moves, d5.pivots, d5.macd)

    mv_5m = confirmed_moves(d5.moves)
    piv_30_res = scan_pivots(mv_5m, "30m")
    d30.pivots = piv_30_res["pivots"]
    d30.flags.extend(piv_30_res["flags"])
    d30.moves = build_upper_moves("30m", d5.moves, d30.pivots, d30.macd)

    closure_ok = recursion_closed(d5.pivots, d1.moves, "1m") and recursion_closed(
        d30.pivots, d5.moves, "5m"
    )
    return {
        "1m": d1,
        "5m": d5,
        "30m": d30,
        "closure_ok": closure_ok,
    }


def recursion_closed(pivots, child_moves, child_tf: str) -> bool:
    child_ids = {m.id for m in child_moves}
    for p in pivots:
        if p.status != "confirmed" and p.lifecycle not in (
            "confirmed",
            "extending",
            "leaving",
            "ended",
        ):
            continue
        if not p.sub_move_ids:
            return False
        for sid in p.sub_move_ids:
            if sid not in child_ids:
                return False
            child = next(m for m in child_moves if m.id == sid)
            if getattr(child, "tf", child_tf) != child_tf:
                return False
    return True


def aligned_1m_cut(t_1m_open: int, bars_1m: list, tf: str) -> bool:
    """Same UTC cut: 5m needs 5 closed 1m; 30m needs 30. source=F algorithm 18.5."""
    from interval_nest.config import BAR_MS

    if tf == "1m":
        return True
    width = 5 if tf == "5m" else 30
    bar_ms = BAR_MS["1m"]
    parent_ms = BAR_MS[tf]
    # t_1m_open is the last 1m open of the parent bar
    parent_open = t_1m_open - (width - 1) * bar_ms
    if (t_1m_open + bar_ms) % parent_ms != 0 and tf != "1m":
        # not a parent close cut
        return True
    need = [parent_open + i * bar_ms for i in range(width)]
    have = {b.t for b in bars_1m}
    return all(t in have for t in need)
