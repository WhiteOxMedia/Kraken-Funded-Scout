"""Focused tests for the Dec 16 audit fixes.

Run from the scout folder with the venv Python:
    .venv/Scripts/python.exe test_audit_fixes.py

All runtime stores are redirected to a temp folder. No live push, no phone
network call, no live rule change and no live contest balance write happens.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
_TMP = tempfile.TemporaryDirectory(prefix="scout_audit_fixes_",
                                    ignore_cleanup_errors=True)
TD = Path(_TMP.name)

# Redirect every runtime store before importing the modules under test.
os.environ["SCOUT_RUNTIME_DIR"] = str(TD)
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(TD / "push_results.test.jsonl")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(TD / "push_sent.test.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(TD / "trade_ids.test.json")
os.environ["SCOUT_NOTICES_FILE"] = str(TD / "scout_notices.test.jsonl")
os.environ["SCOUT_POPUPS_FILE"] = str(TD / "popups.test.jsonl")
os.environ["SCOUT_PUSH_CANARY_JSON"] = str(TD / "push_canary.test.json")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(TD / "scout_trade_ledger.test.jsonl")
os.environ["SCOUT_RACER_LOG_FILE"] = str(TD / "racer_live.test.log")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(TD / "contest_account.test.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(TD / "contest_trades.test.jsonl")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(TD / "contest_watch.test.json")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(TD / "scout_push_qualifications.test.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(TD / "scout_pending_buys.test.json")

import contest_account as ca
import background_scanner as bs
import nightly_selfcheck as ns
import racer_live as rl

MST = rl.MST
DEFAULT_CONTEST_ID = "2026-12-11T08:02:30.583799-07:00"
ZEC_SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.1, "goal": 0.008, "stop": 0.05, "trail": None,
    "hold": 720, "partial": "half1", "ladder": "3step",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
PASS = 0


def ok(name):
    global PASS
    PASS += 1
    print("PASS " + name)


def reset_contest(balance=1000.0, contest_id=DEFAULT_CONTEST_ID):
    ca.STATE_FILE = Path(os.environ["SCOUT_CONTEST_ACCOUNT_FILE"])
    ca.TRADES_FILE = Path(os.environ["SCOUT_CONTEST_TRADES_FILE"])
    ca.STATE_LOCK_FILE = ca.STATE_FILE.with_suffix(".json.lock")
    ca.TRADES_FILE.write_text("", encoding="utf-8")
    doc = {
        "tier": 1000, "contest_size": 1000.0, "current_balance": float(balance),
        "updated_at": "2026-12-16T15:00:00-07:00", "contest_id": contest_id,
        "applied_trades": {}, "applied_pnl_total": 0.0, "applied_closes": 0,
        "contest_high": float(balance), "contest_high_at": "2026-12-16T15:00:00-07:00",
    }
    ca.STATE_FILE.write_text(json.dumps(doc, indent=1), encoding="utf-8")


def ts_utc(h, m):
    return int(datetime(2026, 12, 16, h, m, tzinfo=timezone.utc).timestamp())


def test_zec_replay():
    """Item 1: cached ZEC 11:53 / 12:29 -> only the goal close at +0.8%."""
    _db_p = ROOT / "ohlcv_cache.db"
    _ok_db = False
    if _db_p.is_file():
        try:
            _pr = sqlite3.connect(f"file:{_db_p}?mode=ro", uri=True)
            _ok_db = bool(_pr.execute(
                "SELECT 1 FROM ohlcv1m WHERE pair='ZECUSD' LIMIT 1").fetchone())
            _pr.close()
        except sqlite3.Error:
            _ok_db = False
    if not _ok_db:
        print("SKIP test_zec_replay: ohlcv_cache.db has no ZEC 1m tape in this checkout")
        return
    reset_contest(balance=996.462966861435)
    src = sqlite3.connect(f"file:{ROOT / 'ohlcv_cache.db'}?mode=ro", uri=True)
    with tempfile.TemporaryDirectory(prefix="zec_replay_",
                                      ignore_cleanup_errors=True) as td:
        td = Path(td)
        db = td / "zec.db"
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, primary key (pair, ts))")
        for t in (ts_utc(18, 27), ts_utc(18, 51), ts_utc(18, 52), ts_utc(19, 28)):
            row = src.execute(
                "SELECT pair, ts, open, high, low, close, volume FROM ohlcv1m "
                "WHERE pair='ZECUSD' AND ts=?", (t,)).fetchone()
            assert row, f"missing cached ZEC bar {t}"
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)", row)
        con.commit()
        con.close()
        src.close()

        cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
        cfg["active_setting"] = ZEC_SETTING
        cfg["tiers"]["1k"] = {"start": 1000, "slot_usd": 1000, "slots": 1,
                              "push_usd": 0.1, "depth_usd": 5000}
        cfg_p = td / "racer_config.json"
        cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
        st_p = td / "racer_live_state.json"
        state = {
            "version": 1, "rule_hash": rl._setting_hash(ZEC_SETTING),
            "started_at": "2026-12-16T18:50:00+00:00", "plan_announced": False,
            "coin_cursor": {c: 0 for c in rl.COINS},
            "pending_signals": [], "open": [], "push_queue": [],
            "missed_signals": [],
        }
        state["coin_cursor"]["ZECUSD"] = ts_utc(18, 51) - 60
        st_p.write_text(json.dumps(state), encoding="utf-8")

        sent = []

        def fake_send(text, prio, attempt, **kw):
            sent.append(text)
            return True

        # 18:52:05 UTC closes the 18:51 signal bar and arms the pending signal.
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db,
                     now=ts_utc(18, 52) + 5, send_fn=fake_send)
        assert not sent, sent
        # 11:53:04 MST = 18:53:04 UTC, cutoff 18:52 UTC (trigger bar closed).
        # Paper entry opens; the BUY push is held until the paper net PnL
        # reaches the tier figure ($0.10 at the $1k tier).
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db,
                     now=ts_utc(18, 53) + 4, send_fn=fake_send)
        assert not sent, sent
        st = json.loads(st_p.read_text(encoding="utf-8"))
        assert len(st["open"]) == 1, st
        pos = st["open"][0]
        assert pos.get("buy_push_queued") is False, pos
        assert abs(float(pos["entry_price"]) - 626.520816) < 1e-6, pos
        # Current sizing (slot cap $1,000, 5% risk, 5% stop, $996.46 book):
        # full $996.46 notional.
        assert abs(float(pos["notional"]) - 996.46) < 0.01, pos
        # The 18:52 bar also formed a new pending signal in this reduced DB;
        # clear it to represent the hours between 11:53 and 12:29.
        st["pending_signals"] = []
        st_p.write_text(json.dumps(st), encoding="utf-8")

        # 12:29:10 MST = 19:29:10 UTC, cutoff 19:28 UTC (the +1% / goal bar).
        # GOAL HIT = STAY CLOSE (Dec 27): BUY push + ONE hold push, NO sell.
        sent.clear()
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db,
                     now=ts_utc(19, 29) + 10, send_fn=fake_send)
        goal_pushes = list(sent)

        print("  ZEC 12:29 pushes now:")
        for t in goal_pushes:
            for ln in t.splitlines():
                print("    | " + ln)

        assert len(goal_pushes) == 2, f"expected BUY + only stay-close hold, got {len(goal_pushes)}: {goal_pushes}"
        buy = goal_pushes[0]
        assert buy.splitlines()[0].startswith("Buy ZEC Now"), buy
        assert "$996.46" in buy and "FULL PLAN" in buy, buy
        hold = goal_pushes[1]
        assert "GOAL HIT (Stay Close) — ZEC" in hold, hold
        assert "(+0.8% goal reached)" in hold, hold
        assert "Scout holds" in hold and "Stop stays live" in hold, hold
        assert "the trend sends \"Get Out Now\" when it turns" in hold, hold
        assert "SELL" not in hold.upper(), hold
        for forbidden in ("HALF AT +1%", "LADDER STEP", "STOP HIT"):
            assert forbidden not in hold, hold
        st2 = json.loads(st_p.read_text(encoding="utf-8"))
        assert len(st2["open"]) == 1, st2
        pos2 = st2["open"][0]
        assert pos2.get("stay_close") is True, pos2
        assert abs(float(pos2["remaining_frac"]) - 1.0) < 1e-9, pos2
        assert not pos2.get("exit_legs") and not pos2.get("steps_done"), pos2
        assert pos2["trade_id"] == pos["trade_id"], pos2
        ok("ZEC 11:53/12:29 replay: entry + ONE GOAL HIT (Stay Close) push, no sell, trade open")

        # Contest book stays open: no close row and the position is still open.
        rows = [json.loads(l) for l in ca.TRADES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(rows) == 0, rows
        acc = json.loads(ca.STATE_FILE.read_text(encoding="utf-8"))
        assert float(acc["current_balance"]) == 996.462966861435, acc["current_balance"]
        assert pos["trade_id"] in (acc.get("racer_open_trades") or {}), acc.get("racer_open_trades")
        ok("ZEC stay-close keeps the contest book open (no close row, balance unchanged)")

        # Stop stays live: a later bar through the -5% stop still exits.
        con = sqlite3.connect(db)
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("ZECUSD", ts_utc(19, 30), 620.0, 630.0, 590.0, 600.0, 10.0))
        con.commit()
        con.close()
        st2["pending_signals"] = []
        st_p.write_text(json.dumps(st2), encoding="utf-8")
        sent.clear()
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db,
                     now=ts_utc(19, 31) + 10, send_fn=fake_send)
        stop_pushes = list(sent)
        assert any("SELL ZEC NOW — STOP HIT (-5%)" in x for x in stop_pushes), stop_pushes
        assert not any("GOAL HIT" in x and "SELL" in x.upper() for x in stop_pushes), stop_pushes
        st3 = json.loads(st_p.read_text(encoding="utf-8"))
        assert not st3["open"], st3
        rows = [json.loads(l) for l in ca.TRADES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(rows) == 1, rows
        row = rows[0]
        assert row["pair"] == "ZEC/USD" and row["source"] == "racer_live", row
        assert row["price_source"] == "push_price", row
        assert "push prices" in row["note"], row
        assert row["applied"] is True, row
        assert row["closed_by"] == "racer_stop", row
        acc = json.loads(ca.STATE_FILE.read_text(encoding="utf-8"))
        assert float(acc["current_balance"]) < 996.462966861435, acc["current_balance"]
        assert not (acc.get("racer_open_trades") or {}), acc.get("racer_open_trades")
        print(f"  replay contest row: exit={row['exit']:.6f} pnl_net={row['pnl_net']} balance={acc['current_balance']:.4f}")
        ok("ZEC stay-close stop exit wrote contest close row and moved contest balance")


def test_remaining_frac_before_close():
    """Item 1: a stop/time close uses remaining_frac, never full size."""
    reset_contest()
    setting = dict(ZEC_SETTING)
    now = time.time()
    pos = {
        "pair": "ZECUSD", "coin": "ZEC", "entry_ts": int(now) - 600,
        "entry_price": 100.0, "notional": 1000.0, "remaining_frac": 0.5,
        "steps_done": ["partial1"], "exit_legs": [], "trade_id": "BUY:ZEC-1",
        "opened_at": rl._now_iso(now - 600), "plan": rl.plan_steps(setting),
    }
    state = {"open": [pos], "push_queue": []}
    bar = (int(now), 100.0, 100.5, 94.0, 94.5, 1.0)  # -5% stop hit
    rl._advance_open(state, setting, {"ZECUSD": bar}, int(now), now)
    assert not state["open"], state
    assert len(state["push_queue"]) == 1, state["push_queue"]
    txt = state["push_queue"][0]["text"]
    assert "Sell 100% of what is left = $500.00" in txt, txt
    assert "$1,000.00" not in txt, txt
    ok("remaining_frac is updated before close push: 50% left sells $500.00, not $1,000.00")


def test_rule_change_keeps_open_setting():
    """A rule change applies to new pushes only: the open push keeps its own
    goal, stop and hold; the new rule takes over for new entries."""
    setting_b = dict(ZEC_SETTING)
    setting_b["push_usd"] = 0.2
    setting_b["stop"] = 0.04
    setting_b["goal"] = 0.02
    setting_b["hold"] = 180
    hash_a = rl._setting_hash(ZEC_SETTING)
    hash_b = rl._setting_hash(setting_b)
    open_pos = {
        "pair": "ZECUSD", "coin": "ZEC", "entry_ts": ts_utc(18, 52),
        "entry_price": 626.520816, "notional": 996.46, "remaining_frac": 1.0,
        "steps_done": [], "exit_legs": [], "trade_id": "BUY:ZEC-1797447120",
        "plan": rl.plan_steps(ZEC_SETTING), "setting": dict(ZEC_SETTING),
        "opened_at": "2026-12-16T18:53:04+00:00",
    }
    state = {
        "version": 1, "rule_hash": hash_a, "plan_announced": True,
        "coin_cursor": {c: 0 for c in rl.COINS}, "pending_signals": [],
        "open": [open_pos], "push_queue": [], "missed_signals": [],
    }
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, high real, "
                "low real, close real, volume real)")
    try:
        state = rl._ensure_state(state, con, ts_utc(18, 52), hash_b, time.time())
    finally:
        con.close()
    assert state["rule_hash"] == hash_b, state.get("rule_hash")
    assert len(state["open"]) == 1 and state["open"][0]["pair"] == "ZECUSD", state["open"]
    kept = state["open"][0]["setting"]
    assert kept["goal"] == 0.008 and kept["stop"] == 0.05 and kept["hold"] == 720, kept

    # The open ZEC push still uses its own entry-setting for exits, not the
    # new rule (+2.0% goal, -4% stop, 180 min hold).
    pset = rl._pos_setting(state["open"][0], setting_b)
    assert pset["goal"] == 0.008 and pset["stop"] == 0.05 and pset["hold"] == 720, pset

    with tempfile.TemporaryDirectory(prefix="rule_block_",
                                      ignore_cleanup_errors=True) as td:
        td = Path(td)
        db = td / "bars.db"
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, high real, "
                    "low real, close real, volume real, primary key (pair, ts))")
        con.commit()
        con.close()
        cfg_p = td / "racer_config.json"
        cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
        cfg["active_setting"] = setting_b
        cfg["tiers"]["1k"] = {"start": 1000, "slot_usd": 1000, "slots": 1}
        cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
        st_p = td / "state.json"
        now = time.time()
        state2 = dict(state)
        state2["open"] = [open_pos]
        state2["push_queue"] = []
        state2["rule_hash"] = hash_a
        st_p.write_text(json.dumps(state2), encoding="utf-8")
        sent = []
        reset_contest()
        out = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db,
                           now=now + 1,
                           send_fn=lambda *a, **k: sent.append(a) or True)
        assert not sent, sent
        assert out.get("open") and out["open"][0]["pair"] == "ZECUSD", out
        assert out["rule_hash"] == hash_b, out
        assert out["open"][0]["setting"]["goal"] == 0.008, out["open"][0].get("setting")
    ok("rule change keeps the open push's own goal/stop/hold; new rule applies to new pushes")


def test_contest_entry_exit_writer():
    """Item 3: code records entry in contest account and close in contest ledger."""
    reset_contest(balance=1000.0, contest_id="test-contest")
    now = time.time()
    pos = {
        "pair": "SOLUSD", "coin": "SOL", "entry_ts": int(now) - 600,
        "entry_price": 100.0, "notional": 1000.0, "remaining_frac": 1.0,
        "steps_done": [], "exit_legs": [], "trade_id": "BUY:SOL-999",
        "opened_at": rl._now_iso(now - 600), "plan": rl.plan_steps(ZEC_SETTING),
    }
    rl._record_contest_entry(pos, ZEC_SETTING)
    acc = json.loads(ca.STATE_FILE.read_text(encoding="utf-8"))
    assert "BUY:SOL-999" in (acc.get("racer_open_trades") or {}), acc
    rl._record_exit_leg(pos, 1.0, 101.0, "goal", now)
    rl._record_contest_close(pos, ZEC_SETTING, now, "goal")
    acc = json.loads(ca.STATE_FILE.read_text(encoding="utf-8"))
    assert not (acc.get("racer_open_trades") or {}), acc
    assert acc["applied_closes"] == 1, acc
    assert float(acc["current_balance"]) > 1000.0, acc["current_balance"]
    rows = [json.loads(l) for l in ca.TRADES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["entry"] == 100.0 and row["exit"] == 101.0 and row["size"] == 1000.0, row
    assert row["applied"] is True and row["balance_after"] == round(acc["current_balance"], 2), row
    assert row["source"] == "racer_live" and row["price_source"] == "push_price", row
    assert "push prices" in row["note"], row
    ok("contest ledger writes entry at open and close row + balance at exit")


def test_full_push_text():
    """Item 7: push_results stores the full push text, not a 90-char preview."""
    old = os.environ.get("SCOUT_PUSH_DRY_RUN")
    os.environ["SCOUT_PUSH_DRY_RUN"] = "1"
    ca.STATE_FILE = Path(os.environ["SCOUT_CONTEST_ACCOUNT_FILE"])
    ca.TRADES_FILE = Path(os.environ["SCOUT_CONTEST_TRADES_FILE"])
    ca.STATE_LOCK_FILE = ca.STATE_FILE.with_suffix(".json.lock")
    try:
        long_text = ("Buy ZEC Now — $996.46\n"
                     "in $626.52 · stop $595.19 · goal +0.8%\n"
                     "get out by 23:53 MST (720 min) · risk 5% ($49.82)\n"
                     "why: THRUST — +3.062% move over 24 min (rule +2.5%) on any of the 13 coins\n"
                     "FULL PLAN — $1k contest · risk 5% per trade = $49.82\n"
                     "Goal: +0.8% — sell 100% of what is left")
        assert len(long_text) > 180
        assert bs._send_ntfy(long_text, "high", "try 1", title="Scout Pro",
                             kind="entry", trade_key="TEST:FULLTEXT") is True
        rows = [json.loads(l) for l in Path(bs.PUSH_RESULTS_FILE).read_text(encoding="utf-8").splitlines() if l.strip()]
        assert rows, "no push result written"
        row = rows[-1]
        assert row.get("text") == long_text, (row.get("text"), long_text)
        assert row["ok"] is True and row["trade_key"] == "TEST:FULLTEXT", row

        sent_text = ("Buy SOL Now — $996.46\n"
                     "in $54.41 · stop $51.69 · goal +0.8%\n"
                     "get out by 22:00 MST (720 min) · risk 5% ($49.82)\n"
                     "why: THRUST — +2.7% move over 24 min")
        bs._PUSH_PAIR_STATE.clear()
        bs._push_state = {"text": "", "ts": 0.0}
        bs._push_to_phone(sent_text, signal_side="buy")
        rows = [json.loads(l) for l in Path(bs.PUSH_RESULTS_FILE).read_text(encoding="utf-8").splitlines() if l.strip()]
        row = rows[-1]
        assert row.get("text") and len(row["text"]) > 100 and "\n" in row["text"], row
        assert "why:" in row["text"].lower(), row
        ok("push_results.jsonl stores full push text for ntfy and _push_to_phone")
    finally:
        if old is None:
            os.environ.pop("SCOUT_PUSH_DRY_RUN", None)
        else:
            os.environ["SCOUT_PUSH_DRY_RUN"] = old


def test_dynamic_sell_labels():
    """Item 7: stop/hold wording comes from the active setting."""
    setting = dict(ZEC_SETTING)
    setting["stop"] = 0.025
    setting["hold"] = 180
    stop_txt = rl.format_sell_step_push(
        "SOLUSD", 100.0, 1000.0, "stop", None, 0.5,
        last_px=97.5, stop=setting["stop"], hold=setting["hold"])
    assert "STOP HIT (-2.5%)" in stop_txt, stop_txt
    assert "$500.00" in stop_txt, stop_txt
    time_txt = rl.format_sell_step_push(
        "SOLUSD", 100.0, 1000.0, "time", None, 0.5,
        last_px=101.0, stop=setting["stop"], hold=setting["hold"])
    assert "HOLD LIMIT 3H (180 min)" in time_txt, time_txt
    state = {"push_queue": []}
    pos = {"pair": "SOLUSD", "entry_price": 100.0, "notional": 1000.0,
           "remaining_frac": 0.5, "entry_ts": 1}
    rl._queue_sell_close(state, pos, "time", 101.0, time.time(), "time", setting=setting)
    assert "the 180 min hold limit was reached" in state["push_queue"][0]["text"], state
    src = (ROOT / "racer_live.py").read_text(encoding="utf-8")
    assert "STOP HIT (-5%)" not in src and "HOLD LIMIT 12H" not in src
    ok("sell wording reads stop 2.5% and hold 180 min from active setting")


def test_racer_logging_and_push_sent():
    """Item 9: racer_live.log gets log lines; push_sent blocks restart dupes."""
    log_p = TD / "racer_log_test.log"
    os.environ["SCOUT_RACER_LOG_FILE"] = str(log_p)
    rl._setup_logging()
    rl.logger.info("audit-fix logging proof line")
    for h in list(rl.logging.getLogger().handlers):
        try:
            h.flush()
            h.close()
        except Exception:
            pass
    assert log_p.exists() and "audit-fix logging proof line" in log_p.read_text(encoding="utf-8"), log_p
    os.environ["SCOUT_RACER_LOG_FILE"] = str(TD / "racer_live.test.log")

    ps_p = TD / "push_sent_dedupe.json"
    old_ps = os.environ.get("SCOUT_PUSH_SENT_FILE")
    os.environ["SCOUT_PUSH_SENT_FILE"] = str(ps_p)
    try:
        now = time.time()
        ps_p.write_text(json.dumps({"BUY:ZEC-1": now - 5}), encoding="utf-8")
        calls = []

        def fake_send(text, prio, attempt, **kw):
            calls.append(kw.get("trade_key"))
            return True

        st1 = {"push_queue": [{"id": "1", "text": "x", "prio": "high", "kind": "entry",
                               "trade_key": "BUY:ZEC-1", "attempts": 0, "next_ts": now,
                               "mark_plan": True}]}
        assert rl.flush_pushes(st1, send_fn=fake_send, now=now) == 0
        assert calls == [] and st1["push_queue"] == [] and st1["plan_announced"] is True
        st2 = {"push_queue": [{"id": "2", "text": "y", "prio": "high", "kind": "entry",
                               "trade_key": "BUY:ZEC-2", "attempts": 0, "next_ts": now,
                               "mark_plan": True}]}
        assert rl.flush_pushes(st2, send_fn=fake_send, now=now) == 1
        assert calls == ["BUY:ZEC-2"], calls
        saved = json.loads(ps_p.read_text(encoding="utf-8"))
        assert "BUY:ZEC-2" in saved and "BUY:ZEC-1" in saved, saved
        # Simulate a restart with the same queue item persisted.
        st3 = {"push_queue": [{"id": "2", "text": "y", "prio": "high", "kind": "entry",
                               "trade_key": "BUY:ZEC-2", "attempts": 0, "next_ts": now,
                               "mark_plan": True}]}
        assert rl.flush_pushes(st3, send_fn=fake_send, now=now + 1) == 0
        assert calls == ["BUY:ZEC-2"] and st3["push_queue"] == []
        ok("racer_live.log receives log lines; push_sent blocks duplicate send after restart")
    finally:
        if old_ps is None:
            os.environ.pop("SCOUT_PUSH_SENT_FILE", None)
        else:
            os.environ["SCOUT_PUSH_SENT_FILE"] = old_ps


def test_static_and_cleanup_checks():
    """Items 4, 5, 8: cleanup, INFO stderr ignore, bounce syntax, config, watchdog."""
    assert ns.stderr_problem_lines("09:47 AM [INFO] cache refreshed\n") == []
    assert ns.stderr_problem_lines("09:47 AM [ERROR] boom\n") != []
    assert ns.stderr_problem_lines("Traceback (most recent call last):\n") != []

    ast.parse((ROOT / "bounce_live.py").read_text(encoding="utf-8"))
    assert b"\r\r\n" not in (ROOT / "bounce_live.py").read_bytes()

    for cp in (ROOT / "racer_config.json",
               ROOT.parent / "scout_sandbox" / "racer_config.json"):
        if not cp.is_file():
            continue
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        log_p = cp.parent / cfg["change_log"]
        if not log_p.exists():
            alt = ROOT / "sandbox" / Path(cfg["change_log"]).name
            assert alt.exists(), (cp, cfg["change_log"])
        else:
            assert log_p.resolve().exists(), (cp, cfg["change_log"])

    live_state = [ROOT / n for n in (
        "watchdog_state.json", "push_results.jsonl", "push_sent.json",
        "trade_ids.json", "scout_trade_ledger.jsonl", "scout_notices.jsonl")]
    if not all(p.is_file() for p in live_state):
        ok("live cleanup checks skipped: runtime state files absent in a clean clone")
        return
    wd = json.loads((ROOT / "watchdog_state.json").read_text(encoding="utf-8"))
    assert "backfill" not in (wd.get("down") or {}), wd

    pr = [json.loads(l) for l in (ROOT / "push_results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert not any(str(r.get("time", "")).startswith("2026-12-16T14:19") for r in pr)
    ps = json.loads((ROOT / "push_sent.json").read_text(encoding="utf-8"))
    assert not any(k in ps for k in ("BUY:PUMP-1797455979", "BUY:FIL-1797455979",
                                     "BUY:SOL-1797455987", "BUY:SOL-1797455987|exit"))
    ti = json.loads((ROOT / "trade_ids.json").read_text(encoding="utf-8"))
    # Exact Dec 16 test keys only: a real later BUY:SOL from live is fine.
    assert not any(k in ti for k in ("BUY:PUMP-1797455979", "BUY:FIL-1797455979",
                                     "BUY:SOL-1797455987"))
    ld = [json.loads(l) for l in (ROOT / "scout_trade_ledger.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert not any(str(r.get("time", "")).startswith("2026-12-16T14:19") for r in ld)
    nt = [json.loads(l) for l in (ROOT / "scout_notices.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert not any(str(r.get("ts", "")).startswith("2026-12-16T14:19") for r in nt)
    ok("cleanup done; INFO stderr ignored; bounce_live parses; change_log exists; down.backfill gone")


def main():
    test_zec_replay()
    test_remaining_frac_before_close()
    test_rule_change_keeps_open_setting()
    test_contest_entry_exit_writer()
    test_full_push_text()
    test_dynamic_sell_labels()
    test_racer_logging_and_push_sent()
    test_static_and_cleanup_checks()
    print(f"\nALL PASS ({PASS} checks)")


if __name__ == "__main__":
    main()
