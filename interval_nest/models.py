# -*- coding: utf-8 -*-
"""Shared dataclasses. Prices inside the engine are integer ticks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class RawBar:
    t: int
    o: int
    h: int
    l: int
    c: int
    closed: bool = True
    tf: str = "1m"


@dataclass
class ProcessedBar:
    j: int
    t: int
    h: int
    l: int
    raw_start: int
    raw_end: int
    status: str = "confirmed"


@dataclass
class Fractal:
    kind: str  # T or B
    j: int
    price: int
    t: int
    status: str = "confirmed"
    high_bar_h: int = 0
    high_bar_l: int = 0
    low_bar_h: int = 0
    low_bar_l: int = 0


@dataclass
class Bi:
    id: str
    direction: str
    start: Fractal
    end: Fractal
    high: int
    low: int
    status: str = "candidate"


@dataclass
class Segment:
    id: str
    tf: str
    direction: str
    start_bi: int
    end_bi: int
    t_start: int
    t_end: int
    high: int
    low: int
    start_price: int
    end_price: int
    status: str = "candidate"
    bi_ids: list = field(default_factory=list)


@dataclass
class Move:
    id: str
    tf: str
    direction: str
    t_start: int
    t_end: int
    high: int
    low: int
    start_price: int
    end_price: int
    status: str = "candidate"
    pivot_ids: list = field(default_factory=list)
    child_ids: list = field(default_factory=list)
    end_reason: str = ""


@dataclass
class Pivot:
    id: str
    tf: str
    zd: int
    zg: int
    gg: int
    g: int
    d: int
    dd: int
    lifecycle: str
    direction_form: str
    z_ids: list = field(default_factory=list)
    sub_move_ids: list = field(default_factory=list)
    t_start: int = 0
    t_end: int = 0
    status: str = "candidate"


@dataclass
class MacdPoint:
    t: int
    dif: Optional[float]
    dea: Optional[float]
    hist: Optional[float]
    valid: bool


@dataclass
class GapResult:
    ok: bool
    closed: list
    data_gap: bool
    reason: str = ""
    expected_last_bar_ts: Optional[int] = None
    clock_skew_ms: Optional[int] = None
    exchange_time_ms: Optional[int] = None
    local_utc_ms: int = 0
    missing: int = 0


@dataclass
class TfStructure:
    tf: str
    processed: list = field(default_factory=list)
    fractals: list = field(default_factory=list)
    bis: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    pivots: list = field(default_factory=list)
    moves: list = field(default_factory=list)
    macd: list = field(default_factory=list)
    include_status: str = "confirmed"
    flags: list = field(default_factory=list)


@dataclass
class SymbolState:
    symbol: str
    contract_id: str = ""
    exchange: str = "binance_usdm"
    tick_size: str = ""
    multiplier: str = "1"
    session: str = "24x7"
    status: str = "ok"
    reason: str = ""
    structures: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    cooldown_keys: set = field(default_factory=set)
    emitted_signal_ids: set = field(default_factory=set)
    structure_version: int = 0
    rest_backfill_status: str = "idle"
    ws_last_packet_ms: Optional[int] = None
    extras: dict = field(default_factory=dict)


def empty_pivot_dict() -> dict:
    return {
        "id": "",
        "zd": 0,
        "zg": 0,
        "dd": 0,
        "gg": 0,
        "g": 0,
        "d": 0,
        "lifecycle": "",
        "sub_move_ids": [],
    }


JSON_KEYS = (
    "ts",
    "signal_id",
    "structure_key",
    "symbol",
    "exchange",
    "kind",
    "nest_stage",
    "structure_status",
    "trend_status",
    "tf_large",
    "tf_mid",
    "tf_small",
    "nest_path",
    "nest_context_valid",
    "pivot",
    "leave_seg_id",
    "retest_seg_id",
    "compare_seg_id",
    "compare_seg_1m_a",
    "compare_seg_1m_c",
    "status",
    "nest_level",
    "divergence_kind",
    "first_seen_ts",
    "confirm_ts",
    "trigger_bar_ts",
    "trigger_price_rule",
    "price",
    "invalidation_price",
    "macd_tf",
    "macd_area_this",
    "macd_area_ref",
    "dif_pulled_zero",
    "data_gap",
    "ws_last_packet_ts",
    "rest_backfill_status",
    "clock_skew_ms",
    "expected_last_bar_ts",
    "reason",
    "source_layer",
)
