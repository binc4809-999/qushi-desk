# -*- coding: utf-8 -*-
"""Algorithm 2: K-line inclusion. source=P62, P65 + F."""
from __future__ import annotations

from typing import Optional, Sequence

from interval_nest.models import ProcessedBar, RawBar


class IncludeConflict(Exception):
    pass


def includes(a_h: int, a_l: int, b_h: int, b_l: int) -> bool:
    return (a_h >= b_h and a_l <= b_l) or (b_h >= a_h and b_l <= a_l)


def _dir_from_pair(prev_h: int, prev_l: int, cur_h: int, cur_l: int) -> Optional[str]:
    up = cur_h >= prev_h
    down = cur_l <= prev_l
    if up and down:
        return None
    if up:
        return "up"
    if down:
        return "down"
    return None


def _merge(h1: int, l1: int, h2: int, l2: int, direction: str) -> tuple:
    if direction == "up":
        return max(h1, h2), max(l1, l2)
    return min(h1, h2), min(l1, l2)


def process_inclusion(bars: Sequence[RawBar]) -> dict:
    """Return processed sequence. Direction unknown => provisional. source=P65+F."""
    n = len(bars)
    if n == 0:
        return {
            "processed": [],
            "direction": None,
            "status": "provisional",
            "flags": [],
        }

    flags: list = []
    # Work on a mutable list of (h, l, t, raw_start, raw_end)
    seq = [(b.h, b.l, b.t, i, i) for i, b in enumerate(bars)]

    def find_direction(items: list) -> Optional[str]:
        if len(items) < 2:
            return None
        # Walk left to right looking at processed-as-raw first; actual direction
        # uses the rule on the evolving sequence after we know a non-include pair.
        # First pass on original bars:
        for i in range(len(bars) - 1):
            a, b = bars[i], bars[i + 1]
            if includes(a.h, a.l, b.h, b.l):
                continue
            d = _dir_from_pair(a.h, a.l, b.h, b.l)
            if d is None:
                flags.append("include_dir_conflict")
                raise IncludeConflict("include_dir_conflict")
            return d
        return None

    try:
        direction = find_direction(seq)
    except IncludeConflict:
        return {
            "processed": [],
            "direction": None,
            "status": "stopped",
            "flags": flags or ["include_dir_conflict"],
        }

    if direction is None:
        processed = [
            ProcessedBar(
                j=i,
                t=bars[i].t,
                h=bars[i].h,
                l=bars[i].l,
                raw_start=i,
                raw_end=i,
                status="provisional",
            )
            for i in range(n)
        ]
        return {
            "processed": processed,
            "direction": None,
            "status": "provisional",
            "flags": flags,
        }

    # Left-to-right merge with known direction. Inclusion is not transitive.
    merged: list = []
    cur_h, cur_l, cur_t, rs, re = seq[0]
    for i in range(1, n):
        h, l, t, s, e = seq[i]
        if includes(cur_h, cur_l, h, l):
            cur_h, cur_l = _merge(cur_h, cur_l, h, l, direction)
            cur_t = t
            re = e
        else:
            merged.append((cur_h, cur_l, cur_t, rs, re))
            cur_h, cur_l, cur_t, rs, re = h, l, t, s, e
            # After a non-include pair, P65 may refresh direction from n vs n-1
            # once n and n+1 later include. Keep the frozen initial direction
            # unless a later independent pair is needed. Spec: direction from
            # the bar before the inclusion group.
    merged.append((cur_h, cur_l, cur_t, rs, re))

    # Re-run with P65 local direction: when n and n+1 include and n and n-1 do not,
    # direction is taken from n vs n-1.
    processed_local = _merge_with_local_direction(bars, direction, flags)
    if processed_local is None:
        return {
            "processed": [],
            "direction": direction,
            "status": "stopped",
            "flags": flags or ["include_dir_conflict"],
        }

    processed = []
    for j, (h, l, t, rs, re) in enumerate(processed_local):
        processed.append(
            ProcessedBar(
                j=j, t=t, h=h, l=l, raw_start=rs, raw_end=re, status="confirmed"
            )
        )
    return {
        "processed": processed,
        "direction": direction,
        "status": "confirmed",
        "flags": flags,
    }


def _merge_with_local_direction(
    bars: Sequence[RawBar], initial_direction: str, flags: list
) -> Optional[list]:
    n = len(bars)
    items = [(bars[0].h, bars[0].l, bars[0].t, 0, 0)]
    direction = initial_direction
    for i in range(1, n):
        h, l, t = bars[i].h, bars[i].l, bars[i].t
        last_h, last_l, last_t, rs, re = items[-1]
        if includes(last_h, last_l, h, l):
            if len(items) >= 2:
                prev_h, prev_l = items[-2][0], items[-2][1]
                if not includes(last_h, last_l, prev_h, prev_l):
                    up = last_h >= prev_h
                    down = last_l <= prev_l
                    if up and down:
                        flags.append("include_dir_conflict")
                        return None
                    if up:
                        direction = "up"
                    elif down:
                        direction = "down"
            nh, nl = _merge(last_h, last_l, h, l, direction)
            items[-1] = (nh, nl, t, rs, i)
        else:
            items.append((h, l, t, i, i))
    return items


def process_inclusion_incremental(bars: Sequence[RawBar]) -> dict:
    """Bar-by-bar wrapper: same closed prefix must match batch confirmed output."""
    last = process_inclusion([])
    for i in range(1, len(bars) + 1):
        last = process_inclusion(bars[:i])
    return last
