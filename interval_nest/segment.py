# -*- coding: utf-8 -*-
"""Algorithm 5: segments on confirmed bi. source=P62, P65, P67, P77 + F."""
from __future__ import annotations

from typing import Sequence

from interval_nest.config import CONFIG
from interval_nest.include import includes, process_inclusion
from interval_nest.models import Bi, RawBar, Segment


def _overlap3(b1: Bi, b2: Bi, b3: Bi) -> bool:
    zd = max(b1.low, b2.low, b3.low)
    zg = min(b1.high, b2.high, b3.high)
    return zd <= zg


def _feature_bis(bis: Sequence[Bi], start: int, end: int, seg_dir: str) -> list:
    want = "down" if seg_dir == "up" else "up"
    out = []
    for i in range(start + 1, end + 1):
        if bis[i].direction == want:
            out.append((i, bis[i]))
    return out


def _as_feature_bars(feat: list) -> list:
    bars = []
    for k, (idx, bi) in enumerate(feat):
        bars.append(
            RawBar(
                t=bi.end.t,
                o=bi.start.price,
                h=bi.high,
                l=bi.low,
                c=bi.end.price,
                closed=True,
            )
        )
    return bars


def _feature_fractals(feat: list, want_top: bool) -> list:
    if len(feat) < 3:
        return []
    bars = _as_feature_bars(feat)
    inc = process_inclusion(bars)
    processed = inc["processed"]
    if inc["status"] != "confirmed" or len(processed) < 3:
        return []
    found = []
    for j in range(1, len(processed) - 1):
        a, b, c = processed[j - 1], processed[j], processed[j + 1]
        top = b.h > a.h and b.h > c.h and b.l > a.l and b.l > c.l
        bot = b.l < a.l and b.l < c.l and b.h < a.h and b.h < c.h
        if want_top and top:
            found.append(
                {
                    "j": j,
                    "price": b.h,
                    "e1": a,
                    "e2": b,
                    "e3": c,
                    "gap": max(a.l, b.l) > min(a.h, b.h),
                    "raw_mid": b.raw_end,
                }
            )
        if (not want_top) and bot:
            found.append(
                {
                    "j": j,
                    "price": b.l,
                    "e1": a,
                    "e2": b,
                    "e3": c,
                    "gap": max(a.l, b.l) > min(a.h, b.h),
                    "raw_mid": b.raw_end,
                }
            )
    return found


def _gap(e1, e2) -> bool:
    return max(e1.l, e2.l) > min(e1.h, e2.h)


def _second_feature_has_fractal(
    bis: Sequence[Bi], after_bi: int, up_segment: bool
) -> bool:
    """Case 2: second feature sequence of opposite-to-feature bis."""
    want = "up" if up_segment else "down"
    feat = []
    for i in range(after_bi + 1, len(bis)):
        if bis[i].direction == want:
            feat.append((i, bis[i]))
    if len(feat) < 3:
        return False
    # Up segment case 2 waits for a bottom fractal on the second (up-bi) sequence.
    fr = _feature_fractals(feat, want_top=not up_segment)
    return bool(fr)


def bi_broken_up(seg_bis: Sequence[Bi]) -> bool:
    """P65 intermediate: d_j <= g_i for j >= i+2. Does not end a segment alone."""
    downs = [(i, b.low) for i, b in enumerate(seg_bis) if b.direction == "down"]
    ups = [(i, b.high) for i, b in enumerate(seg_bis) if b.direction == "up"]
    for i, gi in ups:
        for j, dj in downs:
            if j >= i + 2 and dj <= gi:
                return True
    return False


def build_segments(bis: Sequence[Bi], tf: str) -> list:
    confirmed = [b for b in bis if b.status == "confirmed"]
    n = len(confirmed)
    segs: list = []
    s = 0
    while s + CONFIG.SEGMENT_MIN_BI - 1 < n:
        if s + 2 >= n:
            break
        if not _overlap3(confirmed[s], confirmed[s + 1], confirmed[s + 2]):
            s += 1
            continue
        seg_dir = confirmed[s].direction
        want_top = seg_dir == "up"
        end = None
        end_price = None
        k = s + 2
        candidate_end = None
        while k < n:
            feat = _feature_bis(confirmed, s, k, seg_dir)
            frs = _feature_fractals(feat, want_top=want_top)
            if frs:
                fr = frs[0]  # earliest only
                gap = _gap(fr["e1"], fr["e2"])
                # Map feature mid raw index back to a bi index near the extreme.
                # Segment ends at the bi whose extreme matches the fractal price.
                match_i = None
                for i in range(s, k + 1):
                    if want_top and confirmed[i].high == fr["price"] and confirmed[i].direction == "up":
                        match_i = i
                    if (not want_top) and confirmed[i].low == fr["price"] and confirmed[i].direction == "down":
                        match_i = i
                if match_i is None:
                    k += 1
                    continue
                if not gap:
                    end = match_i
                    end_price = fr["price"]
                    break
                # case 2: wait for second feature fractal
                if _second_feature_has_fractal(confirmed, match_i, up_segment=want_top):
                    end = match_i
                    end_price = fr["price"]
                    break
                # wait fail: new extreme beyond candidate
                if want_top:
                    later_high = max(confirmed[i].high for i in range(match_i, k + 1))
                    if later_high > fr["price"]:
                        k += 1
                        continue
                else:
                    later_low = min(confirmed[i].low for i in range(match_i, k + 1))
                    if later_low < fr["price"]:
                        k += 1
                        continue
                candidate_end = match_i
            k += 1

        last_i = end if end is not None else (n - 1)
        if last_i < s + 2:
            s += 1
            continue
        count = last_i - s + 1
        if CONFIG.SEGMENT_BI_COUNT_ODD and end is not None and count % 2 == 0:
            # completed segment must have odd bi count; keep scanning
            s += 1
            continue
        chunk = confirmed[s : last_i + 1]
        high = max(b.high for b in chunk)
        low = min(b.low for b in chunk)
        status = "confirmed" if end is not None else "candidate"
        # reverse structure after end must satisfy 8.1 to confirm
        if status == "confirmed":
            nxt = last_i + 1
            if nxt + 2 >= n or not _overlap3(confirmed[nxt], confirmed[nxt + 1], confirmed[nxt + 2]) if nxt + 2 < n else True:
                if nxt + 2 >= n:
                    status = "candidate"
        start_bi = confirmed[s]
        end_bi = confirmed[last_i]
        segs.append(
            Segment(
                id=f"seg-{tf}-{start_bi.start.j}-{end_bi.end.j}",
                tf=tf,
                direction=seg_dir,
                start_bi=s,
                end_bi=last_i,
                t_start=start_bi.start.t,
                t_end=end_bi.end.t,
                high=high,
                low=low,
                start_price=start_bi.start.price,
                end_price=end_price if end_price is not None else end_bi.end.price,
                status=status,
                bi_ids=[b.id for b in chunk],
            )
        )
        if status == "confirmed":
            s = last_i  # next segment starts at the ending bi's end / next reverse
            # The ending bi belongs to this segment; next starts at last_i+1? 
            # Combine: next segment starts with the reverse bi after the end.
            s = last_i + 1
        else:
            break
    return segs


def confirmed_segments(segs: Sequence[Segment]) -> list:
    return [s for s in segs if s.status == "confirmed"]
