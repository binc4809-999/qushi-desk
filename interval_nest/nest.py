# -*- coding: utf-8 -*-
"""Algorithms 12-17: third-class, nest, first points, veto, state. source=P20/P21/P61+S."""
from __future__ import annotations

from typing import Optional

from interval_nest.config import CONFIG
from interval_nest.divergence import three_state
from interval_nest.events import build_event, pivot_payload, signal_id, structure_key, utc_iso
from interval_nest.pivot import third_buy_price, third_sell_price
from interval_nest.trend import s_buy_env, s_sell_env


def nest_context_valid_buy(
    *,
    pivot_confirmed: bool,
    leave_confirmed: bool,
    first_retest: bool,
    div_in_window: bool,
    ids_traceable: bool,
) -> bool:
    return (
        pivot_confirmed
        and leave_confirmed
        and first_retest
        and div_in_window
        and ids_traceable
    )


def in_window(t_start: int, t_end: int, a_start: int, a_end: int) -> bool:
    return a_start >= t_start and a_end <= t_end and a_start >= t_start


def evaluate_s_buy(ctx: dict) -> list:
    """Scan S buy. ctx is a structure snapshot (live or fixture)."""
    events = []
    symbol = ctx["symbol"]
    tick = ctx.get("tick_size", "1")
    if ctx.get("skipped"):
        events.append(
            build_event(
                symbol=symbol,
                kind="skipped",
                nest_stage="invalid",
                status="skipped",
                reason=ctx.get("reason", "no_usdt_perp"),
                source_layer="S",
            )
        )
        return events
    if ctx.get("data_gap"):
        events.append(
            build_event(
                symbol=symbol,
                kind="data_gap",
                nest_stage="invalid",
                status="data_gap",
                data_gap=True,
                reason=ctx.get("reason", "data_gap"),
                source_layer="S",
            )
        )
        return events
    if not ctx.get("bars_closed", True):
        return events  # unclosed 1m: no level_confirmed

    env = s_buy_env(
        pivots_30m=ctx.get("pivots_30m") or [],
        leave_up_confirmed=bool(ctx.get("leave_up_confirmed")),
        later_5m_low_below_zg=bool(ctx.get("later_5m_low_below_zg")),
        pivot_traced=bool(ctx.get("pivot_traced", True)),
    )
    piv = ctx.get("pivot") or env.get("pivot")
    if not env["ok"] or piv is None:
        return events

    zg = piv.zg
    zd = piv.zd
    retest_low = ctx.get("retest_low")
    leave_id = ctx.get("leave_id", "")
    retest_id = ctx.get("retest_id", "")
    first_retest = bool(ctx.get("first_retest", True))
    retest_confirmed = bool(ctx.get("retest_confirmed"))
    leave_confirmed = bool(ctx.get("leave_confirmed", ctx.get("leave_up_confirmed")))

    # veto: retest closed low < ZG
    if retest_low is not None and retest_low < zg:
        kind = "s_buy_veto"
        sk = structure_key(symbol, "s_buy", piv.id, leave_id, retest_id)
        events.append(
            _sig(
                ctx,
                kind=kind,
                nest_stage="invalid",
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="retest_low_below_zg",
                source_layer="P",
            )
        )
        return events

    if not first_retest:
        return events  # second retest is not third-class, no S

    if not leave_confirmed:
        return events

    # 5m three-state
    st5 = three_state(
        direction="down",
        c_high=ctx.get("r5_high", 0),
        c_low=ctx.get("r5_low", retest_low or 0),
        a_high=ctx.get("a5_high", 0),
        a_low=ctx.get("a5_low", 0),
        area_c=ctx.get("area_r5"),
        area_a=ctx.get("area_a5"),
        tf_c="5m",
        tf_a=ctx.get("area_tf_a5", "5m"),
    )
    if st5["veto"]:
        events.append(
            _sig(
                ctx,
                kind="s_buy_veto",
                nest_stage="invalid",
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="5m_force_not_shrunk",
                macd_tf="5m",
                macd_area_this=ctx.get("area_r5") or 0,
                macd_area_ref=ctx.get("area_a5") or 0,
                source_layer="P",
            )
        )
        return events

    # drill 1m inside R5 window
    win_start = ctx.get("r5_t_start", 0)
    win_end = ctx.get("r5_t_end", 0)
    a1_start = ctx.get("a1_t_start", win_start)
    a1_end = ctx.get("a1_t_end", win_end)
    c1_start = ctx.get("c1_t_start", win_start)
    c1_end = ctx.get("c1_t_end", win_end)
    div_in_window = in_window(win_start, win_end if retest_confirmed else ctx.get("now_cut", win_end), c1_start, c1_end)
    # also require A1 in window
    if not in_window(win_start, win_end if retest_confirmed else ctx.get("now_cut", win_end), a1_start, a1_end):
        div_in_window = False

    ncv = nest_context_valid_buy(
        pivot_confirmed=True,
        leave_confirmed=leave_confirmed,
        first_retest=first_retest,
        div_in_window=div_in_window,
        ids_traceable=bool(ctx.get("ids_traceable", True)),
    )

    st1 = three_state(
        direction="down",
        c_high=ctx.get("c1_high", 0),
        c_low=ctx.get("c1_low", 0),
        a_high=ctx.get("a1_high", 0),
        a_low=ctx.get("a1_low", 0),
        area_c=ctx.get("area_c1"),
        area_a=ctx.get("area_a1"),
        tf_c="1m",
        tf_a=ctx.get("area_tf_a1", "1m"),
    )
    if st1["veto"] and st1["state"] == "force_not_shrunk":
        events.append(
            _sig(
                ctx,
                kind="s_buy_veto",
                nest_stage="invalid",
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="1m_force_not_shrunk",
                nest_context_valid=ncv,
                macd_tf="1m",
                source_layer="P",
            )
        )
        return events

    minute_ok = bool(ncv and st1.get("divergence") and ctx.get("div_1m_confirmed", st1.get("divergence")))
    if not ncv and st1.get("divergence"):
        # independent 1m observation only
        if CONFIG.ENABLE_WATCH_ALERT:
            events.append(
                _sig(
                    ctx,
                    kind="nested_warning",
                    nest_stage="nested_warning",
                    structure_status="candidate",
                    trend_status=env["trend_status"],
                    piv=piv,
                    tick=tick,
                    leave_id=leave_id,
                    retest_id=retest_id,
                    reason="nest_context_valid=false",
                    nest_context_valid=False,
                    source_layer="F",
                )
            )
        return events

    if minute_ok and not retest_confirmed:
        events.append(
            _sig(
                ctx,
                kind="nested_warning" if CONFIG.ENABLE_WATCH_ALERT else "nested_warning",
                nest_stage="minute_confirmed",
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="1m_div_before_5m_retest_done",
                nest_context_valid=True,
                divergence_kind=ctx.get("divergence_kind", "consolidation"),
                source_layer="P",
            )
        )
        # ENABLE_WATCH_ALERT false: still return the event for logs; engine filters push
        return events

    sub_ok = retest_confirmed and not st5["veto"]
    price_ok = retest_low is not None and third_buy_price(retest_low, zg)
    if minute_ok and sub_ok and price_ok and ctx.get("bars_closed", True):
        events.append(
            _sig(
                ctx,
                kind="s_buy",
                nest_stage="level_confirmed",
                structure_status="confirmed",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="s_buy_level_confirmed",
                nest_context_valid=True,
                divergence_kind=ctx.get("divergence_kind", "consolidation"),
                confirm=True,
                source_layer="S",
            )
        )
        return events

    if CONFIG.ENABLE_WATCH_ALERT and leave_confirmed:
        stage = "nested_warning" if not retest_confirmed else "structure_watch"
        events.append(
            _sig(
                ctx,
                kind=stage,
                nest_stage=stage,
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=leave_id,
                retest_id=retest_id,
                reason="watch",
                nest_context_valid=ncv,
                source_layer="S",
            )
        )
    return events


def evaluate_s_sell(ctx: dict) -> list:
    events = []
    symbol = ctx["symbol"]
    tick = ctx.get("tick_size", "1")
    if ctx.get("data_gap") or ctx.get("skipped"):
        return evaluate_s_buy(ctx)
    env = s_sell_env(
        pivots_30m=ctx.get("pivots_30m") or [],
        leave_down_confirmed=bool(ctx.get("leave_down_confirmed")),
        later_5m_high_above_zd=bool(ctx.get("later_5m_high_above_zd")),
        pivot_traced=bool(ctx.get("pivot_traced", True)),
    )
    piv = ctx.get("pivot") or env.get("pivot")
    if not env["ok"] or piv is None:
        return events
    retest_high = ctx.get("retest_high")
    if retest_high is not None and retest_high > piv.zd:
        events.append(
            _sig(
                ctx,
                kind="s_sell_veto",
                nest_stage="invalid",
                structure_status="candidate",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=ctx.get("leave_id", ""),
                retest_id=ctx.get("retest_id", ""),
                reason="retest_high_above_zd",
                source_layer="P",
            )
        )
        return events
    # reuse buy path with mirrored flags if full sell fixtures need it
    if (
        ctx.get("retest_confirmed")
        and ctx.get("div_1m_confirmed")
        and ctx.get("leave_down_confirmed")
        and retest_high is not None
        and third_sell_price(retest_high, piv.zd)
        and ctx.get("nest_context_valid", True)
        and ctx.get("bars_closed", True)
        and ctx.get("first_retest", True)
    ):
        events.append(
            _sig(
                ctx,
                kind="s_sell",
                nest_stage="level_confirmed",
                structure_status="confirmed",
                trend_status=env["trend_status"],
                piv=piv,
                tick=tick,
                leave_id=ctx.get("leave_id", ""),
                retest_id=ctx.get("retest_id", ""),
                reason="s_sell_level_confirmed",
                nest_context_valid=True,
                confirm=True,
                source_layer="S",
            )
        )
    return events


def evaluate_first_sell(ctx: dict) -> list:
    if not CONFIG.ENABLE_FIRST_ALERT:
        return []
    if ctx.get("trend_status") != "confirmed":
        return []
    if ctx.get("only_1m_div"):
        return []
    st = three_state(
        direction="up",
        c_high=ctx.get("c_high", 0),
        c_low=ctx.get("c_low", 0),
        a_high=ctx.get("b_high", 0),
        a_low=ctx.get("b_low", 0),
        area_c=ctx.get("area_c"),
        area_a=ctx.get("area_b"),
        tf_c=ctx.get("macd_tf", "30m"),
        tf_a=ctx.get("macd_tf", "30m"),
    )
    if st["state"] == "no_new_extreme":
        return []
    if st["veto"]:
        return [
            _sig(
                ctx,
                kind="first_sell_veto",
                nest_stage="invalid",
                structure_status="candidate",
                trend_status="confirmed",
                piv=ctx.get("pivot"),
                tick=ctx.get("tick_size", "1"),
                leave_id=ctx.get("leave_id", ""),
                retest_id=ctx.get("retest_id", ""),
                reason="first_force_not_shrunk",
                source_layer="P",
            )
        ]
    if (
        st.get("divergence")
        and ctx.get("div_1m_confirmed")
        and ctx.get("leave_5m_confirmed")
        and ctx.get("trend_div_ok")
        and ctx.get("bars_closed", True)
    ):
        return [
            _sig(
                ctx,
                kind="first_sell",
                nest_stage="level_confirmed",
                structure_status="confirmed",
                trend_status="confirmed",
                piv=ctx.get("pivot"),
                tick=ctx.get("tick_size", "1"),
                leave_id=ctx.get("leave_id", ""),
                retest_id=ctx.get("retest_id", ""),
                reason="first_sell_level_confirmed",
                confirm=True,
                source_layer="P",
            )
        ]
    return []


def evaluate_first_buy(ctx: dict) -> list:
    if not CONFIG.ENABLE_FIRST_ALERT:
        return []
    if ctx.get("only_1m_div"):
        return []
    mirrored = dict(ctx)
    # first buy uses down compare; require confirmed downtrend
    if ctx.get("trend_status") != "confirmed":
        return []
    st = three_state(
        direction="down",
        c_high=ctx.get("c_high", 0),
        c_low=ctx.get("c_low", 0),
        a_high=ctx.get("b_high", 0),
        a_low=ctx.get("b_low", 0),
        area_c=ctx.get("area_c"),
        area_a=ctx.get("area_b"),
        tf_c=ctx.get("macd_tf", "30m"),
        tf_a=ctx.get("macd_tf", "30m"),
    )
    if st["state"] == "no_new_extreme" or st["veto"]:
        return []
    if (
        st.get("divergence")
        and ctx.get("div_1m_confirmed")
        and ctx.get("leave_5m_confirmed")
        and ctx.get("trend_div_ok")
        and ctx.get("bars_closed", True)
    ):
        return [
            _sig(
                ctx,
                kind="first_buy",
                nest_stage="level_confirmed",
                structure_status="confirmed",
                trend_status="confirmed",
                piv=ctx.get("pivot"),
                tick=ctx.get("tick_size", "1"),
                leave_id=ctx.get("leave_id", ""),
                retest_id=ctx.get("retest_id", ""),
                reason="first_buy_level_confirmed",
                confirm=True,
                source_layer="P",
            )
        ]
    return []


def _sig(ctx, *, kind, nest_stage, structure_status, trend_status, piv, tick, leave_id, retest_id, reason, source_layer, nest_context_valid=False, divergence_kind="none", confirm=False, macd_tf="1m", macd_area_this=0, macd_area_ref=0):
    symbol = ctx["symbol"]
    sk_kind = kind.replace("_veto", "")
    sk = structure_key(symbol, sk_kind if not kind.endswith("_veto") else kind, piv.id if piv else "", leave_id, retest_id)
    trigger = ctx.get("trigger_bar_ts", "")
    seen = ctx.get("first_seen_ts", trigger)
    sid = signal_id(symbol, kind, piv.id if piv else "", leave_id, retest_id, trigger or seen)
    price = ctx.get("price", 0)
    inv = 0
    if piv is not None:
        if kind.startswith("s_buy"):
            inv = piv.zg if CONFIG.INVALIDATION_S_BUY == "zg" else (ctx.get("retest_low") or 0)
        elif kind.startswith("s_sell"):
            inv = piv.zd if CONFIG.INVALIDATION_S_SELL == "zd" else (ctx.get("retest_high") or 0)
        elif kind.startswith("first_sell"):
            inv = ctx.get("c_high", 0)
        elif kind.startswith("first_buy"):
            inv = ctx.get("c_low", 0)
    from interval_nest.ticks import ticks_to_json_number

    def px(v):
        if tick and isinstance(v, int):
            return ticks_to_json_number(v, tick)
        return v

    return build_event(
        ts=ctx.get("ts", ""),
        ts_ms=ctx.get("ts_ms"),
        signal_id=sid,
        structure_key=sk,
        symbol=symbol,
        exchange=ctx.get("exchange", CONFIG.EXCHANGE),
        kind=kind,
        nest_stage=nest_stage,
        structure_status=structure_status,
        trend_status=trend_status,
        nest_context_valid=nest_context_valid,
        pivot=pivot_payload(piv, tick) if piv is not None else None,
        leave_seg_id=leave_id,
        retest_seg_id=retest_id,
        compare_seg_id=ctx.get("compare_seg_id", ""),
        compare_seg_1m_a=ctx.get("compare_seg_1m_a", ""),
        compare_seg_1m_c=ctx.get("compare_seg_1m_c", ""),
        status="ok",
        divergence_kind=divergence_kind,
        first_seen_ts=seen,
        confirm_ts=trigger if confirm else "",
        trigger_bar_ts=trigger if confirm else "",
        price=px(price) if isinstance(price, int) else price,
        invalidation_price=px(inv) if isinstance(inv, int) else inv,
        macd_tf=macd_tf,
        macd_area_this=macd_area_this or ctx.get("area_c1") or 0,
        macd_area_ref=macd_area_ref or ctx.get("area_a1") or 0,
        dif_pulled_zero=bool(ctx.get("dif_pulled_zero", False)),
        data_gap=False,
        reason=reason,
        source_layer=source_layer,
    )


def should_push(ev: dict) -> bool:
    kind = ev.get("kind")
    stage = ev.get("nest_stage")
    if kind in ("s_buy", "s_sell") and stage == "level_confirmed":
        return True
    if kind in ("first_buy", "first_sell") and stage == "level_confirmed":
        return CONFIG.ENABLE_FIRST_ALERT
    if kind in ("structure_watch", "nested_warning"):
        return CONFIG.ENABLE_WATCH_ALERT
    return False
