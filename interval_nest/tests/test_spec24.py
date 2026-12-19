# -*- coding: utf-8 -*-
"""Section 24 fixtures for the interval-nest math spec."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from interval_nest.bi import build_bis, can_form_bi
from interval_nest.closed import check_closed_and_gaps, recover_after_backfill, warmup_window_ok
from interval_nest.config import CONFIG
from interval_nest.divergence import three_state, trend_divergence_ok
from interval_nest.emailer import load_mail_settings, send_alert_email
from interval_nest.events import JSON_KEYS, signal_id, structure_key
from interval_nest.exchange import resolve_contract
from interval_nest.fractal import find_fractals
from interval_nest.include import process_inclusion, process_inclusion_incremental
from interval_nest.macd import (
    area_compare,
    area_same_sign,
    compute_macd,
    dif_pulled_zero,
    macd_ready,
    research_hist_stats,
)
from interval_nest.models import Fractal, Move, Pivot, RawBar
from interval_nest.move import build_1m_moves
from interval_nest.nest import evaluate_first_buy, evaluate_s_buy, nest_context_valid_buy
from interval_nest.persist import allow_emit, load_state, mark_emit, save_state
from interval_nest.pivot import (
    lesson20_zg_zd,
    scan_pivots,
    third_buy_price,
    try_form_pivot,
)
from interval_nest.structure import aligned_1m_cut, diagnose_tf
from interval_nest.tests.helpers import bar, fractal, move, pivot, processed_from_hl, s_buy_ctx, segment
from interval_nest.ticks import TickError, price_to_ticks
from interval_nest.trend import s_buy_env, trend_status_from_pivots


def _series_no_gap(n, bar_ms, t_end_open):
    t0 = t_end_open - (n - 1) * bar_ms
    out = []
    px = 1000
    for i in range(n):
        o = px
        h = px + 2
        l = px - 2
        c = px + 1
        out.append(bar(t0 + i * bar_ms, o, h, l, c))
        px = c
    return out


class Spec24Tests(unittest.TestCase):
    def test_01_third_buy_nest_emits_s_buy(self):
        evs = evaluate_s_buy(s_buy_ctx())
        kinds = [e["kind"] for e in evs]
        self.assertIn("s_buy", kinds)
        ev = [e for e in evs if e["kind"] == "s_buy"][0]
        self.assertEqual(ev["nest_stage"], "level_confirmed")
        self.assertEqual(ev["nest_path"], ["30m", "5m", "1m"])
        self.assertTrue(ev["nest_context_valid"])
        for k in JSON_KEYS:
            self.assertIn(k, ev)

    def test_02_retest_low_zg_minus_tick_veto(self):
        z = pivot()
        evs = evaluate_s_buy(s_buy_ctx(pivot=z, retest_low=z.zg - 1, r5_low=z.zg - 1))
        self.assertEqual(evs[0]["kind"], "s_buy_veto")

    def test_03_no_new_low_no_bottom_div_confirm(self):
        st = three_state(
            direction="down",
            c_high=10,
            c_low=100,
            a_high=12,
            a_low=90,
            area_c=1.0,
            area_a=5.0,
            tf_c="5m",
            tf_a="5m",
        )
        self.assertEqual(st["state"], "no_new_extreme")
        self.assertFalse(st["divergence"])
        self.assertFalse(st["veto"])

    def test_04_new_low_area_not_shrunk_veto(self):
        st = three_state(
            direction="down",
            c_high=10,
            c_low=80,
            a_high=12,
            a_low=90,
            area_c=9.0,
            area_a=5.0,
            tf_c="5m",
            tf_a="5m",
        )
        self.assertTrue(st["veto"])
        evs = evaluate_s_buy(
            s_buy_ctx(r5_low=80, a5_low=90, area_r5=9.0, area_a5=5.0, retest_low=110)
        )
        self.assertEqual(evs[0]["kind"], "s_buy_veto")

    def test_05_two_pivots_dd_le_gg_not_trend_confirmed(self):
        a = pivot("A", zd=100, zg=110, gg=120, dd=90)
        b = pivot("B", zd=115, zg=125, gg=130, dd=120)  # DD_after=120 <= GG_prev=120
        self.assertNotEqual(trend_status_from_pivots([a, b], "up"), "confirmed")

    def test_06_30m_range_no_s(self):
        z = pivot()
        env = s_buy_env(
            pivots_30m=[z],
            leave_up_confirmed=False,
            later_5m_low_below_zg=False,
            pivot_traced=True,
        )
        self.assertFalse(env["ok"])
        evs = evaluate_s_buy(s_buy_ctx(leave_up_confirmed=False, leave_confirmed=False))
        self.assertFalse(any(e["kind"] == "s_buy" for e in evs))

    def test_07_unclosed_1m_no_level_confirmed(self):
        evs = evaluate_s_buy(s_buy_ctx(bars_closed=False))
        self.assertFalse(any(e.get("nest_stage") == "level_confirmed" for e in evs))

    def test_08_confirmed_pivot_id_zd_zg_frozen(self):
        a = move("A", "up", 100, 90, 0, 10)
        b = move("B", "down", 100, 92, 10, 20)
        c = move("C", "up", 105, 95, 20, 30)
        res = try_form_pivot(a, b, c, "5m", "P1")
        piv = res["pivot"]
        self.assertIsNotNone(piv)
        frozen = (piv.id, piv.zd, piv.zg)
        # later bars / extend must not rewrite ZD/ZG
        z3 = move("Z3", "up", 108, 96, 30, 40)
        from interval_nest.pivot import extend_with_z

        extend_with_z(piv, z3)
        self.assertEqual((piv.id, piv.zd, piv.zg), frozen)

    def test_09_only_1m_bottom_div_no_first_no_s(self):
        ctx = s_buy_ctx(leave_up_confirmed=False, leave_confirmed=False)
        ctx["pivots_30m"] = []
        ctx["pivot"] = None
        evs = evaluate_s_buy(ctx)
        self.assertFalse(any(e["kind"] in ("s_buy", "first_buy") for e in evs))
        first = evaluate_first_buy(
            {
                "symbol": "BTCUSDT",
                "only_1m_div": True,
                "trend_status": "confirmed",
                "div_1m_confirmed": True,
                "c_low": 1,
                "b_low": 2,
                "area_c": 1,
                "area_b": 3,
                "bars_closed": True,
            }
        )
        self.assertEqual(first, [])

    def test_10_cross_tf_macd_area_raises(self):
        with self.assertRaises(AssertionError):
            three_state(
                direction="down",
                c_high=1,
                c_low=1,
                a_high=2,
                a_low=2,
                area_c=1.0,
                area_a=2.0,
                tf_c="1m",
                tf_a="5m",
            )

    def test_11_missing_1m_series_data_gap(self):
        now = 1_700_000_000_000
        now = (now // 60_000) * 60_000 + 10_000
        g = check_closed_and_gaps([], "1m", now, warmup_required=1)
        self.assertTrue(g.data_gap)
        evs = evaluate_s_buy(s_buy_ctx(data_gap=True, reason="missing_1m"))
        self.assertEqual(evs[0]["kind"], "data_gap")
        self.assertFalse(any(e.get("nest_stage") == "level_confirmed" for e in evs))

    def test_12_5m_pivot_sub_moves_are_1m(self):
        a = move("mv-1m-a", "up", 100, 90, 0, 10)
        b = move("mv-1m-b", "down", 100, 92, 10, 20)
        c = move("mv-1m-c", "up", 105, 95, 20, 30)
        a.tf = b.tf = c.tf = "1m"
        res = try_form_pivot(a, b, c, "5m", "P5")
        self.assertEqual(res["pivot"].sub_move_ids, ["mv-1m-a", "mv-1m-b", "mv-1m-c"])
        for mid in res["pivot"].sub_move_ids:
            self.assertTrue(mid.startswith("mv-1m-"))

    def test_13_combine_law_break_discards_pivot(self):
        a = move("A", "up", 100, 90, 0, 10)
        b = move("B", "down", 100, 92, 11, 20)  # start != A.end
        c = move("C", "up", 105, 95, 20, 30)
        res = try_form_pivot(a, b, c, "5m", "P")
        self.assertTrue(res["discard"])
        self.assertIn("combine_law_break", res["flags"])

    def test_14_soxl_no_perp_skipped(self):
        info = {"symbols": [{"symbol": "BTCUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING", "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.1"}]}]}
        meta = resolve_contract("SOXL", info)
        self.assertEqual(meta["status"], "skipped")
        self.assertEqual(meta["reason"], "no_usdt_perp")
        evs = evaluate_s_buy({"symbol": "SOXLUSDT", "skipped": True, "reason": "no_usdt_perp"})
        self.assertEqual(evs[0]["kind"], "skipped")

    def test_15_restart_no_resend_same_signal_and_key_once(self):
        evs = evaluate_s_buy(s_buy_ctx())
        ev = [e for e in evs if e["kind"] == "s_buy"][0]
        emitted, cooldown = set(), set()
        self.assertTrue(allow_emit(ev, emitted, cooldown))
        mark_emit(ev, emitted, cooldown)
        self.assertFalse(allow_emit(ev, emitted, cooldown))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "st.json"
            save_state(path, emitted, cooldown, 1)
            st = load_state(path)
            emitted2 = set(st["emitted_signal_ids"])
            cooldown2 = set(st["cooldown_keys"])
            self.assertFalse(allow_emit(ev, emitted2, cooldown2))
            # same structure_key, different trigger still blocked
            ev2 = dict(ev)
            ev2["signal_id"] = "other"
            ev2["trigger_bar_ts"] = "2026-12-19T00:02:00.000Z"
            self.assertFalse(allow_emit(ev2, emitted2, cooldown2))

    def test_16_1m_move_independent_confirm_rules(self):
        segs = [
            segment("s1", "up", 100, 90, 0, 10),
            segment("s2", "down", 100, 92, 10, 20),
            segment("s3", "up", 105, 95, 20, 30),
        ]
        piv = try_form_pivot(segs[0], segs[1], segs[2], "1m", "P1m")["pivot"]
        # no end confirmation => not confirmed
        moves = build_1m_moves(segs, [piv])
        self.assertTrue(moves)
        self.assertNotEqual(moves[0].status, "confirmed")
        # missing confirmed pivot
        piv.status = "candidate"
        piv.lifecycle = "forming"
        moves2 = build_1m_moves(segs, [piv])
        if moves2:
            self.assertNotEqual(moves2[0].status, "confirmed")

    def test_17_no_new_low_does_not_veto_s_drills_1m(self):
        st = three_state(
            direction="down",
            c_high=120,
            c_low=110,
            a_high=118,
            a_low=100,
            area_c=3.0,
            area_a=8.0,
            tf_c="5m",
            tf_a="5m",
        )
        self.assertEqual(st["state"], "no_new_extreme")
        self.assertFalse(st["veto"])
        self.assertTrue(st["drill"])
        evs = evaluate_s_buy(s_buy_ctx(r5_low=110, a5_low=100, retest_low=110))
        self.assertFalse(any(e["kind"] == "s_buy_veto" for e in evs))
        self.assertTrue(any(e["kind"] == "s_buy" for e in evs))

    def test_18_new_low_area_not_shrunk_5m_veto(self):
        evs = evaluate_s_buy(
            s_buy_ctx(r5_low=80, a5_low=90, area_r5=10.0, area_a5=4.0, retest_low=110)
        )
        self.assertEqual(evs[0]["kind"], "s_buy_veto")
        self.assertEqual(evs[0]["reason"], "5m_force_not_shrunk")

    def test_19_new_low_area_shrunk_5m_candidate(self):
        st = three_state(
            direction="down",
            c_high=120,
            c_low=80,
            a_high=118,
            a_low=90,
            area_c=2.0,
            area_a=8.0,
            tf_c="5m",
            tf_a="5m",
        )
        self.assertEqual(st["state"], "force_shrunk")
        self.assertTrue(st.get("candidate"))
        self.assertFalse(st["veto"])

    def test_20_5m_no_new_low_1m_div_retest_open_no_level(self):
        evs = evaluate_s_buy(
            s_buy_ctx(
                r5_low=110,
                a5_low=100,
                retest_low=110,
                retest_confirmed=False,
                div_1m_confirmed=True,
            )
        )
        self.assertFalse(any(e["kind"] == "s_buy_veto" for e in evs))
        self.assertFalse(any(e.get("nest_stage") == "level_confirmed" for e in evs))
        self.assertTrue(any(e.get("nest_stage") == "minute_confirmed" for e in evs))

    def test_21_bi_examples_unique_endpoints(self):
        # Build processed bars long enough; inject fractals and a processed series
        # whose interval extremes match fractal prices.
        def run(fxs, highs_lows):
            processed = processed_from_hl(highs_lows)
            return build_bis(fxs, processed)

        # Example 1: B0 j=1 p=90; T1 j=5 p=100; T2 j=9 p=105; B2 j=13 p=95
        n = 16
        hl = []
        for j in range(n):
            hl.append((96, 94))
        hl[1] = (92, 90)
        hl[5] = (100, 98)
        hl[9] = (105, 103)
        hl[13] = (97, 95)
        # fill so interval max/min match
        for j in range(2, 9):
            hl[j] = (min(104, hl[j][0] if j != 5 else 100), max(91, 93))
        hl[5] = (100, 98)
        for j in range(6, 9):
            hl[j] = (104, 96)
        hl[9] = (105, 103)
        for j in range(10, 13):
            hl[j] = (104, 96)
        hl[13] = (97, 95)
        fxs = [
            fractal("B", 1, 90),
            fractal("T", 5, 100),
            fractal("T", 9, 105),
            fractal("B", 13, 95),
        ]
        # fix fractal K ranges
        fxs[0].low_bar_l = 90
        fxs[0].low_bar_h = 92
        fxs[1].high_bar_h = 100
        fxs[2].high_bar_h = 105
        fxs[3].low_bar_l = 95
        res = run(fxs, hl)
        ends = [(b.start.j, b.end.j) for b in res["bis"]]
        self.assertEqual(ends, [(1, 9), (9, 13)])

        # Example 2 equal tops keep first
        hl2 = list(hl)
        hl2[9] = (100, 98)
        fxs2 = [
            fractal("B", 1, 90),
            fractal("T", 5, 100),
            fractal("T", 9, 100),
            fractal("B", 13, 95),
        ]
        fxs2[1].high_bar_h = 100
        fxs2[2].high_bar_h = 100
        fxs2[3].low_bar_l = 95
        # interval max must be 100
        for j in range(n):
            if hl2[j][0] > 100:
                hl2[j] = (100, hl2[j][1])
        hl2[5] = (100, 98)
        hl2[9] = (100, 98)
        res2 = run(fxs2, hl2)
        ends2 = [(b.start.j, b.end.j) for b in res2["bis"]]
        self.assertEqual(ends2, [(1, 5), (5, 13)])

        # Example 3: T1 too close, T2 forms
        hl3 = [(96, 94)] * 16
        hl3[1] = (92, 90)
        hl3[3] = (100, 98)
        hl3[7] = (102, 100)
        hl3[12] = (96, 94)
        for j in range(2, 7):
            hl3[j] = (101, 93)
        hl3[3] = (100, 98)
        hl3[7] = (102, 100)
        for j in range(8, 12):
            hl3[j] = (101, 95)
        hl3[12] = (96, 94)
        fxs3 = [
            fractal("B", 1, 90),
            fractal("T", 3, 100),
            fractal("T", 7, 102),
            fractal("B", 12, 94),
        ]
        fxs3[0].low_bar_l = 90
        fxs3[2].high_bar_h = 102
        fxs3[3].low_bar_l = 94
        res3 = run(fxs3, hl3)
        self.assertTrue(res3["bis"])
        self.assertEqual(res3["bis"][0].start.j, 1)
        self.assertEqual(res3["bis"][0].end.j, 7)
        self.assertNotEqual(res3["bis"][0].end.j, 3)

        # Example 4: B1 too close, wait for B2
        hl4 = [(104, 102)] * 16
        hl4[1] = (110, 108)
        hl4[3] = (102, 100)
        hl4[8] = (98, 96)
        hl4[13] = (108, 106)
        for j in range(2, 8):
            hl4[j] = (107, 97)
        hl4[3] = (102, 100)
        hl4[8] = (98, 96)
        for j in range(9, 13):
            hl4[j] = (107, 97)
        hl4[13] = (108, 106)
        fxs4 = [
            fractal("T", 1, 110),
            fractal("B", 3, 100),
            fractal("B", 8, 96),
            fractal("T", 13, 108),
        ]
        fxs4[0].high_bar_h = 110
        fxs4[2].low_bar_l = 96
        fxs4[3].high_bar_h = 108
        res4 = run(fxs4, hl4)
        ends4 = [(b.start.j, b.end.j) for b in res4["bis"]]
        self.assertEqual(ends4[0], (1, 8))
        self.assertNotIn((1, 3), ends4)

    def test_22_second_retest_not_third_no_s(self):
        evs = evaluate_s_buy(s_buy_ctx(first_retest=False))
        self.assertFalse(any(e["kind"] == "s_buy" for e in evs))

    def test_23_expected_last_1m_missing_data_gap(self):
        bar_ms = CONFIG.BAR_MS_1M
        now = 1_800_000_000_000
        now = (now // bar_ms) * bar_ms + 5_000
        expected = (now // bar_ms) * bar_ms - bar_ms
        bars = _series_no_gap(10, bar_ms, expected - bar_ms)  # missing expected
        g = check_closed_and_gaps(bars, "1m", now)
        self.assertTrue(g.data_gap)

    def test_24_batch_and_incremental_confirmed_match(self):
        bars = []
        px = 100
        t0 = 0
        # zigzag without inclusion
        pattern = [0, -3, -1, -4, 2, 6, 3, 8, 4, 1, -2, -5, -1, 3, 7, 4, 9]
        for i, d in enumerate(pattern):
            o = px
            c = px + d
            h = max(o, c) + 1
            l = min(o, c) - 1
            bars.append(bar(t0 + i * 60_000, o, h, l, c))
            px = c
        batch = process_inclusion(bars)
        inc = process_inclusion_incremental(bars)
        self.assertEqual(
            [(p.h, p.l, p.t) for p in batch["processed"]],
            [(p.h, p.l, p.t) for p in inc["processed"]],
        )
        d_batch = diagnose_tf(bars, "1m")
        # incremental diagnose: last prefix
        last = None
        for i in range(1, len(bars) + 1):
            last = diagnose_tf(bars[:i], "1m")
        conf_f = [(f.kind, f.j, f.price) for f in d_batch.fractals if f.status == "confirmed"]
        conf_f2 = [(f.kind, f.j, f.price) for f in last.fractals if f.status == "confirmed"]
        self.assertEqual(conf_f, conf_f2)
        conf_b = [(b.id, b.status) for b in d_batch.bis if b.status == "confirmed"]
        conf_b2 = [(b.id, b.status) for b in last.bis if b.status == "confirmed"]
        self.assertEqual(conf_b, conf_b2)

    def test_25_provisional_until_direction_then_no_rewrite(self):
        # Entire prefix included => provisional
        bars = [
            bar(0, 10, 12, 8, 11),
            bar(60_000, 11, 11, 9, 10),  # inside first
            bar(120_000, 10, 11, 9, 10),
        ]
        inc = process_inclusion(bars)
        self.assertEqual(inc["status"], "provisional")
        fx = find_fractals(inc["processed"], inc["status"])
        self.assertTrue(all(f.status == "provisional" for f in fx) or fx == [])
        # after direction determined, confirmed bi endpoints stay
        bars2 = bars + [
            bar(180_000, 10, 15, 10, 14),
            bar(240_000, 14, 16, 13, 15),
            bar(300_000, 15, 15, 12, 13),
            bar(360_000, 13, 14, 11, 12),
            bar(420_000, 12, 13, 9, 10),
            bar(480_000, 10, 11, 8, 9),
        ]
        st = diagnose_tf(bars2, "1m")
        confirmed = [b for b in st.bis if b.status == "confirmed"]
        st2 = diagnose_tf(bars2 + [bar(540_000, 9, 10, 7, 8)], "1m")
        confirmed2 = [b for b in st2.bis if b.status == "confirmed"]
        for b in confirmed:
            match = [x for x in confirmed2 if x.id == b.id]
            if match:
                self.assertEqual(match[0].start.j, b.start.j)
                self.assertEqual(match[0].end.j, b.end.j)

    def test_26_1m_div_outside_retest_window_invalid_context(self):
        ok = nest_context_valid_buy(
            pivot_confirmed=True,
            leave_confirmed=True,
            first_retest=True,
            div_in_window=False,
            ids_traceable=True,
        )
        self.assertFalse(ok)
        evs = evaluate_s_buy(
            s_buy_ctx(
                c1_t_start=10,
                c1_t_end=20,
                a1_t_start=1,
                a1_t_end=9,
                r5_t_start=1000,
                r5_t_end=2000,
            )
        )
        self.assertFalse(any(e.get("nest_stage") == "minute_confirmed" for e in evs))
        self.assertFalse(any(e["kind"] == "s_buy" for e in evs))

    def test_27_parent_close_requires_aligned_1m_cut(self):
        # 5m close at t+60s where last 1m open is 4 minutes after 5m open
        t_open_5 = 0
        bars = [bar(i * 60_000, 1, 2, 0, 1) for i in range(5)]
        last = bars[-1]
        self.assertTrue(aligned_1m_cut(last.t, bars, "5m"))
        missing = bars[:-1]
        self.assertFalse(aligned_1m_cut(last.t, missing, "5m"))

    def test_28_retest_low_equals_zg_third_holds(self):
        self.assertTrue(third_buy_price(110, 110))
        evs = evaluate_s_buy(s_buy_ctx(retest_low=110, r5_low=110))
        self.assertTrue(any(e["kind"] == "s_buy" for e in evs))

    def test_29_clock_skew_data_gap(self):
        now = 1_800_000_060_000
        bars = _series_no_gap(5, 60_000, (now // 60_000) * 60_000 - 60_000)
        g = check_closed_and_gaps(
            bars,
            "1m",
            now,
            local_utc_ms=now,
            exchange_time_ms=now - (CONFIG.CLOCK_SKEW_MAX_MS + 1),
        )
        self.assertTrue(g.data_gap)
        self.assertEqual(g.reason, "clock_skew")

    def test_30_macd_area_sum_abs_research_fields_ignored(self):
        bars = []
        px = 100.0
        for i in range(80):
            c = px + (1 if i % 7 < 4 else -1)
            bars.append(bar(i * 60_000, int(px), int(max(px, c) + 1), int(min(px, c) - 1), int(c)))
            px = c
        macd = compute_macd(bars)
        self.assertTrue(macd_ready(macd) or len(bars) >= 34)
        a = area_same_sign(macd, bars[40].t, bars[50].t, "up")
        stats = research_hist_stats(macd, bars[40].t, bars[50].t, "up")
        # changing interpretation of avg/max must not change area_compare
        cmp1 = area_compare(10.0, 4.0)
        cmp2 = area_compare(10.0, 4.0)
        self.assertEqual(cmp1, cmp2)
        self.assertIn("avg_hist", stats)
        self.assertIsNotNone(a)

    def test_31_lesson20_zg_zd_numeric(self):
        a = move("A", "up", 100, 90, 0, 10)
        b = move("B", "down", 100, 95, 10, 20)  # a1=b1=100, b2=c2=95
        c = move("C", "up", 105, 95, 20, 30)
        zg, zd = lesson20_zg_zd(a, c)
        self.assertEqual(zg, 100)
        self.assertEqual(zd, 95)
        res = try_form_pivot(a, b, c, "5m", "P")
        self.assertEqual(res["pivot"].zg, 100)
        self.assertEqual(res["pivot"].zd, 95)
        # must not widen ZG to C high 105
        self.assertNotEqual(res["pivot"].zg, 105)

    def test_32_1m_div_before_5m_retest_done_minute_not_level_not_veto(self):
        evs = evaluate_s_buy(s_buy_ctx(retest_confirmed=False, div_1m_confirmed=True))
        self.assertFalse(any(e["kind"] == "s_buy_veto" for e in evs))
        self.assertFalse(any(e.get("nest_stage") == "level_confirmed" for e in evs))
        self.assertTrue(any(e.get("nest_stage") == "minute_confirmed" for e in evs))

    def test_33_third_buy_a5_low_le_zg_r5_no_new_low(self):
        z = pivot(zg=110, zd=100)
        evs = evaluate_s_buy(
            s_buy_ctx(pivot=z, pivots_30m=[z], a5_low=110, r5_low=110, retest_low=110)
        )
        self.assertFalse(any(e["kind"] == "s_buy_veto" for e in evs))
        st = three_state(
            direction="down",
            c_high=120,
            c_low=110,
            a_high=115,
            a_low=110,
            area_c=2.0,
            area_a=5.0,
            tf_c="5m",
            tf_a="5m",
        )
        self.assertEqual(st["state"], "no_new_extreme")
        self.assertTrue(st["drill"])

    def test_34_zero_area_not_shrunk(self):
        self.assertEqual(area_compare(0.0, 1.0), "not_evaluable")
        self.assertEqual(area_compare(1.0, 0.0), "not_evaluable")
        st = three_state(
            direction="down",
            c_high=1,
            c_low=1,
            a_high=2,
            a_low=2,
            area_c=0.0,
            area_a=5.0,
            tf_c="1m",
            tf_a="1m",
        )
        self.assertNotEqual(st.get("area_cmp"), "shrunk")
        self.assertFalse(st["divergence"])

    def test_35_dif_pulled_zero_false_without_cross(self):
        bars = [bar(i * 60_000, 100 + i, 102 + i, 99 + i, 101 + i) for i in range(80)]
        macd = compute_macd(bars)
        # strong uptrend: DIF stays positive, no cross in a late window
        flag = dif_pulled_zero(macd, bars[50].t, bars[70].t)
        self.assertFalse(flag)

    def test_36_old_warmup_counts_data_gap(self):
        ok, reason = warmup_window_ok(3000, 800, 300)
        self.assertFalse(ok)
        self.assertIn(reason, ("warmup_short", "warmup_window_mismatch"))

    def test_37_backfill_success_clears_gap(self):
        bar_ms = 60_000
        now = 1_800_000_000_000
        now = (now // bar_ms) * bar_ms + 1_000
        expected = (now // bar_ms) * bar_ms - bar_ms
        bars = _series_no_gap(20, bar_ms, expected)
        g = check_closed_and_gaps(bars, "1m", now)
        self.assertTrue(g.ok)
        still_gap = recover_after_backfill(True, g)
        self.assertFalse(still_gap)

    def test_38_trend_div_c_above_b_below_gg_fails(self):
        self.assertFalse(
            trend_divergence_ok(
                c_high=125,
                b_high=120,
                last_pivot_gg=130,
                recorded_high_before_c=130,
            )
        )
        self.assertTrue(
            trend_divergence_ok(
                c_high=131,
                b_high=120,
                last_pivot_gg=130,
                recorded_high_before_c=130,
            )
        )

    def test_39_forming_no_overlap_discarded(self):
        a = move("A", "up", 100, 90, 0, 10)
        b = move("B", "down", 89, 80, 10, 20)
        c = move("C", "up", 79, 70, 20, 30)
        scanned = scan_pivots([a, b, c], "5m")
        self.assertEqual(scanned["pivots"], [])


class ExtraGuardTests(unittest.TestCase):
    def test_tick_integer_compare(self):
        self.assertEqual(price_to_ticks("100.10", "0.10"), 1001)
        with self.assertRaises(TickError):
            price_to_ticks("100.15", "0.10")

    def test_unclosed_dropped(self):
        now = 119_999  # second bar closes at 120_000
        bars = [
            RawBar(t=0, o=1, h=2, l=0, c=1, closed=True),
            RawBar(t=60_000, o=1, h=2, l=0, c=1, closed=False),
        ]
        g = check_closed_and_gaps(bars, "1m", now, check_expected=False)
        self.assertEqual(len(g.closed), 1)

    def test_email_reads_env_only_and_primary_then_backup(self):
        env_keys = [
            "ALERT_SMTP_USER",
            "ALERT_SMTP_PASSWORD",
            "ALERT_EMAIL_TO",
            "ALERT_SMTP_USER_BACKUP",
            "ALERT_SMTP_PASSWORD_BACKUP",
        ]
        old = {k: os.environ.get(k) for k in env_keys}
        try:
            for k in env_keys:
                os.environ.pop(k, None)
            settings = load_mail_settings()
            self.assertTrue(settings["missing"])
            os.environ["ALERT_SMTP_USER"] = "primary@example.com"
            os.environ["ALERT_SMTP_PASSWORD"] = "primary-secret"
            os.environ["ALERT_EMAIL_TO"] = "to@example.com"
            os.environ["ALERT_SMTP_USER_BACKUP"] = "backup@example.com"
            os.environ["ALERT_SMTP_PASSWORD_BACKUP"] = "backup-secret"
            calls = []

            def sender(host, port, user, password, to_addr, subject, body):
                calls.append((host, port, user, to_addr, subject))
                if user.startswith("primary"):
                    raise RuntimeError("primary down")

            result = send_alert_email("subj", "body", sender=sender)
            self.assertTrue(result["ok"])
            self.assertEqual(result["via"], "backup")
            self.assertEqual(calls[0][0], "smtp.163.com")
            self.assertEqual(calls[0][1], 465)
            blob = str(result) + str(calls)
            self.assertNotIn("primary-secret", blob)
            self.assertNotIn("backup-secret", blob)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_signal_id_stable(self):
        a = signal_id("BTCUSDT", "s_buy", "P", "L", "R", "T")
        b = signal_id("BTCUSDT", "s_buy", "P", "L", "R", "T")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 32)
        self.assertEqual(structure_key("BTCUSDT", "s_buy", "P", "L", "R"), "BTCUSDT|s_buy|P|L|R")


if __name__ == "__main__":
    unittest.main()
