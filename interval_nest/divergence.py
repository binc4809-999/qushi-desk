# -*- coding: utf-8 -*-
"""Algorithms 11 and 14.1 three-state force compare. source=P24,P37,P61 + F."""
from __future__ import annotations

from typing import Optional

from interval_nest.macd import area_compare, area_same_sign, assert_same_tf


def new_extreme(direction: str, c_high: int, c_low: int, ref_high: int, ref_low: int) -> bool:
    if direction == "up":
        return c_high > ref_high
    return c_low < ref_low


def three_state(
    *,
    direction: str,
    c_high: int,
    c_low: int,
    a_high: int,
    a_low: int,
    area_c: Optional[float],
    area_a: Optional[float],
    tf_c: str,
    tf_a: str,
) -> dict:
    """Exactly one of: no_new_extreme | veto | candidate_or_wait.

    No new extreme does not veto S; caller must drill down.
    """
    assert_same_tf(tf_c, tf_a)
    if direction == "down":
        newer = c_low < a_low
    else:
        newer = c_high > a_high
    cmp = area_compare(area_a, area_c)
    if not newer:
        return {
            "state": "no_new_extreme",
            "divergence": False,
            "veto": False,
            "drill": True,
            "area_cmp": cmp,
        }
    if cmp == "not_evaluable":
        return {
            "state": "not_evaluable",
            "divergence": False,
            "veto": False,
            "drill": False,
            "area_cmp": cmp,
        }
    if cmp == "not_shrunk":
        return {
            "state": "force_not_shrunk",
            "divergence": False,
            "veto": True,
            "drill": False,
            "area_cmp": cmp,
        }
    return {
        "state": "force_shrunk",
        "divergence": True,
        "veto": False,
        "drill": True,
        "candidate": True,
        "area_cmp": cmp,
    }


def trend_new_extreme_up(c_high: int, recorded_high_before_c: int) -> bool:
    """Must beat recorded trend high including last pivot GG. source=P37+F."""
    return c_high > recorded_high_before_c


def trend_new_extreme_down(c_low: int, recorded_low_before_c: int) -> bool:
    return c_low < recorded_low_before_c


def trend_divergence_ok(
    *,
    c_high: int,
    b_high: int,
    last_pivot_gg: int,
    recorded_high_before_c: int,
) -> bool:
    """c high above b high but below B.GG => no trend divergence. fixture 38."""
    rec = max(recorded_high_before_c, last_pivot_gg, b_high)
    return trend_new_extreme_up(c_high, rec)
