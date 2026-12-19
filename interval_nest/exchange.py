# -*- coding: utf-8 -*-
"""Binance USDT-M public REST. No API keys. Klines are perpetual only."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from interval_nest.config import BINANCE_FAPI_BASES, CONFIG
from interval_nest.models import RawBar
from interval_nest.ticks import TickError, price_to_ticks

INTERVAL = {"1m": "1m", "5m": "5m", "30m": "30m"}
CONTRACT_OF = dict(CONFIG.CONTRACTS)


class ExchangeError(RuntimeError):
    pass


def _get(url: str, timeout: int = 20) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "interval-nest-alert/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def resolve_base() -> str:
    last = None
    for base in BINANCE_FAPI_BASES:
        try:
            _get(base + "/fapi/v1/time", timeout=10)
            return base
        except Exception as exc:  # noqa: BLE001
            last = exc
            continue
    raise ExchangeError(f"binance_usdm_unreachable:{type(last).__name__ if last else 'none'}")


def server_time_ms(base: Optional[str] = None) -> int:
    b = base or resolve_base()
    data = _get(b + "/fapi/v1/time")
    return int(data["serverTime"])


def exchange_info(base: Optional[str] = None) -> dict:
    b = base or resolve_base()
    return _get(b + "/fapi/v1/exchangeInfo")


def resolve_contract(symbol_key: str, info: Optional[dict] = None) -> dict:
    """Resolve USDT perpetual metadata. SOXL missing => skipped."""
    contract = CONTRACT_OF.get(symbol_key, symbol_key + "USDT")
    data = info if info is not None else exchange_info()
    found = None
    for s in data.get("symbols") or []:
        if s.get("symbol") != contract:
            continue
        ctype = s.get("contractType") or ""
        quote = s.get("quoteAsset")
        status = s.get("status")
        if quote != CONFIG.QUOTE:
            continue
        if ctype not in ("PERPETUAL", "TRADIFI_PERPETUAL"):
            continue
        if status not in ("TRADING", "PENDING_TRADING"):
            continue
        found = s
        break
    if not found:
        return {
            "ok": False,
            "status": "skipped",
            "reason": "no_usdt_perp",
            "symbol": symbol_key,
            "contract_id": contract,
        }
    tick = None
    for f in found.get("filters") or []:
        if f.get("filterType") == "PRICE_FILTER":
            tick = f.get("tickSize")
    if not tick or float(tick) <= 0:
        return {
            "ok": False,
            "status": "data_gap",
            "reason": "no_tick_size",
            "symbol": symbol_key,
            "contract_id": contract,
        }
    return {
        "ok": True,
        "status": "ok",
        "symbol": symbol_key,
        "contract_id": contract,
        "exchange": CONFIG.EXCHANGE,
        "tick_size": str(tick),
        "multiplier": "1",
        "session": "24x7",
        "contractType": found.get("contractType"),
    }


def fetch_klines(
    contract_id: str,
    tf: str,
    tick_size: str,
    *,
    limit: int = 1500,
    end_time: Optional[int] = None,
    base: Optional[str] = None,
) -> list:
    b = base or resolve_base()
    q = {
        "symbol": contract_id,
        "interval": INTERVAL[tf],
        "limit": min(limit, 1500),
    }
    if end_time is not None:
        q["endTime"] = int(end_time)
    url = b + "/fapi/v1/klines?" + urllib.parse.urlencode(q)
    rows = _get(url)
    bars = []
    now = int(time.time() * 1000)
    from interval_nest.config import BAR_MS

    bar_ms = BAR_MS[tf]
    for row in rows:
        t = int(row[0])
        try:
            o = price_to_ticks(row[1], tick_size)
            h = price_to_ticks(row[2], tick_size)
            l = price_to_ticks(row[3], tick_size)
            c = price_to_ticks(row[4], tick_size)
        except TickError as exc:
            raise ExchangeError("price_off_tick") from exc
        close_time = int(row[6])
        closed = now >= t + bar_ms or now > close_time
        bars.append(RawBar(t=t, o=o, h=h, l=l, c=c, closed=closed, tf=tf))
    return bars


def fetch_warmup(contract_id: str, tf: str, tick_size: str, need: int, base: Optional[str] = None) -> list:
    b = base or resolve_base()
    out: list = []
    end = None
    while len(out) < need:
        batch = fetch_klines(
            contract_id, tf, tick_size, limit=1500, end_time=end, base=b
        )
        if not batch:
            break
        if out and batch[-1].t >= out[0].t:
            batch = [x for x in batch if x.t < out[0].t]
        out = batch + out
        if not batch:
            break
        end = batch[0].t - 1
        if len(batch) < 2:
            break
    # unique by t
    by_t = {bar.t: bar for bar in out}
    ordered = [by_t[k] for k in sorted(by_t)]
    return ordered[-need:] if len(ordered) > need else ordered
