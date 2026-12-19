# -*- coding: utf-8 -*-
"""JSON alert schema. source=S section 22."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional

from interval_nest.config import CONFIG
from interval_nest.models import JSON_KEYS, empty_pivot_dict
from interval_nest.ticks import ticks_to_json_number


def utc_iso(ms: Optional[int]) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%f"
    )[:-3] + "Z"


def structure_key(symbol: str, kind: str, pivot_id: str, leave_id: str, retest_id: str) -> str:
    return f"{symbol}|{kind}|{pivot_id}|{leave_id}|{retest_id}"


def signal_id(
    symbol: str,
    kind: str,
    pivot_id: str,
    leave_id: str,
    retest_id: str,
    trigger_or_seen: str,
) -> str:
    raw = f"{symbol}|{kind}|{pivot_id}|{leave_id}|{retest_id}|{trigger_or_seen}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def pivot_payload(piv, tick_size: str) -> dict:
    if piv is None:
        return empty_pivot_dict()
    return {
        "id": piv.id,
        "zd": ticks_to_json_number(piv.zd, tick_size) if tick_size else piv.zd,
        "zg": ticks_to_json_number(piv.zg, tick_size) if tick_size else piv.zg,
        "dd": ticks_to_json_number(piv.dd, tick_size) if tick_size else piv.dd,
        "gg": ticks_to_json_number(piv.gg, tick_size) if tick_size else piv.gg,
        "g": ticks_to_json_number(piv.g, tick_size) if tick_size else piv.g,
        "d": ticks_to_json_number(piv.d, tick_size) if tick_size else piv.d,
        "lifecycle": piv.lifecycle,
        "sub_move_ids": list(piv.sub_move_ids),
    }


def build_event(**kwargs: Any) -> dict:
    ev = {
        "ts": kwargs.get("ts") or utc_iso(kwargs.get("ts_ms")),
        "signal_id": kwargs.get("signal_id", ""),
        "structure_key": kwargs.get("structure_key", ""),
        "symbol": kwargs.get("symbol", ""),
        "exchange": kwargs.get("exchange", CONFIG.EXCHANGE),
        "kind": kwargs.get("kind", ""),
        "nest_stage": kwargs.get("nest_stage", ""),
        "structure_status": kwargs.get("structure_status", "candidate"),
        "trend_status": kwargs.get("trend_status", "none"),
        "tf_large": CONFIG.TF_L,
        "tf_mid": CONFIG.TF_M,
        "tf_small": CONFIG.TF_S,
        "nest_path": list(CONFIG.NEST_PATH),
        "nest_context_valid": bool(kwargs.get("nest_context_valid", False)),
        "pivot": kwargs.get("pivot") or empty_pivot_dict(),
        "leave_seg_id": kwargs.get("leave_seg_id", ""),
        "retest_seg_id": kwargs.get("retest_seg_id", ""),
        "compare_seg_id": kwargs.get("compare_seg_id", ""),
        "compare_seg_1m_a": kwargs.get("compare_seg_1m_a", ""),
        "compare_seg_1m_c": kwargs.get("compare_seg_1m_c", ""),
        "status": kwargs.get("status", "ok"),
        "nest_level": CONFIG.NEST_LEVEL,
        "divergence_kind": kwargs.get("divergence_kind", "none"),
        "first_seen_ts": kwargs.get("first_seen_ts", ""),
        "confirm_ts": kwargs.get("confirm_ts", ""),
        "trigger_bar_ts": kwargs.get("trigger_bar_ts", ""),
        "trigger_price_rule": CONFIG.TRIGGER_PRICE_RULE,
        "price": kwargs.get("price", 0),
        "invalidation_price": kwargs.get("invalidation_price", 0),
        "macd_tf": kwargs.get("macd_tf", "1m"),
        "macd_area_this": kwargs.get("macd_area_this", 0),
        "macd_area_ref": kwargs.get("macd_area_ref", 0),
        "dif_pulled_zero": bool(kwargs.get("dif_pulled_zero", False)),
        "data_gap": bool(kwargs.get("data_gap", False)),
        "ws_last_packet_ts": kwargs.get("ws_last_packet_ts", ""),
        "rest_backfill_status": kwargs.get("rest_backfill_status", "idle"),
        "clock_skew_ms": kwargs.get("clock_skew_ms") or 0,
        "expected_last_bar_ts": kwargs.get("expected_last_bar_ts", ""),
        "reason": kwargs.get("reason", ""),
        "source_layer": kwargs.get("source_layer", "S"),
    }
    for k in JSON_KEYS:
        if k not in ev:
            raise RuntimeError(f"missing json key {k}")
    return ev


def summary_line(ev: dict) -> str:
    return (
        f"{ev.get('symbol')} {ev.get('kind')} {ev.get('nest_stage')} "
        f"price={ev.get('price')} pivot={((ev.get('pivot') or {}).get('id'))} "
        f"reason={ev.get('reason')}"
    )
