"""Tests for the live trendline exit (Dec 31 2026).

Rule: exit when a 5-minute candle closes below the uptrend line's lower
zone edge (line x 0.998).  The same algorithm is wired into the live
racer exit path (racer_live._advance_open) and the twin seam.

Run: .venv/Scripts/python.exe -X utf8 test_trendline_exit_20261231.py
No live files, database rows, watch rows or pushes are touched.
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from pathlib import Path

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="trendline_exit_test_")
_TD = Path(_TEST_RUNTIME.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.json")
os.environ["SCOUT_RACER_LOG_FILE"] = str(_TD / "racer_live.log")
os.environ["SCOUT_RACER_SUSPEND_FILE"] = str(_TD / "racer_suspend.json")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(_TD / "contest_watch.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.json")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.jsonl")
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.jsonl")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(_TD / "scout_push_qualifications.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(_TD / "scout_pending_buys.json")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TD / "contest_trades.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(_TD / "contest_rules6_state.json")
os.environ["SCOUT_RULES6_JOURNAL"] = str(_TD / "contest_rules6_journal.jsonl")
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
(_TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "contest_id": "test-contest",
}), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
(_TD / "contest_watch.json").write_text("{}", encoding="utf-8")

import trendline_exit as tle     # noqa: E402
import racer_live as rl          # noqa: E402

BASE = 1800000000  # 300-second aligned epoch seconds (5m bucket start)
ENTRY_TS = BASE + 5 * 300  # entry in 5m bucket 5
TS_BAR = BASE + 11 * 300 + 240  # the 1m bar that closes bucket 11 (5m close)


def _bars_5m(last_close: float = 101.0):
    """Rising swing lows 90 (bar 2) and 98.5 (bar 8); rising line above.

    Line through (2, 90) and (8, 98.5): slope 8.5/6 = 1.41667.
    At bar 11 the active line is 90 + 1.41667*9 = 102.75; the lower zone
    edge is 102.75 x 0.998 = 102.5445.  A close under the edge breaks it.
    """
    rows = [
        (95.0, 96.5, 94.5, 95.0),
        (95.0, 96.5, 94.8, 95.0),
        (94.0, 95.0, 90.0, 93.0),    # swing low 2 = 90
        (93.0, 96.0, 92.5, 94.0),
        (94.0, 97.5, 93.0, 96.0),
        (96.0, 99.0, 96.0, 98.0),
        (98.0, 101.0, 99.0, 100.0),
        (100.0, 103.0, 100.5, 102.0),
        (102.0, 103.5, 98.5, 102.0),  # swing low 8 = 98.5
        (102.0, 104.5, 99.5, 104.0),
        (104.0, 107.0, 101.0, 106.0),
        (103.0, 104.0, 100.5, float(last_close)),
    ]
    out = []
    for b, (o, h, l, c) in enumerate(rows):
        out.append((BASE + b * 300, o, h, l, c))
    return out


def _rows_1m(bars5):
    out = []
    for bucket, o, h, l, c in bars5:
        for m in range(5):
            out.append((bucket + m * 60, o, h, l, c))
    return out


def _write_db(bars5, pair="ZECUSD"):
    td = tempfile.mkdtemp(prefix="trendline_db_")
    db_p = Path(td) / "bars.db"
    con = sqlite3.connect(db_p)
    con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                "high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    for ts, o, h, l, c in _rows_1m(bars5):
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    (pair, ts, o, h, l, c, 10.0))
    con.commit()
    return con


def _state(pair="ZEC/USD", entry_price=100.0):
    setting = {
        "family": "thrust", "params": {"mins": 24, "mv": 0.025},
        "push_usd": 0.1, "goal": None, "stop": 0.05, "trail": None,
        "hold": 720, "partial": "none", "ladder": "none",
        "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
        "floor_lock": "none", "no_rotate": True,
    }
    return setting, {
        "version": 1,
        "rule_hash": rl._setting_hash(setting),
        "plan_announced": True,
        "coin_cursor": {c: TS_BAR for c in rl.COINS},
        "pending_signals": [],
        "open": [{
            "pair": pair, "coin": pair[:-3], "entry_ts": ENTRY_TS,
            "entry_price": entry_price, "notional": 1000.0,
            "risk_usd": 49.82, "balance_at_entry": 1000.0,
            "remaining_frac": 1.0, "steps_done": [], "exit_legs": [],
            "stop_px": entry_price * 0.95,
            "trade_id": f"BUY:{pair[:-3]}-{ENTRY_TS}",
            "plan": [], "setting": dict(setting),
            "opened_at": rl._now_iso(ENTRY_TS), "buy_push_queued": True,
            "tier_key": "1k", "slot_usd": 1000.0,
            "last_bar_ts": TS_BAR - 60, "last_px": entry_price,
            "contest_entry_recorded": True,
        }],
        "push_queue": [],
        "missed_signals": [],
    }


def test_pure_rule():
    bars = _bars_5m(last_close=101.0)
    hit = tle.trendline_break_on_1m_rows(_rows_1m(bars), TS_BAR, ENTRY_TS)
    assert hit is not None, "line break should fire"
    assert abs(hit["close"] - 101.0) < 1e-9, hit
    assert abs(hit["line"] - 102.75) < 1e-6, hit
    assert abs(hit["edge"] - 102.75 * 0.998) < 1e-6, hit
    print("PASS pure: 5m close 101.0 < line 102.75 x 0.998 = 102.5445 fires")

    # Just above the lower zone edge: no exit.
    above = tle.trendline_break_on_1m_rows(
        _rows_1m(_bars_5m(last_close=103.0)), TS_BAR, ENTRY_TS)
    assert above is None, above
    print("PASS pure: 5m close 103.0 > edge 102.5445 does not fire")

    # Only a 5-minute close counts.
    early = tle.trendline_break_on_1m_rows(
        _rows_1m(_bars_5m(last_close=101.0)), TS_BAR - 60, ENTRY_TS)
    assert early is None, early
    print("PASS pure: non-5m-close minute does not fire")

    # A break at or before the entry is not an exit for this trade.
    late_entry = BASE + 11 * 300 + 240
    none_entry = tle.trendline_break_on_1m_rows(
        _rows_1m(_bars_5m(last_close=101.0)), TS_BAR, late_entry)
    assert none_entry is None, none_entry
    print("PASS pure: 5m close at/before entry is ignored")


def test_live_seam():
    con = _write_db(_bars_5m(last_close=101.0))
    try:
        hit = rl._trendline_exit_fire(con, "ZECUSD", ENTRY_TS, TS_BAR)
        assert hit and abs(hit["close"] - 101.0) < 1e-9, hit
        assert rl._trendline_exit_fire(con, "ZECUSD", ENTRY_TS,
                                       TS_BAR - 60) is None
        assert rl._trendline_exit_fire(None, "ZECUSD", ENTRY_TS,
                                       TS_BAR) is None
        print("PASS racer seam: DB 1m bars -> 5m close break fires only "
              "on the 5m close")
    finally:
        con.close()


def test_live_exit_path_closes_position():
    con = _write_db(_bars_5m(last_close=101.0))
    try:
        setting, st = _state()
        pos = st["open"][0]
        bar = (TS_BAR, 103.0, 104.0, 100.5, 101.0, 10.0)
        rl._advance_open(st, setting, {"ZEC/USD": bar}, TS_BAR, TS_BAR + 60,
                         push_figure=0.1, allow_trend=False, account=None,
                         con=con)
        assert not st["open"], st
        assert pos.get("close_kind") == "trendline", pos
        assert any((x.get("kind") == "trendline")
                   for x in pos.get("exit_legs") or []), pos
        texts = [str(it.get("text") or "") for it in st.get("push_queue") or []]
        assert any("TRENDLINE BREAK" in t.upper() for t in texts), texts
        assert any("GET OUT NOW" in t.upper() for t in texts), texts
        row = json.loads((_TD / "contest_trades.jsonl").read_text(
            encoding="utf-8").splitlines()[-1])
        assert row.get("closed_by") == "racer_trendline", row
        print("PASS racer exit path: 5m line break closes the position, "
              "queues the sell push and records closed_by racer_trendline")
    finally:
        con.close()


def test_live_exit_path_keeps_position_above_edge():
    con = _write_db(_bars_5m(last_close=103.0))
    try:
        setting, st = _state()
        bar = (TS_BAR, 103.0, 104.0, 100.5, 103.0, 10.0)
        rl._advance_open(st, setting, {"ZEC/USD": bar}, TS_BAR, TS_BAR + 60,
                         push_figure=0.1, allow_trend=False, account=None,
                         con=con)
        assert len(st["open"]) == 1, st
        assert not any((x.get("kind") == "trendline")
                       for x in st["open"][0].get("exit_legs") or []), st
        print("PASS racer exit path: close above the edge keeps the "
              "position open")
    finally:
        con.close()


def test_twin_wiring():
    src = (Path(__file__).resolve().parent / "paper_twin_2026_12_29.py").read_text(
        encoding="utf-8")
    assert "rl._trendline_exit_fire = _twin_trendline_fire" in src
    assert "trendline_break_on_1m_rows" in src
    assert "(int(ts_bar) + 60) % 300 == 0" in src
    assert "The trendline exit checks every 5m close; never skip past one." in src
    assert "exit_goal_stop_hold" in src
    print("PASS twin wiring: twin patches the live trendline seam and "
          "never skips a 5m close")


def main():
    test_pure_rule()
    test_live_seam()
    test_live_exit_path_closes_position()
    test_live_exit_path_keeps_position_above_edge()
    test_twin_wiring()
    print("PASS: trendline exit tests are green")


if __name__ == "__main__":
    main()
