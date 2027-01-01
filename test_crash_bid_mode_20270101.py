"""Tests for the crash-bid paper mode in paper_twin_2026_12_29.py.

Paper only. No live file, no live order, no live setting.
Run: python -X utf8 test_crash_bid_mode_20270101.py

Covers:
  1. defaults match the crash-bid branch best grid row (X=3.0%, target=2.0%,
     hold=480 min, ticket $100) and the options validate;
  2. bid rounding, tick-through fill rule and buy at min(open, bid);
  3. fee rule (0.40% round trip, half on entry and half on exit);
  4. target sell limit from the next minute, time exit at hold, no stop;
  5. one position at a time and coin order (ADAUSD first);
  6. the new mode runs through run_window and the CLI exposes the flags;
  7. optional stop (--crash-bid-stop, default 0 = off): stop off matches
     today, stop fires at the minute low, gap through the stop fills at
     the worse price, target hit before the stop sells at the target;
  8. crash-bid honours --learners: on records learner updates on each
     close, off records none; run_full keeps the learners setting.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import paper_twin_2026_12_29 as tw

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


def _meta(bars_by_coin, n_min, x=3.0, target=2.0, hold=480, ticket=100.0,
          P=1000.0, floor=970.0, pass_target=1120.0, stop=None):
    O = np.zeros((len(tw.COINS), n_min), dtype=np.float64)
    H = np.zeros_like(O)
    L = np.zeros_like(O)
    C = np.zeros_like(O)
    for coin, bars in bars_by_coin.items():
        ci = tw.CI[coin]
        for mi, (o, h, l, c) in enumerate(bars):
            O[ci, mi] = o
            H[ci, mi] = h
            L[ci, mi] = l
            C[ci, mi] = c
    cb = {"x_pct": x, "target_pct": target, "hold_min": hold,
          "ticket_usd": ticket, "fee_rt_pct": tw.CRASH_BID_FEE_RT_PCT}
    if stop is not None:
        cb["stop_pct"] = stop
    return {
        "O": O, "H": H, "L": L, "C": C, "V": np.zeros_like(O),
        "P": P, "floor": floor, "target": pass_target,
        "entry_mode": "crash-bid",
        "crash_bid": cb,
    }


def _run(meta, n_min, start_j=0, end_j=None, ts_base=1800000000):
    old = getattr(tw, "_META", None)
    tw._META = meta
    try:
        st = {"_cash": float(meta["P"]), "open": []}
        counters = {}
        res = tw.run_window(st, start_j, n_min if end_j is None else end_j,
                            None, 0, ts_base, use_events=False,
                            counters=counters)
        return st, counters, res
    finally:
        tw._META = old


def _flat_bars(n_min, price=100.0):
    return [(price, price, price, price)] * n_min


def main():
    # ── 1. defaults and option checks ────────────────────────────────────
    p = tw._crash_bid_params()
    check("defaults: X=3.0%, target=2.0%, hold=480 min, ticket $100",
          p["x_pct"] == 3.0 and p["target_pct"] == 2.0
          and p["hold_min"] == 480 and p["ticket_usd"] == 100.0, p)
    check("defaults: fee is 0.40% round trip (contest)",
          p["fee_rt_pct"] == 0.40, p)
    p2 = tw._crash_bid_params(x_pct=1.5, target_pct=1.0, hold_min=60,
                              ticket_usd=25.0)
    check("options: X, target, hold and ticket can be changed",
          p2["x_pct"] == 1.5 and p2["target_pct"] == 1.0
          and p2["hold_min"] == 60 and p2["ticket_usd"] == 25.0, p2)
    bad_ok = True
    for kw in ({"x_pct": 0.0}, {"target_pct": 0.0}, {"hold_min": 0},
               {"ticket_usd": 0.0}):
        try:
            tw._crash_bid_params(**kw)
            bad_ok = False
        except RuntimeError:
            pass
    check("options: bad values are refused", bad_ok)
    check("mode: default entry mode is live",
          tw._resolve_entry_mode(None) == "live"
          and tw._resolve_entry_mode("live") == "live")
    check("mode: crash-bid alias resolves",
          tw._resolve_entry_mode("crash-bid") == "crash-bid"
          and tw._resolve_entry_mode("crash_bid") == "crash-bid")
    bad_mode = False
    try:
        tw._resolve_entry_mode("bogus")
    except RuntimeError:
        bad_mode = True
    check("mode: unknown entry mode is refused", bad_mode)
    check("mode: coin list is the 13 crash-bid coins",
          len(tw.CRASH_BID_COINS) == 13
          and all(c in tw.CI for c in tw.CRASH_BID_COINS), tw.CRASH_BID_COINS)

    # ── 2. bid rounding and fill rule ────────────────────────────────────
    check("bid: X% below close, rounded down to tick",
          abs(tw._crash_bid_bid(100.0, 3.0, 0.1) - 97.0) < 1e-12
          and abs(tw._crash_bid_bid(100.05, 3.0, 0.1) - 97.0) < 1e-12
          and abs(tw._crash_bid_bid(0.5, 3.0, 0.000001) - 0.485) < 1e-9)
    check("fill: a mere touch at the bid does not fill",
          tw._crash_bid_fill(100.0, 98.0, 98.0, 97.0, 97.5, 3.0, 0.1) is None)
    check("fill: low one tick through the bid fills at the bid",
          tw._crash_bid_fill(100.0, 98.0, 98.5, 96.9, 97.5, 3.0, 0.1)
          == 97.0)
    check("fill: open below the bid fills at the open",
          tw._crash_bid_fill(100.0, 96.0, 96.5, 95.0, 95.5, 3.0, 0.1)
          == 96.0)
    check("fill: no fill above one tick through the bid",
          tw._crash_bid_fill(100.0, 98.0, 98.5, 96.95, 97.0, 3.0, 0.1)
          is None)

    # ── 3. fee and fill end-to-end ───────────────────────────────────────
    # BTCUSD tick 0.1. Minute 0 close 100 -> minute 1 bid 97.0.
    # Minute 1 opens 98.0 and trades 96.9 (one tick through 97.0): buy 97.0.
    # Target = 97.0 * 1.02 = 98.94; minute 2 high 98.9 does not hit it.
    # Minute 3 opens 99.5 above target: sell limit fills at the open 99.5.
    bars = _flat_bars(6)
    bars[1] = (98.0, 98.5, 96.9, 97.5)
    bars[2] = (97.5, 98.9, 95.0, 96.0)
    bars[3] = (99.5, 100.0, 99.0, 99.8)
    meta = _meta({"BTCUSD": bars}, 6, hold=480)
    st, c, res = _run(meta, 6)
    fh = tw.CRASH_BID_FEE_RT_PCT / 200.0
    entry = 97.0
    qty = 100.0 / entry
    cash_entry = 1000.0 - 100.0 * (1.0 + fh)
    cash_exit = cash_entry + qty * 99.5 * (1.0 - fh)
    check("fee: entry charges the ticket plus half the 0.40% fee",
          cash_entry < 1000.0 and round(1000.0 - cash_entry, 6) == 100.2)
    check("fill+target: fills at the bid, exits at the open above target",
          c.get("entries") == 1 and c.get("exits_target") == 1
          and c.get("exits_time", 0) == 0, c)
    check("fee: exit credits qty*price*(1 - half fee); net = gross - 0.40%",
          abs(float(st["_cash"]) - cash_exit) < 1e-9,
          (st["_cash"], cash_exit))
    net_cents = int(round((cash_exit - 1000.0) * 100.0))
    check("fee: realized cents booked on the trade",
          c.get("realized_cents_crash_bid") == net_cents
          and c.get("trades_crash_bid") == 1 and c.get("wins_crash_bid") == 1,
          (c.get("realized_cents_crash_bid"), net_cents))
    check("fee: net dollar result matches gross minus 0.40% round trip",
          abs((cash_exit - 1000.0)
              - (qty * (99.5 - entry) - 100.0 * 2.0 * fh
                 - 100.0 * fh * ((99.5 / entry) - 1.0))) < 1e-9,
          cash_exit - 1000.0)

    # Target sells at the limit price when the open is below it.
    bars = _flat_bars(5)
    bars[1] = (98.0, 98.5, 96.9, 97.5)
    bars[2] = (98.0, 99.0, 97.8, 98.5)   # high 99.0 >= 98.94, open 98.0
    meta = _meta({"BTCUSD": bars}, 5, hold=480)
    st2, c2, _ = _run(meta, 5)
    exp2 = cash_entry + (100.0 / entry) * 98.94 * (1.0 - fh)
    check("target: fills at the sell limit price when open is lower",
          c2.get("exits_target") == 1 and abs(st2["_cash"] - exp2) < 1e-9,
          (st2["_cash"], exp2))

    # Target is not checked on the entry minute itself.
    bars = _flat_bars(3)
    bars[0] = (100.0, 100.0, 100.0, 100.0)
    bars[1] = (98.0, 120.0, 96.9, 99.0)  # entry minute, high far above target
    bars[2] = (97.5, 97.8, 96.0, 97.0)   # no target; hold=1 -> time exit
    meta = _meta({"BTCUSD": bars}, 3, hold=1)
    st3, c3, _ = _run(meta, 3)
    exp3 = cash_entry + (100.0 / entry) * 97.0 * (1.0 - fh)
    check("target: entry minute high is ignored; time exit closes next minute",
          c3.get("exits_target", 0) == 0 and c3.get("exits_time") == 1
          and abs(st3["_cash"] - exp3) < 1e-9, (c3, st3["_cash"], exp3))

    # ── 4. no stop loss, time exit at hold minutes ───────────────────────
    bars = _flat_bars(8)
    bars[1] = (98.0, 98.5, 96.9, 97.5)      # fill at 97.0
    bars[2] = (97.0, 97.5, 90.0, 91.0)      # -6% drop, no stop
    bars[3] = (91.0, 91.5, 90.5, 91.0)      # still held
    bars[4] = (91.0, 91.5, 90.8, 91.2)      # hold=3 -> time exit at close
    bars[5] = (91.2, 91.2, 91.2, 91.2)
    meta = _meta({"BTCUSD": bars}, 8, hold=3)
    st4, c4, _ = _run(meta, 8)
    exp4 = cash_entry + (100.0 / entry) * 91.2 * (1.0 - fh)
    check("no stop: a deep low does not exit; time exit at close of hold bar",
          c4.get("exits_time") == 1 and c4.get("exits_target", 0) == 0
          and c4.get("stops", 0) == 0
          and abs(st4["_cash"] - exp4) < 1e-9, (c4, st4["_cash"], exp4))
    check("time exit: fill minute is the entry, exit is entry + hold",
          st4["open"] == [] and c4.get("entries") == 1
          and c4.get("trades_crash_bid") == 1, c4)

    # ── 5. one position at a time and coin order ─────────────────────────
    ada = _flat_bars(6)
    btc = _flat_bars(6)
    # minute 0 close 100 on both coins -> minute 1 bid 97.0 on both.
    ada[1] = (98.0, 98.5, 96.0, 97.5)
    btc[1] = (98.0, 98.5, 96.9, 97.5)
    # minute 2: both coins again through the bid, but ADA is still open.
    ada[2] = (97.0, 97.5, 90.0, 97.0)
    btc[2] = (97.0, 97.5, 90.0, 97.0)
    # minute 3: ADA time exit (hold=2) at close; BTC also through the bid but
    # no new entry on the exit minute.
    ada[3] = (97.2, 97.8, 90.0, 97.4)
    btc[3] = (97.2, 97.8, 90.0, 97.4)
    # minute 4: BTC bid from minute 3 close 97.4 -> 94.4; fills at 94.4.
    ada[4] = (97.4, 97.4, 97.4, 97.4)
    btc[4] = (95.0, 95.0, 94.3, 94.8)
    btc[5] = (94.8, 95.0, 94.5, 94.8)  # below target, still open at window end
    meta = _meta({"ADAUSD": ada, "BTCUSD": btc}, 6, hold=2)
    old = getattr(tw, "_META", None)
    tw._META = meta
    try:
        st5 = {"_cash": 1000.0, "open": []}
        c5 = {}
        # Step minute by minute to prove there is never more than one position.
        max_open = 0
        open_trace = []
        for j in range(6):
            tw._run_crash_bid_window(st5, j, j + 1, None, 0, 1800000000, c5)
            max_open = max(max_open, len(st5.get("open") or []))
            open_trace.append(bool(st5.get("open")))
    finally:
        tw._META = old
    check("one position: never more than one open position", max_open == 1,
          open_trace)
    check("one position: first fill in coin order is ADAUSD, not BTCUSD",
          c5.get("entries") == 2
          and c5.get("entries_crash_bid_ADAUSD") == 1
          and c5.get("entries_crash_bid_BTCUSD") == 1, c5)
    check("one position: no new entry while open or on the exit minute",
          c5.get("entries") == 2 and c5.get("trades_crash_bid") == 1, c5)
    p_open = (st5.get("open") or [{}])[0]
    check("one position: second entry is BTCUSD at 94.4 on minute 4",
          p_open.get("pair") == "BTC/USD"
          and abs(float(p_open.get("entry_price") or 0.0) - 94.4) < 1e-9
          and int(p_open.get("entry_ts") or 0) == 1800000000 + 4 * 60,
          p_open)

    # ── 5b. optional stop (default off) ──────────────────────────────────
    p_def = tw._crash_bid_params()
    p_stop = tw._crash_bid_params(stop_pct=2.0)
    bad_stop = False
    try:
        tw._crash_bid_params(stop_pct=-1.0)
    except RuntimeError:
        bad_stop = True
    check("stop: default stop is 0 (off)", p_def.get("stop_pct") == 0.0, p_def)
    check("stop: stop percent can be set above 0",
          p_stop.get("stop_pct") == 2.0, p_stop)
    check("stop: a negative stop is refused", bad_stop)

    # Stop off: explicitly 0 gives exactly the same result as no stop key.
    bars = _flat_bars(8)
    bars[1] = (98.0, 98.5, 96.9, 97.5)      # fill at 97.0
    bars[2] = (97.0, 97.5, 90.0, 91.0)      # -6% drop
    bars[3] = (91.0, 91.5, 90.5, 91.0)
    bars[4] = (91.0, 91.5, 90.8, 91.2)      # hold=3 -> time exit at close
    bars[5] = (91.2, 91.2, 91.2, 91.2)
    m_off_a = _meta({"BTCUSD": bars}, 8, hold=3)
    m_off_b = _meta({"BTCUSD": bars}, 8, hold=3, stop=0.0)
    st_a, c_a, res_a = _run(m_off_a, 8)
    st_b, c_b, res_b = _run(m_off_b, 8)
    check("stop off: stop_pct 0 matches today exactly",
          abs(float(st_a["_cash"]) - float(st_b["_cash"])) < 1e-12
          and c_a == c_b and c_a.get("stops", 0) == 0
          and c_a.get("exits_stop", 0) == 0
          and res_a.get("outcome") == res_b.get("outcome"), (c_a, c_b))

    # Stop fires: entry 97.0, stop 2% -> stop line 95.06; minute 2 opens
    # 97.0 above the line and trades 94.0. Close at the minute low 94.0.
    bars = _flat_bars(6)
    bars[1] = (98.0, 98.5, 96.9, 97.5)      # fill at 97.0
    bars[2] = (97.0, 97.5, 94.0, 96.0)      # low 94.0 <= 95.06 -> stop
    bars[3] = (96.0, 96.5, 95.5, 96.0)
    m_st = _meta({"BTCUSD": bars}, 6, hold=480, stop=2.0)
    st_s, c_s, res_s = _run(m_st, 6)
    exp_s = cash_entry + (100.0 / entry) * 94.0 * (1.0 - fh)
    check("stop fires: closes at the minute low with the 0.40% fee",
          c_s.get("exits_stop") == 1 and c_s.get("stops") == 1
          and c_s.get("exits_target", 0) == 0
          and c_s.get("exits_time", 0) == 0
          and abs(float(st_s["_cash"]) - exp_s) < 1e-9,
          (c_s, st_s["_cash"], exp_s))
    net_s = int(round((exp_s - 1000.0) * 100.0))
    check("stop fires: trade, loss and realized cents are booked",
          c_s.get("trades_crash_bid") == 1
          and c_s.get("wins_crash_bid", 0) == 0
          and c_s.get("realized_cents_crash_bid") == net_s
          and c_s.get("worst_trade_cents") == net_s,
          (c_s.get("realized_cents_crash_bid"), net_s))

    # Gap through the stop: minute 2 opens 92.0, below the 95.06 stop line,
    # and trades 91.0. The worse price (the low 91.0) is used.
    bars = _flat_bars(6)
    bars[1] = (98.0, 98.5, 96.9, 97.5)      # fill at 97.0
    bars[2] = (92.0, 93.0, 91.0, 92.5)      # gap below the stop
    bars[3] = (92.5, 93.0, 92.0, 92.5)
    m_gap = _meta({"BTCUSD": bars}, 6, hold=480, stop=2.0)
    st_g, c_g, res_g = _run(m_gap, 6)
    exp_g = cash_entry + (100.0 / entry) * 91.0 * (1.0 - fh)
    check("gap through stop: fills at the worse price (the minute low)",
          c_g.get("exits_stop") == 1 and c_g.get("stops") == 1
          and abs(float(st_g["_cash"]) - exp_g) < 1e-9,
          (c_g, st_g["_cash"], exp_g))
    check("gap through stop: gap fill is below both open and stop price",
          91.0 <= min(92.0, 97.0 * (1.0 - 2.0 / 100.0))
          and st_g["_cash"] < cash_entry + (100.0 / entry) * 92.0 * (1.0 - fh),
          st_g["_cash"])

    # Target hit before the stop: minute 2 low 96.0 is above the 95.06 stop
    # line and high 99.0 hits the 98.94 target. Sell at the target limit.
    bars = _flat_bars(6)
    bars[1] = (98.0, 98.5, 96.9, 97.5)      # fill at 97.0
    bars[2] = (97.0, 99.0, 96.0, 98.9)      # target 98.94 hit, stop untouched
    bars[3] = (98.9, 99.0, 96.0, 97.0)
    m_ts = _meta({"BTCUSD": bars}, 6, hold=480, stop=2.0)
    st_t, c_t, res_t = _run(m_ts, 6)
    exp_t = cash_entry + (100.0 / entry) * 98.94 * (1.0 - fh)
    check("target before stop: target exit wins, stop does not fire",
          c_t.get("exits_target") == 1 and c_t.get("exits_stop", 0) == 0
          and c_t.get("stops", 0) == 0
          and abs(float(st_t["_cash"]) - exp_t) < 1e-9,
          (c_t, st_t["_cash"], exp_t))

    # ── 5c. crash-bid learning follows --learners ────────────────────────
    import json as _json
    import os as _os
    import tempfile as _tempfile

    _env_map = {
        "SCOUT_OVERWATCH_STATE": "overwatch_state.json",
        "SCOUT_OVERWATCH_LEARNING": "overwatch_learning.json",
        "SCOUT_HINDSIGHT_LOG": "overwatch_hindsight.jsonl",
        "SCOUT_HINDSIGHT_CURSOR": "overwatch_hindsight_cursor.json",
        "SCOUT_HINDSIGHT_NUMBER": "contest_account.json",
        "SCOUT_HINDSIGHT_STATE": "overwatch_state.json",
        "SCOUT_PROFIT_GUARD_STATE": "profit_guard_state.json",
        "SCOUT_META_STATE": "meta_layers_state.json",
        "SCOUT_DISCIPLINE_STATE": "discipline_state.json",
        "SCOUT_DISCIPLINE_SUPPRESSIONS": "popup_suppressions.jsonl",
        "SCOUT_DISCIPLINE_VOICE": "voice_log.jsonl",
        "SCOUT_SURVIVAL_GUARD_STATE": "survival_guard_state.json",
        "SCOUT_GATE_LEARNING_STATE": "overwatch_gate_learning.json",
        "SCOUT_GATE_DECISIONS": "overwatch_gate_decisions.jsonl",
        "SCOUT_GATE_RULES": "overwatch_gate_rules.json",
        "SCOUT_CLIMB_RULES": "climb_rules.json",
        "SCOUT_GATE_TELEMETRY": "gate_telemetry.jsonl",
        "SCOUT_GATE_LEDGERS": "popup_suppressions.jsonl",
        "SCOUT_AUTO_ADJUST_DIR": "auto_adjust",
        "SCOUT_KNOB_LOG": "knob_log.jsonl",
        "SCOUT_CONTEST_ACCOUNT_FILE": "contest_account.json",
        "SCOUT_CONTEST_TRADES_FILE": "contest_trades.jsonl",
        "SCOUT_LIVE_TRADES_FILE": "live_trades.jsonl",
        "SCOUT_POPUPS_FILE": "popups.jsonl",
        "SCOUT_COMBO_SCOREBOARD": "contest_combo_scoreboard.json",
        "SCOUT_TWIN_STATE_DIR": ".",
        "SCOUT_CONSOLE_STATE": "console_state.json",
    }
    _saved_env = {k: _os.environ.get(k) for k in _env_map}
    _tmp_learn = Path(_tempfile.mkdtemp(prefix="cb_learn_"))
    _d_on = _tmp_learn / "on"
    _d_off = _tmp_learn / "off"
    _d_on.mkdir(parents=True)
    _d_off.mkdir(parents=True)

    def _point_env(d):
        for _k, _fn in _env_map.items():
            _os.environ[_k] = str(d if _fn == "." else (d / _fn))

    def _seed_acct(d):
        (d / "contest_account.json").write_text(_json.dumps({
            "tier": 1000, "contest_size": 1000.0, "start_balance": 1000.0,
            "current_balance": 1000.0, "contest_high": 1000.0,
            "contest_low": 1000.0, "phase": "CONTEST",
            "contest_id": "paper_twin"}), encoding="utf-8")
        for name in ("contest_trades.jsonl", "live_trades.jsonl",
                     "popups.jsonl"):
            (d / name).write_text("", encoding="utf-8")
        (d / "console_state.json").write_text("{}", encoding="utf-8")

    _lbars = _flat_bars(6)
    _lbars[1] = (98.0, 98.5, 96.9, 97.5)   # fill at 97.0
    _lbars[2] = (97.0, 97.5, 94.0, 96.0)   # stop at 2% fills at 94.0
    _lbars[3] = (96.0, 96.5, 95.5, 96.0)

    import twin_learners as _tl
    _saved_cad = dict(tw._TWIN_CAD)
    try:
        _point_env(_d_on)
        _seed_acct(_d_on)
        _m_on = _meta({"BTCUSD": _lbars}, 6, hold=480, stop=2.0)
        _m_on["tl"] = _tl
        _m_on["sett"] = {"goal": 0.03, "stop": 0.02, "hold": 720,
                         "filters": {}, "params": {}}
        _st_on, _c_on, _r_on = _run(_m_on, 6)
        _klog = _d_on / "knob_log.jsonl"
        _klines = ([x for x in _klog.read_text(encoding="utf-8").splitlines()
                    if x.strip()] if _klog.exists() else [])
        check("learners on: crash-bid close feeds the learner chain",
              _c_on.get("learners_close_runs") == 1
              and _c_on.get("learners_close_errors", 0) == 0
              and len(_klines) >= 1,
              (_c_on, len(_klines)))
        check("learners on: learner state files are written on the close",
              (_d_on / "overwatch_state.json").exists()
              and (_d_on / "overwatch_learning.json").exists()
              and (_d_on / "meta_layers_state.json").exists()
              and (_d_on / "survival_guard_state.json").exists()
              and (_d_on / "contest_trades.jsonl").read_text(
                  encoding="utf-8").strip() != "",
              sorted(p.name for p in _d_on.iterdir()))
        check("learners on: crash-bid entry is noted as a popup row",
              (_d_on / "popups.jsonl").read_text(
                  encoding="utf-8").strip() != "",
              (_d_on / "popups.jsonl").read_text(encoding="utf-8"))

        _point_env(_d_off)
        _m_off = _meta({"BTCUSD": _lbars}, 6, hold=480, stop=2.0)
        _st_off, _c_off, _r_off = _run(_m_off, 6)
        _off_files = sorted(p.name for p in _d_off.iterdir())
        check("learners off: crash-bid close records no learner updates",
              _c_off.get("learners_close_runs") is None
              and _c_off.get("profile_updates") is None
              and "knob_log.jsonl" not in _off_files
              and "overwatch_state.json" not in _off_files
              and "overwatch_learning.json" not in _off_files
              and "meta_layers_state.json" not in _off_files
              and "survival_guard_state.json" not in _off_files
              and "contest_trades.jsonl" not in _off_files,
              (_c_off, _off_files))
        check("learners on/off: the trade itself is unchanged",
              _c_on.get("realized_cents_crash_bid")
              == _c_off.get("realized_cents_crash_bid")
              and _c_on.get("exits_stop") == _c_off.get("exits_stop") == 1
              and abs(float(_st_on["_cash"])
                      - float(_st_off["_cash"])) < 1e-12,
              (_st_on["_cash"], _st_off["_cash"]))

        # run_full must keep --learners on for crash-bid (no forced-off path).
        class _StopSetup(Exception):
            pass

        def _run_full_calls_install(flag):
            calls = []
            _old_install = _tl.install
            _old_gate = tw._check_gate
            _old_setup = tw._setup_shared
            _tl.install = lambda: calls.append(True)
            tw._check_gate = lambda: {"zero_mismatches": True}

            def _stop_setup():
                raise _StopSetup()

            tw._setup_shared = _stop_setup
            try:
                try:
                    tw.run_full(tiers=["1k"], paths=[0],
                                entry_mode="crash-bid", learners_on=flag,
                                out_json=_tmp_learn / "probe.json")
                except _StopSetup:
                    pass
            finally:
                _tl.install = _old_install
                tw._check_gate = _old_gate
                tw._setup_shared = _old_setup
            return bool(calls)

        check("run_full: crash-bid with learners on installs the learner chain",
              _run_full_calls_install(True))
        check("run_full: crash-bid with learners off does not install it",
              not _run_full_calls_install(False))
    finally:
        for _k, _v in _saved_env.items():
            if _v is None:
                _os.environ.pop(_k, None)
            else:
                _os.environ[_k] = _v
        tw._TWIN_CAD.clear()
        tw._TWIN_CAD.update(_saved_cad)

    # ── 6. the new mode runs and the CLI exposes the options ─────────────
    bars = _flat_bars(6)
    bars[1] = (98.0, 98.5, 96.9, 97.5)
    bars[3] = (99.5, 100.0, 99.0, 99.8)
    meta = _meta({"BTCUSD": bars}, 6, hold=480)
    st6, c6, res6 = _run(meta, 6)
    check("mode runs: run_window routes to crash-bid and returns a result",
          isinstance(res6, dict) and res6.get("outcome") == "unresolved"
          and c6.get("entries") == 1 and c6.get("exits_target") == 1,
          (res6, c6))
    hp = subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / "paper_twin_2026_12_29.py"),
         "--help"], capture_output=True, text=True, cwd=str(ROOT))
    out = hp.stdout + hp.stderr
    check("cli: twin exposes --entry-mode crash-bid and its defaults",
          hp.returncode == 0 and "--entry-mode" in out
          and "--crash-bid-x" in out and "--crash-bid-target" in out
          and "--crash-bid-hold" in out and "--crash-bid-ticket" in out
          and "--crash-bid-stop" in out,
          out[-400:])
    hs = subprocess.run(
        [sys.executable, "-X", "utf8",
         str(ROOT / "paper_twin_2026_12_29_shard_runner.py"), "--help"],
        capture_output=True, text=True, cwd=str(ROOT))
    outs = hs.stdout + hs.stderr
    check("cli: shard runner exposes --entry-mode and the crash-bid options",
          hs.returncode == 0 and "--entry-mode" in outs
          and "--crash-bid-x" in outs and "--crash-bid-ticket" in outs
          and "--crash-bid-stop" in outs,
          outs[-400:])

    print(f"\n{PASS} pass, {FAIL} fail")
    if FAILED:
        print("FAILED:", FAILED)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
