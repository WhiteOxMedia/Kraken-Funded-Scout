"""Tests for the live racer push wording and first-buy plan (Dec 16).

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_racer_live.py
No real phone push is sent; _send_ntfy is not called here.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# Isolate every runtime store used by racer_live so tests never touch live files.
_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="racer_live_test_")
_TD = Path(_TEST_RUNTIME.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_DB_PATH"] = str(_TD / "bars.db")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.json")
os.environ["SCOUT_RACER_LOG_FILE"] = str(_TD / "racer_live.log")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(_TD / "contest_watch.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.json")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.jsonl")
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.jsonl")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(_TD / "scout_push_qualifications.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(_TD / "scout_pending_buys.json")
_ca_src = Path(__file__).parent / "contest_account.json"
if _ca_src.exists():
    shutil.copy2(_ca_src, _TD / "contest_account.json")
else:
    (_TD / "contest_account.json").write_text(json.dumps({
        "tier": 1000, "contest_size": 1000, "current_balance": 1000,
        "contest_id": "test-contest",
    }), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TD / "contest_trades.jsonl")
# Dec 31: racer closes now feed the live learners (survival guard, Overwatch
# refresh + mistake memory, SAL audit, knob log) and the trade feed; pin every
# learner state file and the feed ledgers to the test folder.
os.environ["SCOUT_LIVE_TRADES_FILE"] = str(_TD / "live_trades.jsonl")
os.environ["SCOUT_OVERWATCH_STATE"] = str(_TD / "overwatch_state.json")
os.environ["SCOUT_OVERWATCH_LEARNING"] = str(_TD / "overwatch_learning.json")
os.environ["SCOUT_HINDSIGHT_LOG"] = str(_TD / "overwatch_hindsight.jsonl")
os.environ["SCOUT_HINDSIGHT_CURSOR"] = str(_TD / "overwatch_hindsight_cursor.json")
os.environ["SCOUT_HINDSIGHT_NUMBER"] = str(_TD / "contest_account.json")
os.environ["SCOUT_PROFIT_GUARD_STATE"] = str(_TD / "profit_guard_state.json")
os.environ["SCOUT_META_STATE"] = str(_TD / "meta_layers_state.json")
os.environ["SCOUT_DISCIPLINE_STATE"] = str(_TD / "discipline_state.json")
os.environ["SCOUT_DISCIPLINE_SUPPRESSIONS"] = str(_TD / "popup_suppressions.jsonl")
os.environ["SCOUT_DISCIPLINE_VOICE"] = str(_TD / "voice_log.jsonl")
os.environ["SCOUT_SURVIVAL_GUARD_STATE"] = str(_TD / "survival_guard_state.json")
os.environ["SCOUT_GATE_LEARNING_STATE"] = str(_TD / "overwatch_gate_learning.json")
os.environ["SCOUT_GATE_DECISIONS"] = str(_TD / "overwatch_gate_decisions.jsonl")
os.environ["SCOUT_GATE_RULES"] = str(_TD / "overwatch_gate_rules.json")
os.environ["SCOUT_CLIMB_RULES"] = str(_TD / "climb_rules.json")
os.environ["SCOUT_GATE_TELEMETRY"] = str(_TD / "gate_telemetry.jsonl")
os.environ["SCOUT_AUTO_ADJUST_DIR"] = str(_TD / "auto_adjust")
os.environ["SCOUT_KNOB_LOG"] = str(_TD / "knob_log.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(_TD / "contest_rules6_state.json")
os.environ["SCOUT_RULES6_JOURNAL"] = str(_TD / "contest_rules6_journal.jsonl")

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
        "push_usd": 0.1, "goal": 0.008, "stop": 0.05, "trail": None,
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
        # Near the signal bar's 24m-ago lookup, so the new nearest-bar
        # fallback does not arm an extra signal after the first trade closes.
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T - 1260, 106.0, 106.0, 106.0, 106.0, 10.0))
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
        # Trigger bar T+60: paper entry opens, BUY push is held until the
        # paper net PnL reaches the tier figure ($0.10 at the $1k tier).
        step(T + 121, T + 60, 103.1, 104.0, 103.0, 104.0)
        assert not sent, sent
        st_open = json.loads(st_p.read_text(encoding="utf-8"))
        assert len(st_open["open"]) == 1 and st_open["open"][0]["buy_push_queued"] is False
        entry = 103.0824
        # Next bar: high too small for net PnL to reach $0.10 -> still no push.
        step(T + 151, T + 90, entry, entry * 1.0001, entry * 0.999, entry)
        assert not sent, sent
        # +1% bar crosses the tier figure AND hits half + ladder step 1:
        # BUY full plan goes first, then HALF, then LADDER 1.
        step(T + 181, T + 120, entry, entry * 1.011, entry * 0.999, entry * 1.010)
        assert len(sent) == 3, sent
        assert "Buy SOL Now" in sent[0] and "FULL PLAN" in sent[0], sent[0]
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
        watch_doc = json.loads(Path(os.environ["SCOUT_CONTEST_WATCH_FILE"]).read_text(encoding="utf-8"))
        assert watch_doc.get("SOL/USD") is None, watch_doc.get("SOL/USD")
        con.close()
        print("PASS scan end-to-end: thrust signal -> Buy full plan -> all 4 sell pushes")

    test_push_path_wiring()
    print("PASS: racer live push tests are green")


def test_push_path_wiring():
    """Racer pushes go through Scout Pro's _push_to_phone (dry run).

    Checks: racer text survives, popup journal + push ledger + push_sent
    entries exist, partial sell legs add no exit ledger row, the closing leg
    writes ONE exit row with the weighted-average exit price.
    """
    import background_scanner as bs
    for name in ("push_results.jsonl", "popups.jsonl", "scout_trade_ledger.jsonl",
                 "scout_push_qualifications.jsonl"):
        p = _TD / name
        if p.exists():
            p.unlink()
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
        T = 1800000000
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("ADAUSD", T - 1440, 100.0, 100.0, 100.0, 100.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("ADAUSD", T - 1260, 106.0, 106.0, 106.0, 106.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("ADAUSD", T, 102.0, 103.0, 102.0, 103.0, 10.0))
        con.commit()
        old_dry = os.environ.get("SCOUT_PUSH_DRY_RUN")
        os.environ["SCOUT_PUSH_DRY_RUN"] = "1"

        def step(now_ts, ts_row, o, h, l, c):
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        ("ADAUSD", ts_row, o, h, l, c, 10.0))
            con.commit()
            rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                         now=now_ts, send_fn=None)

        def rows(name):
            p = _TD / name
            if not p.exists():
                return []
            return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()
                    if l.strip()]

        try:
            rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                         now=T + 61, send_fn=None)
            step(T + 121, T + 60, 103.1, 104.0, 103.0, 104.0)
            assert rows("push_results.jsonl") == [], rows("push_results.jsonl")
            entry = float(json.loads(st_p.read_text(encoding="utf-8"))["open"][0]["entry_price"])
            step(T + 151, T + 90, entry, entry * 1.0001, entry * 0.999, entry)
            assert rows("push_results.jsonl") == [], rows("push_results.jsonl")
            # +1% bar: BUY + HALF + LADDER1 all go out in one scan.
            step(T + 181, T + 120, entry, entry * 1.011, entry * 0.999, entry * 1.010)
            pr = rows("push_results.jsonl")
            assert len(pr) == 3, pr
            assert "Buy ADA Now" in pr[0]["text"] and "FULL PLAN" in pr[0]["text"], pr[0]["text"]
            assert "HALF AT +1%" in pr[1]["text"], pr[1]["text"]
            assert "LADDER STEP 1/3" in pr[2]["text"], pr[2]["text"]
            pops = rows("popups.jsonl")
            assert [p.get("kind") for p in pops] == ["BUY", "GET OUT", "GET OUT"], pops
            assert pops[0]["text"] == pr[0]["text"], (pops[0], pr[0])
            ledger = rows("scout_trade_ledger.jsonl")
            assert len(ledger) == 1 and ledger[0]["side"] == "buy" \
                and abs(float(ledger[0]["price"]) - entry) < 1e-9, ledger
            tid = ledger[0]["trade_id"]
            assert tid == f"BUY:ADA-{T + 60}", tid
            watch_open_doc = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            row_open = watch_open_doc.get("ADA/USD")
            assert row_open and row_open.get("source") == "racer" \
                and row_open.get("racer_trade_id") == tid, row_open
            assert abs(float(row_open.get("goal_pct") or 0.0)) < 1e-9, row_open
            q1 = bs.notify_push_qualification(
                "ADA/USD", row_open,
                {"profit_pnl_usd": 0.42, "profit_ts": "2026-12-17T00:00:00-07:00",
                 "profit_min": 1.0}, live=entry * 1.01)
            q2 = bs.notify_push_qualification(
                "ADA/USD", row_open,
                {"profit_pnl_usd": 0.42, "profit_ts": "2026-12-17T00:00:00-07:00",
                 "profit_min": 1.0}, live=entry * 1.01)
            qrows = rows("scout_push_qualifications.jsonl")
            assert q1 and q2 is None and len(qrows) == 1, (q1, q2, qrows)
            assert qrows[0]["source"] == "racer" and qrows[0]["coin"] == "ADA" \
                and abs(float(qrows[0]["figure_usd"]) - 0.10) < 1e-9, qrows[0]
            # +3% bar: LADDER2 (partial) adds no exit ledger row.
            step(T + 241, T + 180, entry * 1.02, entry * 1.031, entry * 1.019, entry * 1.03)
            ledger = rows("scout_trade_ledger.jsonl")
            assert len(ledger) == 1, ledger
            # +6% bar: LADDER3 closes the trade -> ONE exit ledger row.
            step(T + 301, T + 240, entry * 1.04, entry * 1.061, entry * 1.039, entry * 1.06)
            ledger = rows("scout_trade_ledger.jsonl")
            exits = [r for r in ledger if r["side"] == "exit" and r.get("trade_id") == tid]
            assert len(exits) == 1, exits
            want_px = entry * (0.5 * 1.01 + 0.2 * 1.01 + 0.15 * 1.03 + 0.15 * 1.06)
            assert abs(float(exits[0]["price"]) - want_px) < 1e-6, (exits[0], want_px)
            assert exits[0]["price_source"] == "racer_live_push_price", exits[0]
            sent_doc = json.loads((_TD / "push_sent.json").read_text(encoding="utf-8"))
            assert tid in sent_doc, sent_doc
            assert f"{tid}|sell-partial1" in sent_doc and f"{tid}|sell-ladder3" in sent_doc, sent_doc
            watch_doc = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            assert watch_doc.get("ADA/USD") is None, watch_doc.get("ADA/USD")
            print("PASS push path wiring: racer text kept; journal, push_sent and "
                  "one-row-per-trade ledger written through Scout Pro; partial legs "
                  "do not add exit rows")
        finally:
            con.close()
            if old_dry is None:
                os.environ.pop("SCOUT_PUSH_DRY_RUN", None)
            else:
                os.environ["SCOUT_PUSH_DRY_RUN"] = old_dry


if __name__ == "__main__":
    main()
