# -*- coding: utf-8 -*-
"""Algorithm 10 and 13: range vs trend, S environment. source=P17-P21 + S."""
from __future__ import annotations

from typing import Sequence

from interval_nest.pivot import expansion, trend_continue_down, trend_continue_up


def trend_status_from_pivots(pivots: Sequence, side: str) -> str:
    confirmed = [
        p
        for p in pivots
        if p.lifecycle in ("confirmed", "extending", "leave_candidate", "leaving", "ended")
        or p.status == "confirmed"
    ]
    if len(confirmed) >= 2:
        a, b = confirmed[-2], confirmed[-1]
        if side == "up" and trend_continue_up(a, b):
            return "confirmed"
        if side == "down" and trend_continue_down(a, b):
            return "confirmed"
        if expansion(a, b):
            return "none"
        return "none"
    if len(confirmed) == 1:
        return "candidate"
    return "none"


def s_buy_env(
    *,
    pivots_30m: Sequence,
    leave_up_confirmed: bool,
    later_5m_low_below_zg: bool,
    pivot_traced: bool,
) -> dict:
    if not pivot_traced:
        return {"ok": False, "trend_status": "none", "reason": "pivot_untraced"}
    confirmed = [
        p
        for p in pivots_30m
        if p.status == "confirmed"
        or p.lifecycle in ("confirmed", "extending", "leave_candidate", "leaving", "ended")
    ]
    if len(confirmed) >= 2:
        a, b = confirmed[-2], confirmed[-1]
        if trend_continue_up(a, b):
            return {"ok": True, "trend_status": "confirmed", "pivot": b, "reason": ""}
        return {"ok": False, "trend_status": "none", "reason": "trend_overlap_reject"}
    if len(confirmed) == 1:
        z = confirmed[0]
        if leave_up_confirmed and not later_5m_low_below_zg:
            return {"ok": True, "trend_status": "candidate", "pivot": z, "reason": ""}
        return {"ok": False, "trend_status": "none", "reason": "range_no_s"}
    return {"ok": False, "trend_status": "none", "reason": "no_pivot"}


def s_sell_env(
    *,
    pivots_30m: Sequence,
    leave_down_confirmed: bool,
    later_5m_high_above_zd: bool,
    pivot_traced: bool,
) -> dict:
    if not pivot_traced:
        return {"ok": False, "trend_status": "none", "reason": "pivot_untraced"}
    confirmed = [
        p
        for p in pivots_30m
        if p.status == "confirmed"
        or p.lifecycle in ("confirmed", "extending", "leave_candidate", "leaving", "ended")
    ]
    if len(confirmed) >= 2:
        a, b = confirmed[-2], confirmed[-1]
        if trend_continue_down(a, b):
            return {"ok": True, "trend_status": "confirmed", "pivot": b, "reason": ""}
        return {"ok": False, "trend_status": "none", "reason": "trend_overlap_reject"}
    if len(confirmed) == 1:
        z = confirmed[0]
        if leave_down_confirmed and not later_5m_high_above_zd:
            return {"ok": True, "trend_status": "candidate", "pivot": z, "reason": ""}
        return {"ok": False, "trend_status": "none", "reason": "range_no_s"}
    return {"ok": False, "trend_status": "none", "reason": "no_pivot"}
