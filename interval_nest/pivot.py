# -*- coding: utf-8 -*-
"""Algorithms 7-9: pivots, lesson-20 ZG/ZD, lifecycle. source=P17,P18,P20 + F/S."""
from __future__ import annotations

from typing import Optional, Sequence

from interval_nest.models import Move, Pivot, Segment


def _hl(obj) -> tuple:
    return obj.high, obj.low


def three_overlap(a, b, c) -> tuple:
    zd3 = max(a.low, b.low, c.low)
    zg3 = min(a.high, b.high, c.high)
    return zd3, zg3, zd3 <= zg3


def combine_ok(a, b, c) -> bool:
    return a.t_end == b.t_start and b.t_end == c.t_start


def form_direction(a) -> Optional[str]:
    if a.direction == "up":
        return "up"  # 回升形成 up,down,up
    if a.direction == "down":
        return "down"  # 回调形成 down,up,down
    return None


def dirs_match(form: str, a, b, c) -> bool:
    if form == "up":
        return a.direction == "up" and b.direction == "down" and c.direction == "up"
    return a.direction == "down" and b.direction == "up" and c.direction == "down"


def lesson20_zg_zd(z1, z2) -> tuple:
    """ZG=min(g1,g2), ZD=max(d1,d2). source=P20."""
    zg = min(z1.high, z2.high)
    zd = max(z1.low, z2.low)
    return zg, zd


def try_form_pivot(a, b, c, tf: str, pid: str) -> dict:
    flags = []
    if not combine_ok(a, b, c):
        return {"pivot": None, "flags": ["combine_law_break"], "discard": True}
    form = form_direction(a)
    if form is None or not dirs_match(form, a, b, c):
        return {"pivot": None, "flags": ["pivot_dir_reject"], "discard": True}
    zd3, zg3, ok = three_overlap(a, b, c)
    if not ok:
        return {"pivot": None, "flags": ["no_overlap"], "discard": True}
    z1, z2 = a, c
    zg, zd = lesson20_zg_zd(z1, z2)
    if zd > zg:
        return {"pivot": None, "flags": ["zd_zg_inverted"], "discard": True}
    if zd != zd3 or zg != zg3:
        flags.append("zd_zg_overlap_mismatch")
    all_confirmed = (
        getattr(a, "status", "") == "confirmed"
        and getattr(b, "status", "") == "confirmed"
        and getattr(c, "status", "") == "confirmed"
    )
    lifecycle = "confirmed" if all_confirmed and "zd_zg_overlap_mismatch" not in flags else "forming"
    if "zd_zg_overlap_mismatch" in flags:
        lifecycle = "forming"
    gg = max(z1.high, z2.high)
    dd = min(z1.low, z2.low)
    g = min(z1.high, z2.high)
    d = max(z1.low, z2.low)
    piv = Pivot(
        id=pid,
        tf=tf,
        zd=zd,
        zg=zg,
        gg=gg,
        g=g,
        d=d,
        dd=dd,
        lifecycle=lifecycle,
        direction_form=form,
        z_ids=[z1.id, z2.id],
        sub_move_ids=[a.id, b.id, c.id],
        t_start=a.t_start,
        t_end=c.t_end,
        status="confirmed" if lifecycle == "confirmed" else "candidate",
    )
    return {"pivot": piv, "flags": flags, "discard": False}


def extend_with_z(piv: Pivot, z) -> Pivot:
    """Center theorem 1: new Z overlaps [ZD,ZG] => extending. ZG/ZD frozen."""
    overlaps = not (z.low > piv.zg or z.high < piv.zd)
    if overlaps and piv.lifecycle in ("confirmed", "extending", "leave_candidate"):
        piv.lifecycle = "extending"
        piv.z_ids = list(piv.z_ids) + [z.id]
        piv.gg = max(piv.gg, z.high)
        piv.dd = min(piv.dd, z.low)
        piv.g = min(piv.g, z.high)
        piv.d = max(piv.d, z.low)
        piv.t_end = z.t_end
    return piv


def expansion(prev: Pivot, nxt: Pivot) -> bool:
    """Center theorem 2. source=P20."""
    a = nxt.zg < prev.zd and nxt.gg >= prev.dd
    b = nxt.zd > prev.zg and nxt.dd <= prev.gg
    return a or b


def trend_continue_up(prev: Pivot, nxt: Pivot) -> bool:
    return nxt.dd > prev.gg


def trend_continue_down(prev: Pivot, nxt: Pivot) -> bool:
    return nxt.gg < prev.dd


def scan_pivots(components: Sequence, tf: str) -> dict:
    """Scan consecutive triples. Discard forming failures; do not hang."""
    pivots: list = []
    flags: list = []
    i = 0
    n = len(components)
    while i + 2 < n:
        a, b, c = components[i], components[i + 1], components[i + 2]
        pid = f"piv-{tf}-{a.id}-{c.id}"
        res = try_form_pivot(a, b, c, tf, pid)
        flags.extend(res["flags"])
        if res["discard"] or res["pivot"] is None:
            i += 1
            continue
        piv = res["pivot"]
        # extend with later Z segments
        j = i + 3
        while j < n:
            zcand = components[j]
            want = "up" if piv.direction_form == "up" else "down"
            if zcand.direction == want:
                if not (zcand.low > piv.zg or zcand.high < piv.zd):
                    extend_with_z(piv, zcand)
                    j += 1
                    continue
            break
        pivots.append(piv)
        i += 3
    return {"pivots": pivots, "flags": flags}


def leave_confirmed(seg, piv: Pivot, up: bool) -> bool:
    if getattr(seg, "status", "") != "confirmed":
        return False
    if up:
        return seg.end_price > piv.zg
    return seg.end_price < piv.zd


def third_buy_price(retest_low: int, zg: int) -> bool:
    """Retest low == ZG holds. source=F equals."""
    return retest_low >= zg


def third_sell_price(retest_high: int, zd: int) -> bool:
    return retest_high <= zd


def first_retest_ends_pivot(up_leave: bool, retest, piv: Pivot) -> Optional[str]:
    if getattr(retest, "status", "") != "confirmed":
        return None
    if up_leave:
        if retest.low >= piv.zg:
            return "ended"
        return "extending"
    if retest.high <= piv.zd:
        return "ended"
    return "extending"


def components_from_segments(segs: Sequence[Segment]) -> list:
    """Adapt 1m segments to the same high/low/direction/id interface as Move."""
    return list(segs)
