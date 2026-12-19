# -*- coding: utf-8 -*-
"""1m / 5m / 30m Move construction. source=P17,P18 + F."""
from __future__ import annotations

from typing import Optional, Sequence

from interval_nest.macd import area_compare, area_same_sign
from interval_nest.models import Move, Pivot, Segment
from interval_nest.pivot import third_buy_price, third_sell_price


def _move_from_children(
    tf: str,
    children: Sequence,
    start_i: int,
    end_i: int,
    status: str,
    end_reason: str,
    pivot_ids: list,
) -> Move:
    chunk = children[start_i : end_i + 1]
    high = max(c.high for c in chunk)
    low = min(c.low for c in chunk)
    direction = chunk[0].direction or (
        "up" if chunk[-1].end_price >= chunk[0].start_price else "down"
    )
    return Move(
        id=f"mv-{tf}-{chunk[0].id}-{chunk[-1].id}",
        tf=tf,
        direction=direction,
        t_start=chunk[0].t_start,
        t_end=chunk[-1].t_end,
        high=high,
        low=low,
        start_price=chunk[0].start_price,
        end_price=chunk[-1].end_price,
        status=status,
        pivot_ids=list(pivot_ids),
        child_ids=[c.id for c in chunk],
        end_reason=end_reason,
    )


def _first_class_end(piv: Pivot, enter, leave, macd: Optional[list]) -> bool:
    """Structure first-class: new extreme + area shrink. Does not require Move confirmed."""
    if enter is None or leave is None:
        return False
    if getattr(leave, "status", "") != "confirmed":
        return False
    if leave.direction == "up":
        if not (leave.high > enter.high):
            return False
        direction = "up"
    elif leave.direction == "down":
        if not (leave.low < enter.low):
            return False
        direction = "down"
    else:
        return False
    if not macd:
        return False
    area_a = area_same_sign(macd, enter.t_start, enter.t_end, direction)
    area_c = area_same_sign(macd, leave.t_start, leave.t_end, direction)
    return area_compare(area_a, area_c) == "shrunk"


def _third_then_reverse(piv: Pivot, children: Sequence, after: int) -> Optional[int]:
    """Confirmed third-class then confirmed reverse child. Returns reverse index."""
    i = after
    n = len(children)
    while i + 1 < n:
        leave = children[i]
        retest = children[i + 1]
        if leave.status != "confirmed":
            i += 1
            continue
        buy = (
            leave.direction == "up"
            and leave.end_price > piv.zg
            and retest.direction == "down"
            and third_buy_price(retest.low, piv.zg)
        )
        sell = (
            leave.direction == "down"
            and leave.end_price < piv.zd
            and retest.direction == "up"
            and third_sell_price(retest.high, piv.zd)
        )
        if buy or sell:
            if retest.status != "confirmed":
                return None
            if i + 2 < n and children[i + 2].status == "confirmed":
                return i + 2
            return None
        # keep walking: leave may be an extension, not the first leave
        i += 1
        if i > after + 8:
            break
    return None


def _first_class_index(piv: Pivot, children: Sequence, start_i: int, after: int, macd) -> Optional[int]:
    if after >= len(children) or start_i <= 0:
        enter = children[start_i] if start_i < len(children) else None
    else:
        enter = children[start_i]
    # enter segment into the pivot is the child before the pivot start when present
    if start_i > 0:
        enter = children[start_i - 1]
    for j in range(after, len(children)):
        leave = children[j]
        if _first_class_end(piv, enter, leave, macd):
            return j
    return None


def _pivot_confirmed(piv: Pivot) -> bool:
    return piv.status == "confirmed" or piv.lifecycle in (
        "confirmed",
        "extending",
        "ended",
        "leaving",
        "leave_candidate",
    )


def build_1m_moves(
    segments: Sequence[Segment],
    pivots: Sequence[Pivot],
    macd: Optional[list] = None,
) -> list:
    """1m Move does not require child Moves. source=F algorithm 7.2."""
    confirmed_segs = [s for s in segments if s.status == "confirmed"]
    confirmed_piv = [p for p in pivots if _pivot_confirmed(p)]
    moves: list = []
    if not confirmed_piv or not confirmed_segs:
        return moves

    id_to_i = {s.id: i for i, s in enumerate(confirmed_segs)}
    cursor_t = None
    for piv in confirmed_piv:
        if not piv.sub_move_ids:
            continue
        start_id = piv.sub_move_ids[0]
        if start_id not in id_to_i:
            continue
        start_i = id_to_i[start_id]
        if cursor_t is not None:
            # combine law: next Move starts at previous confirmed end
            found = None
            for i, s in enumerate(confirmed_segs):
                if s.t_start == cursor_t:
                    found = i
                    break
            if found is not None:
                start_i = found
        last_sub = piv.sub_move_ids[-1]
        after = id_to_i.get(last_sub, start_i) + 1
        end_i = None
        end_reason = ""
        rev = _third_then_reverse(piv, confirmed_segs, after)
        if rev is not None:
            end_i = rev
            end_reason = "third_then_reverse"
        if end_i is None:
            fc = _first_class_index(piv, confirmed_segs, start_i, after, macd)
            if fc is not None:
                end_i = fc
                end_reason = "first_class"
        last_i = id_to_i.get(last_sub, start_i)
        if end_i is None:
            if last_i >= start_i:
                moves.append(
                    _move_from_children(
                        "1m", confirmed_segs, start_i, last_i, "candidate", "", [piv.id]
                    )
                )
            continue
        if end_i < start_i:
            continue
        status = "confirmed" if _pivot_confirmed(piv) else "candidate"
        mv = _move_from_children(
            "1m", confirmed_segs, start_i, end_i, status, end_reason, [piv.id]
        )
        moves.append(mv)
        if status == "confirmed":
            cursor_t = mv.t_end
    return moves


def build_upper_moves(
    tf: str,
    child_moves: Sequence[Move],
    pivots: Sequence[Pivot],
    macd: Optional[list] = None,
) -> list:
    """5m/30m Move: confirmed child moves + this-level pivot. source=P17+F."""
    confirmed_children = [m for m in child_moves if m.status == "confirmed"]
    moves: list = []
    if not pivots or not confirmed_children:
        return moves
    id_to_i = {m.id: i for i, m in enumerate(confirmed_children)}
    cursor_t = None
    for piv in pivots:
        if not _pivot_confirmed(piv) or not piv.sub_move_ids:
            continue
        start_id = piv.sub_move_ids[0]
        if start_id not in id_to_i:
            continue
        start_i = id_to_i[start_id]
        if cursor_t is not None:
            for i, m in enumerate(confirmed_children):
                if m.t_start == cursor_t:
                    start_i = i
                    break
        last_id = piv.sub_move_ids[-1]
        last_i = id_to_i.get(last_id, start_i)
        after = last_i + 1
        end_i = None
        end_reason = ""
        rev = _third_then_reverse(piv, confirmed_children, after)
        if rev is not None:
            end_i = rev
            end_reason = "third_then_reverse"
        if end_i is None:
            fc = _first_class_index(piv, confirmed_children, start_i, after, macd)
            if fc is not None:
                end_i = fc
                end_reason = "first_class"
        if end_i is None and piv.lifecycle == "ended" and last_i + 2 < len(confirmed_children):
            end_i = last_i + 2
            end_reason = "pivot_ended"
        if end_i is None:
            if last_i >= start_i:
                moves.append(
                    _move_from_children(
                        tf, confirmed_children, start_i, last_i, "candidate", "", [piv.id]
                    )
                )
            continue
        children_ok = all(
            confirmed_children[i].status == "confirmed" for i in range(start_i, end_i + 1)
        )
        status = "confirmed" if children_ok and _pivot_confirmed(piv) else "candidate"
        mv = _move_from_children(
            tf, confirmed_children, start_i, end_i, status, end_reason, [piv.id]
        )
        moves.append(mv)
        if status == "confirmed":
            cursor_t = mv.t_end
    return moves


def confirmed_moves(moves: Sequence[Move]) -> list:
    return [m for m in moves if m.status == "confirmed"]
