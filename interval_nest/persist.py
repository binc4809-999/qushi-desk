# -*- coding: utf-8 -*-
"""Persist cooldown keys and signal ids so restart does not resend."""
from __future__ import annotations

import json
from pathlib import Path


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"emitted_signal_ids": [], "cooldown_keys": [], "structure_version": 0}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(path: Path, emitted: set, cooldown: set, version: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "emitted_signal_ids": sorted(emitted),
        "cooldown_keys": sorted(cooldown),
        "structure_version": version,
    }
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    tmp.replace(path)


def allow_emit(ev: dict, emitted: set, cooldown: set) -> bool:
    sid = ev.get("signal_id") or ""
    sk = ev.get("structure_key") or ""
    if sid and sid in emitted:
        return False
    if ev.get("nest_stage") == "level_confirmed" and sk and sk in cooldown:
        return False
    return True


def mark_emit(ev: dict, emitted: set, cooldown: set) -> None:
    sid = ev.get("signal_id") or ""
    sk = ev.get("structure_key") or ""
    if sid:
        emitted.add(sid)
    if ev.get("nest_stage") == "level_confirmed" and sk:
        cooldown.add(sk)
    if ev.get("kind", "").endswith("_veto") and sk:
        cooldown.add(sk)
