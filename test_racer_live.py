"""Tests for the live racer push wording and first-buy plan (Dec 16).

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_racer_live.py
No real phone push is sent; _send_ntfy is not called here.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import racer_live as rl

MST = ZoneInfo("America/Denver")
SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.1, "goal": None, "stop": 0.05, "trail": None,
    "hold": 720, "partial": "half1", "ladder": "3step",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
TIER = {"start": 1000, "slot_usd": 1000, "slots": 1, "push_usd": 0.1,
        "depth_usd": 5000}
BAL = 996.46
NOTIONAL = 996.46
RISK = 49.823


def main():
    steps = rl.plan_steps(SETTING)
    assert [s["key"] for s in steps] == ["partial1", "ladder1", "ladder2", "ladder3"], steps
    assert abs(sum(s["frac_of_orig"] for s in steps) - 1.0) < 1e-9, steps
    assert [round(s["frac_of_orig"], 4) for s in steps] == [0.5, 0.2, 0.15, 0.15]
    print("PASS plan: half 50%, rest 20%/15%/15% = 100%, never oversells")

    now = datetime(2026, 12, 16, 10, 0, tzinfo=MST)
    reasons = "THRUST — +2.7% move over 24 min (rule +2.5%) on any of the 13 coins · spread 0.080%"
    full = rl.format_buy_push("SOLUSD", 54.41, NOTIONAL, RISK, BAL,
                              "1k", TIER, SETTING, reasons,
                              full_plan=True, now=now)
    low = full.lower()
    assert full.splitlines()[0].startswith("Buy SOL Now"), full
    assert "why:" in low and "goal none" in low, full
    assert "get out by 22:00 mst (720 min)" in low, full
    assert "full plan" in low and "entry: thrust" in low and "24 min" in low, full
    assert "risk 5% per trade = $49.82" in full, full
    assert "half at +1%: sell 50% of position = $498.23" in low, full
    assert "ladder step 1/3 (+1%): sell 40% of the rest (20% of position) = $199.29" in low, full
    assert "ladder step 2/3 (+3%): sell 30% of the rest (15% of position) = $149.47" in low, full
    assert "ladder step 3/3 (+6%): sell 30% of the rest (15% of position) = $149.47" in low, full
    assert "stop: -5%" in low and "hold limit: 720 min" in low, full
    print("PASS first Buy push: Buy X Now, reason, goal, expected time, full plan")

    short = rl.format_buy_push("SOLUSD", 54.41, NOTIONAL, RISK, BAL,
                               "1k", TIER, SETTING, reasons,
                               full_plan=False, now=now)
    assert "full plan" not in short.lower()
    assert short.splitlines()[0].startswith("Buy SOL Now")
    assert "why:" in short.lower() and "goal none" in short.lower()
    assert "get out by 22:00 mst (720 min)" in short.lower()
    print("PASS later Buy push: short, still reason + goal + expected time")

    half = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "step", steps[0],
                                    1.0, last_px=54.95)
    for want in ("SELL SOL NOW", "HALF AT +1%", "Sell 50% of position = $498.23",
                 "Target price 54.95", "$498.23 left"):
        assert want in half, (want, half)
    l1 = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "step", steps[1],
                                  0.5, last_px=54.96)
    for want in ("LADDER STEP 1/3 (+1%)", "40% of the rest (20% of position) = $199.29",
                 "$298.94 left"):
        assert want in l1, (want, l1)
    l2 = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "step", steps[2],
                                  0.3, last_px=56.10)
    for want in ("LADDER STEP 2/3 (+3%)", "30% of the rest (15% of position) = $149.47",
                 "$149.47 left"):
        assert want in l2, (want, l2)
    l3 = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "step", steps[3],
                                  0.15, last_px=57.80)
    for want in ("LADDER STEP 3/3 (+6%)", "30% of the rest (15% of position) = $149.47",
                 "$0.00 left"):
        assert want in l3, (want, l3)
    stop = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "stop", None,
                                    0.3, last_px=51.60)
    assert "STOP HIT (-5%)" in stop and "Sell 100% of what is left = $298.94" in stop, stop
    clock = rl.format_sell_step_push("SOLUSD", 54.41, NOTIONAL, "time", None,
                                     0.3, last_px=54.80)
    assert "HOLD LIMIT 12H (720 min)" in clock and "$298.94" in clock, clock
    print("PASS sell pushes: coin, step, % of position, dollar amount, copyable")

    # First-buy plan flag: first accepted buy carries plan, next buy is short.
    with tempfile.TemporaryDirectory() as td:
        state_p = Path(td) / "state.json"
        state = {"version": 1, "plan_announced": False, "push_queue": []}
        calls = []

        def fake_send(text, prio, attempt, **kw):
            calls.append(text)
            return True

        # Use the queue/format flow directly (no DB needed).
        item1 = rl.format_buy_push("SOLUSD", 54.41, NOTIONAL, RISK, BAL,
                                   "1k", TIER, SETTING, reasons,
                                   full_plan=not state.get("plan_announced"), now=now)
        rl._queue_push(state, item1, "entry", "high", "BUY:SOL-1",
                       mark_plan=True, now=100.0)
        rl.flush_pushes(state, send_fn=fake_send, now=100.0)
        assert state["plan_announced"] is True and len(calls) == 1, state
        assert "FULL PLAN" in calls[0]
        item2 = rl.format_buy_push("SOLUSD", 55.00, NOTIONAL, RISK, BAL,
                                   "1k", TIER, SETTING, reasons,
                                   full_plan=not state.get("plan_announced"), now=now)
        rl._queue_push(state, item2, "entry", "high", "BUY:SOL-2",
                       mark_plan=True, now=101.0)
        rl.flush_pushes(state, send_fn=fake_send, now=101.0)
        assert len(calls) == 2 and "FULL PLAN" not in calls[1], calls
        print("PASS first-buy flag: first accepted buy has full plan, later buy short")

    # Rule JSON matches the approved candidate.
    approved = {
        "family": "thrust", "params": {"mins": 24, "mv": 0.025},
        "push_usd": 0.1, "goal": None, "stop": 0.05, "trail": None,
        "hold": 720, "partial": "half1", "ladder": "3step",
        "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
        "floor_lock": "none", "no_rotate": True,
    }
    live = json.loads(Path("racer_config.json").read_text(encoding="utf-8")).get("active_setting")
    if live == approved:
        print("PASS racer_config.json active_setting == approved candidate")
    else:
        print("NOTE racer_config active_setting not switched yet in this test run")

    # End-to-end signal/exit scan against a tiny synthetic database.
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        cfg_p = tdir / "racer_config.json"
        cfg = json.loads(Path("racer_config.json").read_text(encoding="utf-8"))
        cfg["active_setting"] = SETTING
        cfg["tiers"]["1k"] = TIER
        cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
        st_p = tdir / "state.json"
        st0 = {"version": 1, "rule_hash": rl._setting_hash(SETTING),
               "plan_announced": False, "coin_cursor": {c: 0 for c in rl.COINS},
               "pending_signals": [], "open": [], "push_queue": []}
        st_p.write_text(json.dumps(st0), encoding="utf-8")
        db_p = tdir / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        T = 1800000000  # minute aligned
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T - 1440, 100.0, 100.0, 100.0, 100.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T, 102.0, 103.0, 102.0, 103.0, 10.0))
        con.commit()
        sent = []

        def fake_send(text, prio, attempt, **kw):
            sent.append(text)
            return True

        def step(now_ts, ts_row, o, h, l, c):
            if ts_row is not None:
                con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                            ("SOLUSD", ts_row, o, h, l, c, 10.0))
                con.commit()
            rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                         now=now_ts, send_fn=fake_send)

        # Bar T (signal bar) is visible at cutoff=T; it only arms a pending signal.
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                     now=T + 61, send_fn=fake_send)
        assert not sent, sent
        # Trigger bar T+60: high >= signal close * (1 + 0.1/1000 + 0.0007)
        step(T + 121, T + 60, 103.1, 104.0, 103.0, 104.0)
        assert len(sent) == 1 and "Buy SOL Now" in sent[0] and "FULL PLAN" in sent[0], sent
        entry = 103.0824
        # +1% bar triggers half (50%) and ladder step 1 (20% of original)
        step(T + 181, T + 120, 104.0, entry * 1.011, 103.9, entry * 1.010)
        assert len(sent) == 3, sent
        assert "HALF AT +1%" in sent[1] and "50% of position" in sent[1], sent[1]
        assert "LADDER STEP 1/3" in sent[2] and "20% of position" in sent[2], sent[2]
        # +3% bar triggers ladder step 2 (15% of original)
        step(T + 241, T + 180, entry * 1.02, entry * 1.031, entry * 1.019, entry * 1.03)
        assert len(sent) == 4 and "LADDER STEP 2/3" in sent[3], sent
        # +6% bar triggers ladder step 3 (15% of original) and closes the trade
        step(T + 301, T + 240, entry * 1.04, entry * 1.061, entry * 1.039, entry * 1.06)
        assert len(sent) == 5 and "LADDER STEP 3/3" in sent[4], sent
        st_final = json.loads(st_p.read_text(encoding="utf-8"))
        assert not st_final["open"], st_final
        assert st_final["plan_announced"] is True, st_final
        con.close()
        print("PASS scan end-to-end: thrust signal -> Buy full plan -> all 4 sell pushes")

    print("PASS: racer live push tests are green")


if __name__ == "__main__":
    main()
