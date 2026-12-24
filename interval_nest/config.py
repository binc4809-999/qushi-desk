# -*- coding: utf-8 -*-
"""Frozen configuration. source=S / F as marked in the math spec section 2.

Every threshold lives here. Do not add a second default elsewhere.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # source=S
    TF_L: str = "30m"
    TF_M: str = "5m"
    TF_S: str = "1m"
    BAR_MS_1M: int = 60_000
    BAR_MS_5M: int = 300_000
    BAR_MS_30M: int = 1_800_000
    # source=P77+F
    BI_MIN_PROCESSED_SPAN: int = 4
    # source=P77
    BI_REQUIRE_INDEPENDENT_BAR: bool = True
    # source=P62/P77
    SEGMENT_MIN_BI: int = 3
    SEGMENT_BI_COUNT_ODD: bool = True
    # source=P17/P18
    PIVOT_MIN_SUBMOVES: int = 3
    # source=F  MACD integers are not in the public lessons
    MACD_FAST: int = 12
    MACD_SLOW: int = 26
    MACD_SIGNAL: int = 9
    MACD_HIST_MULT: int = 2
    MACD_AREA_MODE: str = "sum_abs_same_sign"
    MACD_AREA_STRICT_LT: bool = True
    MACD_ZERO_PULLBACK_REQUIRED: bool = False
    # source=P37/P61
    DIVERGENCE_NEED_NEW_EXTREME: bool = True
    # source=F
    FORCE_PRIMARY: str = "macd_area"
    # source=S
    TRIGGER_PRICE_RULE: str = "close"
    INVALIDATION_S_BUY: str = "zg"
    INVALIDATION_S_SELL: str = "zd"
    ENABLE_FIRST_ALERT: bool = True
    ENABLE_WATCH_ALERT: bool = False
    ENABLE_SECOND_ALERT: bool = False
    COOLDOWN_SAME_KEY: bool = True
    WARMUP_1M_BARS: int = 9000
    WARMUP_5M_BARS: int = 1800
    WARMUP_30M_BARS: int = 300
    GAP_MISS_BARS: int = 1
    CLOCK_SKEW_MAX_MS: int = 3000
    EXCHANGE: str = "binance_usdm"
    QUOTE: str = "USDT"
    NEST_PATH: tuple = ("30m", "5m", "1m")
    NEST_LEVEL: int = 3
    SYMBOLS: tuple = ("BTC", "ETH", "SOL", "SOXL")
    CONTRACTS: tuple = (
        ("BTC", "BTCUSDT"),
        ("ETH", "ETHUSDT"),
        ("SOL", "SOLUSDT"),
        ("SOXL", "SOXLUSDT"),
    )


CONFIG = Config()

BAR_MS = {
    "1m": CONFIG.BAR_MS_1M,
    "5m": CONFIG.BAR_MS_5M,
    "30m": CONFIG.BAR_MS_30M,
}

CHILD_TF = {"30m": "5m", "5m": "1m", "1m": None}

# Public REST bases. First reachable host wins. Not a secret.
BINANCE_FAPI_BASES = (
    "https://fapi.binance.com",
    "https://www.binance.com",
)

SMTP_HOST_DEFAULT = "smtp.163.com"
SMTP_PORT_DEFAULT = 465
SMTP_SSL_DEFAULT = True
