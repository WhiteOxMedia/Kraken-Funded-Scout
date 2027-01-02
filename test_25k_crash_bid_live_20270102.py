"""Live $25k crash-bid entry/tide wiring tests (Jan 2 2027).

Run: python -X utf8 test_25k_crash_bid_live_20270102.py
No live files, orders or pushes are touched.
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
PASS = 0
FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        FAILED.append(name)
        print("FAIL  " + name + "  " + str(detail))


def _temp_tier_file(doc, td):
    p = Path(td) / "console_tier_settings.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def main():
    import crash_bid_mode as cbm
    import tier_settings as ts
    import racer_live as rl
    import paper_twin_2026_12_29 as tw

    # ── 1. saved $25k settings only ─────────────────────────────────────
    cb25 = ts.crash_bid_for_tier("25k")
    check("settings: $25k saved block switches crash-bid on",
          cb25 is not None and cb25.get("entry_mode") == "crash-bid", cb25)
    p25 = (cb25 or {}).get("crash_bid") or {}
    check("settings: $25k crash-bid params are 4.0/2.0/240/$3,000/no stop/0.40%",
          p25.get("x_pct") == 4.0 and p25.get("target_pct") == 2.0
          and p25.get("hold_min") == 240 and p25.get("ticket_usd") == 3000.0
          and p25.get("stop_pct") == 0.0 and p25.get("fee_rt_pct") == 0.40, p25)
    check("settings: $25k tide slot table is 2 RISING, 1 FLAT, 1 OUT",
          (cb25 or {}).get("tide_slot_table")
          == {"RISING": 2, "FLAT": 1, "OUT": 1}, cb25)
    check("settings: other three tiers do not pick crash-bid up",
          all(ts.crash_bid_for_tier(k) is None
              for k in ("1k", "10k", "100k")))
    sh25 = ts.slot_shape_for_tier("25k")
    sh10 = ts.slot_shape_for_tier("10k")
    sh100 = ts.slot_shape_for_tier("100k")
    sh1 = ts.slot_shape_for_tier("1k")
    check("settings: other tier slot shapes stay unchanged",
          sh10["slots"] == 1 and sh10["slot_usd"] == 3000.0
          and sh25["slots"] == 2 and sh25["slot_usd"] == 3000.0
          and sh100["slots"] == 8 and sh100["slot_usd"] == 7500.0
          and sh1["slot_usd"] == 700.0, (sh1, sh10, sh25, sh100))
    with tempfile.TemporaryDirectory(prefix="cb_tier_") as td:
        doc = json.loads((ROOT / "console_tier_settings.json").read_text(encoding="utf-8"))
        doc["blocks"]["1k"]["entry_mode"] = "crash-bid"
        doc["blocks"]["1k"]["crash_bid"] = dict(p25)
        pth = _temp_tier_file(doc, td)
        check("settings: a non-25k block with crash-bid keys is still refused",
              ts.crash_bid_for_tier("1k", path=pth) is None
              and ts.crash_bid_for_tier("25k", path=pth) is not None)

    # ── 2. exact shared twin-freeze-5 code ──────────────────────────────
    check("shared: twin uses the same entry/fill/tide function objects as live",
          tw._crash_bid_bid is cbm.crash_bid_bid
          and tw._crash_bid_fill is cbm.crash_bid_fill
          and tw._crash_bid_params is cbm.crash_bid_params
          and tw._crash_bid_exit is cbm.crash_bid_exit
          and tw._twin_tide_slots is cbm.tide_slot_limit
          and tw._resolve_entry_mode is cbm.resolve_entry_mode)
    live_src = (ROOT / "racer_live.py").read_text(encoding="utf-8")
    check("shared: live uses crash_bid_mode, not a copied table",
          "import crash_bid_mode as _cbm" in live_src
          and "TIDE_SLOT_TABLE = {" not in live_src
          and "CRASH_BID_TICKS = {" not in live_src)

    # ── 3. bid / fill rule ─────────────────────────────────────────────
    check("bid: 4.0% under close rounded down to tick",
          abs(cbm.crash_bid_bid(100.0, 4.0, 0.1) - 96.0) < 1e-12
          and abs(cbm.crash_bid_bid(100.05, 4.0, 0.1) - 96.0) < 1e-12)
    check("fill: touch does not fill, one tick through fills at min(open, bid)",
          cbm.crash_bid_fill(100.0, 97.0, 97.5, 96.0, 96.5, 4.0, 0.1) is None
          and cbm.crash_bid_fill(100.0, 97.0, 97.5, 95.9, 96.5, 4.0, 0.1) == 96.0
          and cbm.crash_bid_fill(100.0, 95.0, 95.5, 94.0, 94.5, 4.0, 0.1) == 95.0)
    import contest_account as ca
    _g, _c, _n = ca.pnl_net_usd(100.0, 102.0, 3000.0, None, fee_rt_pct=0.40)
    check("costs: crash-bid ledger applies 0.40% round trip ($12 on $3,000)",
          abs(_c - 12.0) < 1e-9 and abs(_n - 48.0) < 1e-9, (_g, _c, _n))

    # ── 4. tide slot limit ─────────────────────────────────────────────
    t25 = rl._saved_tier_shape("25k", json.loads(
        (ROOT / "racer_config.json").read_text(encoding="utf-8"))["tiers"]["25k"])
    table = cb25["tide_slot_table"]
    check("tide: $25k slots are 2 RISING / 1 FLAT / 1 OUT / 1 unknown",
          rl._crash_bid_limit("25k", t25, "RISING", table) == 2
          and rl._crash_bid_limit("25k", t25, "FLAT", table) == 1
          and rl._crash_bid_limit("25k", t25, "OUT", table) == 1
          and rl._crash_bid_limit("25k", t25, None, table) == 1)

    # ── 5. live crash-bid opens fixed $3,000 tickets, tide-limited ─────
    saved_env = {k: os.environ.get(k) for k in (
        "SCOUT_RACER_STATE_FILE", "SCOUT_CONTEST_WATCH_FILE",
        "SCOUT_TRADE_OPEN_FILE", "SCOUT_PUSH_SENT_FILE",
        "SCOUT_CONTEST_ACCOUNT_FILE", "SCOUT_CONTEST_TRADES_FILE",
        "SCOUT_LIVE_TRADES_FILE", "SCOUT_CONSOLE_STATE")}
    old = {
        "record_entry": rl._record_contest_entry,
        "record_close": rl._record_contest_close,
        "queue_close": rl._queue_sell_close,
        "queue_buy": rl._queue_buy_push,
        "prev_close": rl._previous_close,
        "tide": rl._tide_state_now,
        "trade_open": None, "watch_open": None, "watch_close": None,
    }
    import background_scanner as bs
    old["trade_open"] = bs.racer_trade_open
    old["watch_open"] = bs.racer_watch_open
    old["watch_close"] = bs.racer_watch_close
    with tempfile.TemporaryDirectory(prefix="cb_live_") as td:
        for k, fn in (("SCOUT_RACER_STATE_FILE", "racer_state.json"),
                      ("SCOUT_CONTEST_WATCH_FILE", "contest_watch.json"),
                      ("SCOUT_TRADE_OPEN_FILE", "trade_open.json"),
                      ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
                      ("SCOUT_CONTEST_ACCOUNT_FILE", "contest_account.json"),
                      ("SCOUT_CONTEST_TRADES_FILE", "contest_trades.jsonl"),
                      ("SCOUT_LIVE_TRADES_FILE", "live_trades.jsonl"),
                      ("SCOUT_CONSOLE_STATE", "console_state.json")):
            os.environ[k] = str(Path(td) / fn)
        Path(os.environ["SCOUT_CONSOLE_STATE"]).write_text(json.dumps({
            "rule1_cushion_on": False, "rule2_coast_on": False,
            "rule3_breakeven_on": False, "rule4_streak_on": False,
            "rule5_filter_on": False, "rule6_one_open_on": False,
        }), encoding="utf-8")
        rl._record_contest_entry = lambda *a, **k: {"entry": 0, "size": 0}
        rl._record_contest_close = lambda *a, **k: None
        rl._queue_buy_push = lambda *a, **k: None
        sell_calls = []
        rl._queue_sell_close = lambda state, pos, why, last_px, now, kind, **kw: sell_calls.append(
            (kind, float(last_px), kw))
        rl._previous_close = lambda con, pair, ts_bar: 100.0
        bs.racer_trade_open = lambda *a, **k: None
        bs.racer_watch_open = lambda *a, **k: None
        bs.racer_watch_close = lambda *a, **k: None

        cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
        setting = cfg["active_setting"]
        ts_bar = 1_800_000_000

        def _bar(lo=95.9, op=97.0, hi=97.5, cl=96.5):
            return (ts_bar, op, hi, lo, cl, 1000.0)

        bars_here = {
            "ADAUSD": _bar(lo=95.999999),
            "BTCUSD": _bar(),
            "ETHUSD": _bar(),
        }
        rl._tide_state_now = lambda: "RISING"
        st = {"open": []}
        acc = {"tier": 25000, "current_balance": 25000.0}
        n = rl._crash_bid_entries_for_bar(
            st, cb25, bars_here, ts_bar, False, cfg, setting, "25k",
            t25, acc, None, ts_bar + 60)
        check("live entry: RISING tide opens two $3,000 crash-bid slots",
              n == 2 and len(st["open"]) == 2
              and [round(p["notional"], 2) for p in st["open"]] == [3000.0, 3000.0],
              (n, st))
        check("live entry: fills at bid, fee 0.40%, target 2%, hold 240, no stop",
              all(abs(p["entry_price"] - 96.0) < 1e-9
                  and p["entry_mode"] == "crash-bid"
                  and p["fee_rt_pct"] == 0.40
                  and p["setting"]["goal"] == 0.02
                  and p["setting"]["stop"] == 0.0
                  and p["setting"]["hold"] == 240
                  and p["tide_state"] == "RISING"
                  and p["slots_limit"] == 2 for p in st["open"]), st["open"])
        check("live entry: one trade per signal, no same-coin duplicate",
              len({p["pair"] for p in st["open"]}) == 2)

        rl._tide_state_now = lambda: "FLAT"
        st_flat = {"open": []}
        n_flat = rl._crash_bid_entries_for_bar(
            st_flat, cb25, bars_here, ts_bar, False, cfg, setting, "25k",
            t25, acc, None, ts_bar + 60)
        check("live entry: FLAT tide allows only one slot",
              n_flat == 1 and len(st_flat["open"]) == 1, (n_flat, st_flat))
        rl._tide_state_now = lambda: "OUT"
        st_out = {"open": []}
        n_out = rl._crash_bid_entries_for_bar(
            st_out, cb25, bars_here, ts_bar, False, cfg, setting, "25k",
            t25, acc, None, ts_bar + 60)
        check("live entry: OUT tide allows only one slot",
              n_out == 1 and len(st_out["open"]) == 1, (n_out, st_out))
        st_past = {"open": []}
        check("live entry: catch-up bar never opens",
              rl._crash_bid_entries_for_bar(
                  st_past, cb25, bars_here, ts_bar, True, cfg, setting, "25k",
                  t25, acc, None, ts_bar + 60) == 0)
        st_blk = {"open": []}
        check("live entry: no new entry on an exit bar",
              rl._crash_bid_entries_for_bar(
                  st_blk, cb25, bars_here, ts_bar, False, cfg, setting, "25k",
                  t25, acc, None, ts_bar + 60, block_entries=True) == 0)

        # Exit rules: no stop; target limit from next minute; time at 240.
        pos = json.loads(json.dumps(st["open"][0]))
        pos["buy_push_queued"] = True
        st_exit = {"open": [pos]}
        # Deep drop with no target: held (no stop).
        rl._advance_open(st_exit, setting, {"ADAUSD": (
            ts_bar + 60, 96.0, 96.5, 88.0, 90.0, 100.0)},
            ts_bar + 60, ts_bar + 120, push_figure=1.0,
            allow_trend=False, account=acc, con=None)
        check("live exit: deep low does not stop out",
              len(st_exit["open"]) == 1 and not pos.get("closed_at"),
              st_exit)
        # Target next bar: high 98.0 >= 96*1.02=97.92, open 96.0 -> 97.92.
        rl._advance_open(st_exit, setting, {"ADAUSD": (
            ts_bar + 120, 96.0, 98.0, 95.0, 97.5, 100.0)},
            ts_bar + 120, ts_bar + 180, push_figure=1.0,
            allow_trend=False, account=acc, con=None)
        check("live exit: +2% sell limit fills at the limit price",
              st_exit["open"] == [] and pos.get("close_kind") == "target"
              and sell_calls and sell_calls[-1][0] == "target"
              and abs(sell_calls[-1][1] - 97.92) < 1e-9,
              (st_exit, sell_calls[-1:] if sell_calls else []))

        # Time exit at 240 minutes after entry.
        pos2 = json.loads(json.dumps(st["open"][1]))
        pos2["buy_push_queued"] = True
        st_time = {"open": [pos2]}
        pair2 = pos2["pair"]
        coin2 = pos2["pair"].replace("/", "")
        before_ts = ts_bar + 239 * 60
        rl._advance_open(st_time, setting, {coin2: (
            before_ts, 96.0, 96.5, 95.0, 96.1, 100.0)},
            before_ts, before_ts + 60, push_figure=1.0,
            allow_trend=False, account=acc, con=None)
        held_before = len(st_time["open"]) == 1
        at_ts = ts_bar + 240 * 60
        rl._advance_open(st_time, setting, {coin2: (
            at_ts, 96.0, 96.5, 95.0, 96.2, 100.0)},
            at_ts, at_ts + 60, push_figure=1.0,
            allow_trend=False, account=acc, con=None)
        check("live exit: time exit closes at close 240 minutes after entry",
              held_before and st_time["open"] == []
              and pos2.get("close_kind") == "time"
              and sell_calls[-1][0] == "time"
              and abs(sell_calls[-1][1] - 96.2) < 1e-9,
              (held_before, st_time, sell_calls[-1:]))

    # restore live hooks
    rl._record_contest_entry = old["record_entry"]
    rl._record_contest_close = old["record_close"]
    rl._queue_sell_close = old["queue_close"]
    rl._queue_buy_push = old["queue_buy"]
    rl._previous_close = old["prev_close"]
    rl._tide_state_now = old["tide"]
    bs.racer_trade_open = old["trade_open"]
    bs.racer_watch_open = old["watch_open"]
    bs.racer_watch_close = old["watch_close"]
    for k, v in saved_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

    # ── 6. twin saved-25k crash-bid uses the same tide slot table ──────
    def _twin_meta(state_mode, tier="25k", table=None):
        n_min = 8
        O = np.zeros((len(tw.COINS), n_min), dtype=np.float64)
        H = np.zeros_like(O); L = np.zeros_like(O); C = np.zeros_like(O)
        bars = [(100.0, 100.0, 100.0, 100.0)] * n_min
        # minute 1: fill at 96.0 (x=4% below 100, low 95.9)
        bars[1] = (97.0, 97.5, 95.9, 96.5)
        # minute 2: high 98.0 hits target 97.92, open 96.0
        bars[2] = (96.0, 98.0, 95.0, 97.5)
        for coin in ("ADAUSD", "BTCUSD", "ETHUSD"):
            ci = tw.CI[coin]
            for mi, (o, h, l, c) in enumerate(bars):
                O[ci, mi], H[ci, mi], L[ci, mi], C[ci, mi] = o, h, l, c
        cb = {"x_pct": 4.0, "target_pct": 2.0, "hold_min": 240,
              "ticket_usd": 3000.0, "stop_pct": 0.0,
              "fee_rt_pct": tw.CRASH_BID_FEE_RT_PCT}
        return {
            "O": O, "H": H, "L": L, "C": C, "V": np.zeros_like(O),
            "P": 25000.0, "floor": 24250.0, "target": 28000.0,
            "entry_mode": "crash-bid", "crash_bid": cb,
            "crash_bid_tide_slots": table or {"RISING": 2, "FLAT": 1, "OUT": 1},
            "crash_bid_saved": True, "tier_key": tier,
            "tier": {"slots": 2, "slot_usd": 3000.0},
            "tl": None,
        }

    old_meta = getattr(tw, "_META", None)
    old_tide_at = tw._twin_tide_at
    try:
        tw._twin_tide_at = lambda g: {"state": "RISING", "pct": 80.0,
                                      "fresh": True}
        meta = _twin_meta("RISING")
        tw._META = meta
        st_tw = {"_cash": 25000.0, "open": []}
        c_tw = {}
        res = tw.run_window(st_tw, 0, 8, None, 0, 1_800_000_000,
                            use_events=False, counters=c_tw)
        check("twin: saved $25k RISING tide opens two $3,000 crash-bid trades",
              c_tw.get("entries") == 2 and c_tw.get("trades_crash_bid") == 2
              and c_tw.get("exits_target") == 2
              and c_tw.get("entries_crash_bid_ADAUSD") == 1
              and c_tw.get("entries_crash_bid_BTCUSD") == 1,
              (c_tw, res))
        fee_half = tw.CRASH_BID_FEE_RT_PCT / 200.0
        want_net = 3000.0 * ((97.92 / 96.0) * (1.0 - fee_half)
                             - (1.0 + fee_half))
        check("twin: target exits at +2% with 0.40% round-trip cost",
              c_tw.get("realized_cents_crash_bid", 0)
              == int(round(2.0 * want_net * 100.0)), c_tw)

        tw._twin_tide_at = lambda g: {"state": "FLAT", "pct": 50.0,
                                      "fresh": True}
        meta_flat = _twin_meta("FLAT")
        tw._META = meta_flat
        st_flat_tw = {"_cash": 25000.0, "open": []}
        c_flat = {}
        tw.run_window(st_flat_tw, 0, 8, None, 0, 1_800_000_000,
                      use_events=False, counters=c_flat)
        check("twin: saved $25k FLAT tide opens only one crash-bid trade",
              c_flat.get("entries") == 1 and c_flat.get("trades_crash_bid") == 1,
              c_flat)
    finally:
        tw._twin_tide_at = old_tide_at
        tw._META = old_meta

    print(f"\n{PASS} pass, {FAIL} fail")
    if FAILED:
        print("FAILED:", FAILED)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
