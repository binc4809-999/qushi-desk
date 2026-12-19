# -*- coding: utf-8 -*-
"""Main loop: resolve, warmup, closed bars, recursion, alerts. No orders."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

from interval_nest.closed import check_closed_and_gaps, warmup_window_ok
from interval_nest.config import CONFIG
from interval_nest.emailer import credentials_ready, format_alert_body, send_alert_email
from interval_nest.events import build_event, summary_line, utc_iso
from interval_nest.exchange import (
    ExchangeError,
    fetch_klines,
    fetch_warmup,
    resolve_base,
    resolve_contract,
    server_time_ms,
    exchange_info,
)
from interval_nest.macd import area_same_sign
from interval_nest.models import SymbolState
from interval_nest.nest import (
    evaluate_first_buy,
    evaluate_first_sell,
    evaluate_s_buy,
    evaluate_s_sell,
    should_push,
)
from interval_nest.persist import allow_emit, load_state, mark_emit, save_state
from interval_nest.structure import aligned_1m_cut, recurse_symbol
from interval_nest.trend import trend_status_from_pivots


ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "interval_nest" / "state"
LOG_DIR = ROOT / "interval_nest" / "logs"


def _now_ms() -> int:
    return int(time.time() * 1000)


def resolve_all(info: Optional[dict] = None) -> dict:
    out = {}
    data = info
    if data is None:
        try:
            data = exchange_info()
        except Exception as exc:  # noqa: BLE001
            for key, contract in CONFIG.CONTRACTS:
                out[key] = {
                    "ok": False,
                    "status": "data_gap",
                    "reason": f"exchange_info_failed:{type(exc).__name__}",
                    "symbol": key,
                    "contract_id": contract,
                }
            return out
    for key, _contract in CONFIG.CONTRACTS:
        out[key] = resolve_contract(key, data)
    return out


def load_symbol_bars(meta: dict, base: str) -> dict:
    tick = meta["tick_size"]
    cid = meta["contract_id"]
    # Fetch one extra bar so dropping the still-forming candle still leaves warmup.
    b1 = fetch_warmup(cid, "1m", tick, CONFIG.WARMUP_1M_BARS + 2, base=base)
    b5 = fetch_warmup(cid, "5m", tick, CONFIG.WARMUP_5M_BARS + 2, base=base)
    b30 = fetch_warmup(cid, "30m", tick, CONFIG.WARMUP_30M_BARS + 2, base=base)
    return {"1m": b1, "5m": b5, "30m": b30}


def gap_bundle(bars: dict, now_ms: int, exchange_ms: Optional[int], local_ms: int, backfill: str) -> dict:
    g1 = check_closed_and_gaps(
        bars["1m"], "1m", now_ms, local_utc_ms=local_ms, exchange_time_ms=exchange_ms,
        rest_backfill_status=backfill, warmup_required=CONFIG.WARMUP_1M_BARS,
    )
    g5 = check_closed_and_gaps(
        bars["5m"], "5m", now_ms, local_utc_ms=local_ms, exchange_time_ms=exchange_ms,
        rest_backfill_status=backfill, warmup_required=CONFIG.WARMUP_5M_BARS,
    )
    g30 = check_closed_and_gaps(
        bars["30m"], "30m", now_ms, local_utc_ms=local_ms, exchange_time_ms=exchange_ms,
        rest_backfill_status=backfill, warmup_required=CONFIG.WARMUP_30M_BARS,
    )
    # Compare the frozen warmup window, not the spare bars fetched to survive the forming candle.
    n1 = min(len(g1.closed), CONFIG.WARMUP_1M_BARS)
    n5 = min(len(g5.closed), CONFIG.WARMUP_5M_BARS)
    n30 = min(len(g30.closed), CONFIG.WARMUP_30M_BARS)
    if g1.ok:
        g1.closed = g1.closed[-CONFIG.WARMUP_1M_BARS :]
    if g5.ok:
        g5.closed = g5.closed[-CONFIG.WARMUP_5M_BARS :]
    if g30.ok:
        g30.closed = g30.closed[-CONFIG.WARMUP_30M_BARS :]
    ok_w, reason_w = warmup_window_ok(n1, n5, n30)
    data_gap = (not g1.ok) or (not g5.ok) or (not g30.ok) or (not ok_w)
    reason = ""
    if not ok_w:
        reason = reason_w
    elif not g1.ok:
        reason = g1.reason or "gap_1m"
    elif not g5.ok:
        reason = g5.reason or "gap_5m"
    elif not g30.ok:
        reason = g30.reason or "gap_30m"
    return {
        "data_gap": data_gap,
        "reason": reason,
        "1m": g1,
        "5m": g5,
        "30m": g30,
    }


def _last_confirmed(items, pred=None):
    seq = [x for x in items if getattr(x, "status", "") == "confirmed" or getattr(x, "lifecycle", "") in ("confirmed", "extending", "leaving", "ended", "leave_candidate")]
    if pred:
        seq = [x for x in seq if pred(x)]
    return seq[-1] if seq else None


def build_live_context(symbol: str, meta: dict, rec: dict, gaps: dict, trigger_bar) -> dict:
    d1, d5, d30 = rec["1m"], rec["5m"], rec["30m"]
    pivots = d30.pivots
    piv = None
    for p in reversed(pivots):
        if p.status == "confirmed" or p.lifecycle in ("confirmed", "extending", "leave_candidate", "leaving"):
            piv = p
            break
    moves_5 = d5.moves
    leave = None
    retest = None
    a5 = None
    if piv is not None:
        after = [m for m in moves_5 if m.t_start >= piv.t_end]
        ups = [m for m in after if m.direction == "up"]
        if ups:
            leave = ups[0]
            downs = [m for m in after if m.direction == "down" and m.t_start >= leave.t_end]
            if downs:
                retest = downs[0]
        downs_before = [m for m in moves_5 if m.direction == "down" and m.t_end <= (leave.t_start if leave else piv.t_end)]
        if downs_before:
            a5 = downs_before[-1]
    segs_1m = d1.segments
    r5_start = retest.t_start if retest else 0
    r5_end = retest.t_end if retest else 0
    win_segs = [s for s in segs_1m if s.t_start >= r5_start and s.t_end <= (r5_end or 10**18)]
    downs_1 = [s for s in win_segs if s.direction == "down"]
    a1 = downs_1[-2] if len(downs_1) >= 2 else None
    c1 = downs_1[-1] if downs_1 else None
    macd5 = d5.macd
    macd1 = d1.macd
    area_a5 = area_same_sign(macd5, a5.t_start, a5.t_end, "down") if a5 else None
    area_r5 = area_same_sign(macd5, retest.t_start, retest.t_end, "down") if retest else None
    area_a1 = area_same_sign(macd1, a1.t_start, a1.t_end, "down") if a1 else None
    area_c1 = area_same_sign(macd1, c1.t_start, c1.t_end, "down") if c1 else None
    later_low_below = False
    if piv and leave:
        for m in moves_5:
            if m.t_start >= leave.t_end and m.low < piv.zg and m.status == "confirmed":
                later_low_below = True
    ctx = {
        "symbol": meta.get("contract_id") or symbol,
        "exchange": meta.get("exchange", CONFIG.EXCHANGE),
        "tick_size": meta.get("tick_size", "1"),
        "data_gap": gaps["data_gap"] or (not rec.get("closure_ok", True)),
        "reason": gaps["reason"] if gaps["data_gap"] else ("" if rec.get("closure_ok", True) else "recursion_open"),
        "pivots_30m": pivots,
        "pivot": piv,
        "pivot_traced": bool(rec.get("closure_ok", True) and piv is not None),
        "leave_up_confirmed": bool(leave and leave.status == "confirmed" and piv and leave.end_price > piv.zg),
        "leave_confirmed": bool(leave and leave.status == "confirmed"),
        "later_5m_low_below_zg": later_low_below,
        "leave_id": leave.id if leave else "",
        "retest_id": retest.id if retest else "",
        "retest_low": retest.low if retest else None,
        "retest_confirmed": bool(retest and retest.status == "confirmed"),
        "first_retest": True,
        "r5_high": retest.high if retest else 0,
        "r5_low": retest.low if retest else 0,
        "a5_high": a5.high if a5 else 0,
        "a5_low": a5.low if a5 else 0,
        "area_r5": area_r5,
        "area_a5": area_a5,
        "area_tf_a5": "5m",
        "r5_t_start": r5_start,
        "r5_t_end": r5_end,
        "now_cut": trigger_bar.t if trigger_bar else r5_end,
        "a1_t_start": a1.t_start if a1 else 0,
        "a1_t_end": a1.t_end if a1 else 0,
        "c1_t_start": c1.t_start if c1 else 0,
        "c1_t_end": c1.t_end if c1 else 0,
        "c1_high": c1.high if c1 else 0,
        "c1_low": c1.low if c1 else 0,
        "a1_high": a1.high if a1 else 0,
        "a1_low": a1.low if a1 else 0,
        "area_c1": area_c1,
        "area_a1": area_a1,
        "area_tf_a1": "1m",
        "div_1m_confirmed": False,
        "ids_traceable": bool(piv and leave and retest),
        "bars_closed": True,
        "trigger_bar_ts": utc_iso(trigger_bar.t) if trigger_bar else "",
        "first_seen_ts": utc_iso(trigger_bar.t) if trigger_bar else "",
        "ts": utc_iso(_now_ms()),
        "price": trigger_bar.c if trigger_bar else 0,
        "compare_seg_id": a5.id if a5 else "",
        "compare_seg_1m_a": a1.id if a1 else "",
        "compare_seg_1m_c": c1.id if c1 else "",
        "trend_status": trend_status_from_pivots(pivots, "up"),
    }
    if c1 and a1 and area_c1 and area_a1 and c1.low < a1.low and area_c1 < area_a1:
        ctx["div_1m_confirmed"] = c1.status == "confirmed"
    return ctx


def emit_and_mail(events: list, symbol_key: str, mail: bool) -> list:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / f"{symbol_key}.json"
    st = load_state(path)
    emitted = set(st.get("emitted_signal_ids") or [])
    cooldown = set(st.get("cooldown_keys") or [])
    kept = []
    log_path = LOG_DIR / f"{symbol_key}.jsonl"
    for ev in events:
        line = json.dumps(ev, ensure_ascii=False)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(summary_line(ev))
        if not should_push(ev):
            kept.append(ev)
            continue
        if not allow_emit(ev, emitted, cooldown):
            continue
        mark_emit(ev, emitted, cooldown)
        kept.append(ev)
        if mail and credentials_ready():
            subj = f"[interval-nest] {ev.get('symbol')} {ev.get('kind')} {ev.get('nest_stage')}"
            send_alert_email(subj, format_alert_body(ev))
        elif mail and not credentials_ready():
            print("email skipped: set ALERT_SMTP_USER, ALERT_SMTP_PASSWORD, ALERT_EMAIL_TO")
    save_state(path, emitted, cooldown, int(st.get("structure_version") or 0) + 1)
    return kept


def run_once(mail: bool = True) -> list:
    local = _now_ms()
    try:
        base = resolve_base()
        exch = server_time_ms(base)
    except Exception as exc:  # noqa: BLE001
        ev = build_event(
            kind="data_gap",
            nest_stage="invalid",
            status="data_gap",
            data_gap=True,
            reason=f"exchange_unreachable:{type(exc).__name__}",
            symbol="",
        )
        print(summary_line(ev))
        return [ev]
    now = exch
    resolved = resolve_all()
    all_events = []
    for key, _c in CONFIG.CONTRACTS:
        meta = resolved[key]
        if not meta.get("ok"):
            kind = "skipped" if meta.get("status") == "skipped" else "data_gap"
            ev = build_event(
                symbol=meta.get("contract_id") or key,
                kind=kind,
                nest_stage="invalid",
                status=meta.get("status") or kind,
                data_gap=kind == "data_gap",
                reason=meta.get("reason") or kind,
            )
            print(summary_line(ev))
            all_events.append(ev)
            continue
        try:
            bars = load_symbol_bars(meta, base)
        except ExchangeError as exc:
            ev = build_event(
                symbol=meta["contract_id"],
                kind="data_gap",
                nest_stage="invalid",
                status="data_gap",
                data_gap=True,
                reason=str(exc),
            )
            print(summary_line(ev))
            all_events.append(ev)
            continue
        gaps = gap_bundle(bars, now, exch, local, "ok")
        if gaps["data_gap"]:
            ev = build_event(
                symbol=meta["contract_id"],
                kind="data_gap",
                nest_stage="invalid",
                status="data_gap",
                data_gap=True,
                reason=gaps["reason"],
                clock_skew_ms=gaps["1m"].clock_skew_ms or 0,
                expected_last_bar_ts=utc_iso(gaps["1m"].expected_last_bar_ts),
                rest_backfill_status="ok",
            )
            print(summary_line(ev))
            all_events.append(ev)
            continue
        rec = recurse_symbol(gaps["1m"].closed, gaps["5m"].closed, gaps["30m"].closed)
        last_1m = gaps["1m"].closed[-1] if gaps["1m"].closed else None
        if last_1m and not aligned_1m_cut(last_1m.t, gaps["1m"].closed, "5m"):
            ev = build_event(
                symbol=meta["contract_id"],
                kind="data_gap",
                nest_stage="invalid",
                status="data_gap",
                data_gap=True,
                reason="utc_cut_mismatch",
            )
            print(summary_line(ev))
            all_events.append(ev)
            continue
        ctx = build_live_context(key, meta, rec, gaps, last_1m)
        # first_* then s_* ; both may fire
        evs = []
        evs.extend(evaluate_first_sell(ctx))
        evs.extend(evaluate_first_buy(ctx))
        evs.extend(evaluate_s_buy(ctx))
        evs.extend(evaluate_s_sell(ctx))
        kept = emit_and_mail(evs, key, mail=mail)
        all_events.extend(kept)
        if not kept:
            print(
                f"{meta['contract_id']} scan ok nest_stage=none "
                f"pivots30={len(rec['30m'].pivots)} moves5={len(rec['5m'].moves)} "
                f"reason=no_confirmed_alert"
            )
    return all_events


def run_loop(interval_sec: int = 15, mail: bool = True) -> None:
    while True:
        run_once(mail=mail)
        time.sleep(interval_sec)
