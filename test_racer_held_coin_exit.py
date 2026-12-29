"""Focused tests for racer exits on held coins outside the 13-coin entry list.

Run with:
    C:/Python314/python.exe -X utf8 test_racer_held_coin_exit.py
No live files, database rows, watch rows or pushes are touched.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="racer_held_exit_test_")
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
(_TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "contest_id": "test-contest",
}), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")

import racer_live as rl
import sqlite3

SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.1, "goal": 0.02, "stop": 0.015, "trail": None,
    "hold": 180, "partial": "none", "ladder": "none",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
TIER = {"start": 1000, "slot_usd": 1000, "slots": 1, "push_usd": 0.1,
        "depth_usd": 5000}
T = 1800000000  # minute aligned


def _reset_contest() -> None:
    """Fresh $1,000 contest + clean watch per case (no loss carry-over)."""
    (_TD / "contest_account.json").write_text(json.dumps({
        "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
        "contest_id": "test-contest",
    }), encoding="utf-8")
    (_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
    (_TD / "contest_watch.json").write_text("{}", encoding="utf-8")


def _cfg(d: Path) -> Path:
    cfg = json.loads((Path(__file__).parent / "racer_config.json").read_text(encoding="utf-8"))
    cfg["active_setting"] = SETTING
    cfg["tiers"]["1k"] = TIER
    p = d / "racer_config.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def _state(pair: str) -> dict:
    return {
        "version": 1,
        "rule_hash": rl._setting_hash(SETTING),
        "plan_announced": True,
        "coin_cursor": {c: T for c in rl.COINS},
        "pending_signals": [],
        "open": [{
            "pair": pair,
            "coin": pair[:-3],
            "entry_ts": T,
            "entry_price": 1.0,
            "notional": 1000.0,
            "risk_usd": 49.82,
            "balance_at_entry": 1000.0,
            "remaining_frac": 1.0,
            "steps_done": [],
            "exit_legs": [],
            "trade_id": f"BUY:{pair[:-3]}-{T}",
            "plan": rl.plan_steps(SETTING),
            "setting": dict(SETTING),
            "opened_at": rl._now_iso(T),
            "buy_push_queued": True,
            "tier_key": "1k",
            "slot_usd": 1000.0,
            "last_bar_ts": T - 60,
            "last_px": 1.0,
            "contest_entry_recorded": True,
        }],
        "push_queue": [],
        "missed_signals": [],
    }


def _run_case(pair: str, bars: list[tuple], cause: str, sent_needle: str):
    _reset_contest()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        cfg_p = _cfg(d)
        st_p = d / "state.json"
        st_p.write_text(json.dumps(_state(pair)), encoding="utf-8")
        db_p = d / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        for pair_b, ts, o, h, l, c in bars:
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        (pair_b, ts, o, h, l, c, 10.0))
        con.commit()
        sent = []

        def fake_send(text, prio, attempt, **kw):
            sent.append(text)
            return True

        old_champ = rl._load_champion
        rl._load_champion = lambda now=None: None
        try:
            ts_last = max(b[1] for b in bars)
            st = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                              now=ts_last + 61, send_fn=fake_send)
            assert not st["open"], st
            assert not any(p.get("pair") == pair for p in st.get("pending_signals") or []), st
            rows = [json.loads(x) for x in
                    (d / "contest_trades.jsonl").read_text(encoding="utf-8").splitlines()
                    if x.strip()] if (d / "contest_trades.jsonl").exists() else []
            # The shared test trades file lives in _TD; read the last row there.
            td_rows = [json.loads(x) for x in
                       (_TD / "contest_trades.jsonl").read_text(encoding="utf-8").splitlines()
                       if x.strip()]
            assert td_rows, "no contest close row written"
            row = td_rows[-1]
            assert row["pair"] in (pair, pair[:-3] + "/USD"), row
            assert row["closed_by"] == f"racer_{cause}", row
            assert any(sent_needle in t for t in sent), (sent_needle, sent)
            print(f"PASS {pair}: {cause} checked and closed with cause {row['closed_by']}")
            return row
        finally:
            rl._load_champion = old_champ
            con.close()


def _bar(pair: str, dt: int, hi: float, lo: float, close: float, open_: float = 1.0):
    return (pair, T + dt, open_, hi, lo, close)


def _run_goal_stay_close(pair: str):
    """Goal bar -> stay_close hold push, no sell, book open; then a stop bar
    still exits the held trade and closes the contest book."""
    _reset_contest()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        cfg_p = _cfg(d)
        st_p = d / "state.json"
        st_p.write_text(json.dumps(_state(pair)), encoding="utf-8")
        db_p = d / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    (pair, T + 60, 1.0, 1.025, 0.999, 1.02, 10.0))
        con.commit()
        sent = []

        def fake_send(text, prio, attempt, **kw):
            sent.append(text)
            return True

        old_champ = rl._load_champion
        rl._load_champion = lambda now=None: None
        # Real entries open the racer's watch row at entry; seed it here.
        import background_scanner as _bs
        _bs.racer_watch_open(pair, 1.0, 1000.0, 2.0, 180,
                             f"BUY:{pair[:-3]}-{T}",
                             why="TEST racer paper entry", added=rl._now_iso(T))
        trades_p = _TD / "contest_trades.jsonl"
        try:
            closes_before = len([x for x in trades_p.read_text(encoding="utf-8")
                                 .splitlines() if x.strip()]) \
                if trades_p.exists() else 0
            st = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                              now=T + 60 + 61, send_fn=fake_send)
            assert len(st["open"]) == 1, st
            pos = st["open"][0]
            assert pos.get("stay_close") is True, pos
            assert abs(float(pos.get("remaining_frac") or 0.0) - 1.0) < 1e-9, pos
            assert not pos.get("exit_legs"), pos
            assert not pos.get("steps_done"), pos
            hold = [x for x in sent if "GOAL HIT (Stay Close)" in x]
            assert len(hold) == 1, sent
            htxt = hold[0]
            assert f"GOAL HIT (Stay Close) — {pair[:-3]} +2.5%" in htxt, htxt
            assert "(+2.0% goal reached)" in htxt, htxt
            assert "Scout holds" in htxt and "Stop stays live" in htxt, htxt
            assert "the trend sends \"Get Out Now\" when it turns" in htxt, htxt
            assert "SELL " not in htxt.upper(), htxt
            assert not any("SELL " in x.upper() for x in sent), sent
            # The contest book stays open: no close row yet, balance untouched.
            td_rows = [json.loads(x) for x in
                       trades_p.read_text(encoding="utf-8").splitlines()
                       if x.strip()] if trades_p.exists() else []
            assert len(td_rows) == closes_before, td_rows
            acc = json.loads((_TD / "contest_account.json").read_text(encoding="utf-8"))
            assert not (acc.get("racer_open_trades") or {}), acc
            # One watcher row stays on the coin, marked stay_close (no gap).
            watch = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            wrow = watch.get(pair[:-3] + "/USD") or watch.get(pair)
            assert isinstance(wrow, dict) and wrow.get("stay_close") is True, watch
            assert wrow.get("source") == "racer", wrow
            # Stop stays live during the stay-close hold.
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        (pair, T + 120, 1.0, 1.001, 0.98, 0.99, 10.0))
            con.commit()
            sent.clear()
            st2 = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                               now=T + 120 + 61, send_fn=fake_send)
            assert not st2["open"], st2
            assert any("SELL " in x.upper() and "STOP HIT" in x for x in sent), sent
            td_rows2 = [json.loads(x) for x in
                        trades_p.read_text(encoding="utf-8").splitlines()
                        if x.strip()]
            assert len(td_rows2) == closes_before + 1, td_rows2
            row = td_rows2[-1]
            assert row["closed_by"] == "racer_stop", row
            # Rule 3 (on by default): the goal bar high 1.025 reached +2.5%,
            # moving the stop to entry + 0.34% = 1.0034; the still-instant stop
            # exits there instead of the old 1.5% stop.
            assert abs(row["exit"] - 1.0034) < 1e-9, row
            watch2 = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            assert watch2.get(pair[:-3] + "/USD") is None, watch2
            print(f"PASS {pair}: goal hit -> stay_close hold push, no sell, book open; "
                  f"stop still exits and closes the book")
            return row
        finally:
            rl._load_champion = old_champ
            con.close()


def _run_goal_trend_exit(pair: str):
    """Goal bar -> stay-close hold; next bar the shared scanner trend-turn
    rule fires -> racer sells GET OUT NOW and closes the contest book.
    Runs for PENGU (outside the old 13-coin list) and a listed coin."""
    _reset_contest()
    import types
    import strategy as _strategy

    class FakeTrendEx:
        def __init__(self):
            self.calls = []

        def fetch_ohlcv(self, pair_arg, timeframe="1h", limit=200):
            self.calls.append((pair_arg, timeframe, limit))
            base = 1.0
            rows = []
            for i in range(60):
                op = base
                cl = base * 0.999
                rows.append([i * 3_600_000, op, op * 1.001, cl * 0.999,
                             cl, 1000.0])
                base = cl
            return rows

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        cfg_p = _cfg(d)
        st_p = d / "state.json"
        st_p.write_text(json.dumps(_state(pair)), encoding="utf-8")
        db_p = d / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    (pair, T + 60, 1.0, 1.025, 0.999, 1.02, 10.0))
        con.commit()
        sent = []

        def fake_send(text, prio, attempt, **kw):
            sent.append(text)
            return True

        old_champ = rl._load_champion
        old_eval = _strategy.evaluate_strategy
        rl._load_champion = lambda now=None: None
        _strategy.evaluate_strategy = lambda df, cfg: types.SimpleNamespace(
            action="sell", confidence=80, reasons=["test bearish"])
        import background_scanner as _bs
        _bs.racer_watch_open(pair, 1.0, 1000.0, 2.0, 180,
                             f"BUY:{pair[:-3]}-{T}",
                             why="TEST racer paper entry", added=rl._now_iso(T))
        trades_p = _TD / "contest_trades.jsonl"
        # Fresh push-sent file: the earlier case used the same trade id.
        (_TD / "push_sent.json").unlink(missing_ok=True)
        fx = FakeTrendEx()
        try:
            closes_before = len([x for x in trades_p.read_text(encoding="utf-8")
                                 .splitlines() if x.strip()]) \
                if trades_p.exists() else 0
            st = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                              now=T + 60 + 61, send_fn=fake_send,
                              trend_exchange=fx)
            assert len(st["open"]) == 1 and st["open"][0].get("stay_close") is True, st
            hold = [x for x in sent if "GOAL HIT (Stay Close)" in x]
            assert len(hold) == 1, sent
            assert "the trend sends \"Get Out Now\" when it turns" in hold[0], hold[0]
            assert not any("SELL " in x.upper() for x in sent), sent
            assert not fx.calls, fx.calls   # no trend sell on the goal bar
            # Watcher stays on the coin through the hold (same row, no gap).
            watch = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            wkey = pair[:-3] + "/USD"
            wrow = watch.get(wkey)
            assert isinstance(wrow, dict) and wrow.get("stay_close") is True, watch
            assert wrow.get("source") == "racer", wrow
            assert wrow.get("racer_trade_id") == f"BUY:{pair[:-3]}-{T}", wrow
            # Next bar: no stop hit, trend turns -> FIRST confirming pass only.
            # The trade stays open and the first-pass stamp is persisted on
            # the position in racer_live_state.json (restart-safe).
            # Low stays above the rule-3 break-even stop (1.0034) so this
            # bar is the first trend-confirming pass, not a stop exit.
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        (pair, T + 120, 1.0, 1.021, 1.004, 1.005, 10.0))
            con.commit()
            sent.clear()
            st2 = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                               now=T + 120 + 61, send_fn=fake_send,
                               trend_exchange=fx)
            assert len(st2["open"]) == 1, st2
            pos2 = st2["open"][0]
            assert pos2.get("trend_confirm_count") == 1, pos2
            assert pos2.get("trend_confirm_first_ts"), pos2
            assert not any("GET OUT NOW" in x.upper() for x in sent), sent
            assert fx.calls == [(pair[:-3] + "/USD", "1h", 200)], fx.calls
            saved = json.loads(st_p.read_text(encoding="utf-8"))
            assert saved["open"][0].get("trend_confirm_count") == 1, saved
            assert saved["open"][0].get("trend_confirm_first_ts"), saved
            td_before = [json.loads(x) for x in
                         trades_p.read_text(encoding="utf-8").splitlines()
                         if x.strip()]
            assert len(td_before) == closes_before, td_before
            # Simulated restart/next scan pass (~60s later): trend still broken
            # -> second consecutive confirming pass fires GET OUT and closes.
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        (pair, T + 180, 1.0, 1.021, 1.004, 1.004, 10.0))
            con.commit()
            sent.clear()
            st3 = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                               now=T + 180 + 61, send_fn=fake_send,
                               trend_exchange=fx)
            assert not st3["open"], st3
            assert fx.calls == [(pair[:-3] + "/USD", "1h", 200)] * 2, fx.calls
            trend_pushes = [x for x in sent if "GET OUT NOW" in x.upper()]
            assert len(trend_pushes) == 1, sent
            ttxt = trend_pushes[0]
            assert f"GET OUT NOW — SELL {pair[:-3]}: TREND BROKE" in ttxt, ttxt
            assert "TREND BROKE — 80% bearish, past the 50% bar" in ttxt, ttxt
            assert "Sell 100% of what is left = $1,000.00" in ttxt, ttxt
            td_rows = [json.loads(x) for x in
                       trades_p.read_text(encoding="utf-8").splitlines()
                       if x.strip()]
            assert len(td_rows) == closes_before + 1, td_rows
            row = td_rows[-1]
            assert row["closed_by"] == "racer_trend", row
            assert abs(row["exit"] - 1.004) < 1e-9, row
            watch2 = json.loads((_TD / "contest_watch.json").read_text(encoding="utf-8"))
            assert watch2.get(wkey) is None, watch2
            # A further scan after the close must not double-fire any push.
            sent.clear()
            st4 = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                               now=T + 240 + 61, send_fn=fake_send,
                               trend_exchange=fx)
            assert not st4["open"], st4
            assert not any("GET OUT NOW" in x.upper() or "SELL " in x.upper()
                           for x in sent), sent
            td_after = [json.loads(x) for x in
                        trades_p.read_text(encoding="utf-8").splitlines()
                        if x.strip()]
            assert len(td_after) == closes_before + 1, td_after
            print(f"PASS {pair}: goal hit -> stay_close hold (watcher kept, no gap); "
                  f"2-check trend turn (first pass persisted, second fires) "
                  f"-> GET OUT NOW sell via shared scanner rule, no double-fire")
            return row
        finally:
            rl._load_champion = old_champ
            _strategy.evaluate_strategy = old_eval
            con.close()


def test_outside_held_coin_exits():
    # Goal hit: stay-close hold, no sell; stop still exits.
    _run_goal_stay_close("PENGUUSD")
    _run_goal_trend_exit("PENGUUSD")
    # Stop: low breaks -1.5%, high below goal.
    row = _run_case("PENGUUSD", [_bar("PENGUUSD", 60, 1.001, 0.98, 0.99)],
                    "stop", "STOP HIT")
    assert abs(row["exit"] - 0.985) < 1e-9, row
    # Hold: neutral bars, then bar at +180 minutes exits at close.
    row = _run_case("PENGUUSD", [
        _bar("PENGUUSD", 60, 1.001, 0.999, 1.0),
        _bar("PENGUUSD", 180 * 60, 1.001, 0.999, 1.0),
    ], "time", "HOLD LIMIT")
    assert abs(row["exit"] - 1.0) < 1e-9, row


def test_inside_13_coin_unchanged():
    _run_goal_stay_close("SOLUSD")
    _run_goal_trend_exit("SOLUSD")
    row = _run_case("SOLUSD", [_bar("SOLUSD", 60, 1.001, 0.98, 0.99)],
                    "stop", "STOP HIT")
    assert abs(row["exit"] - 0.985) < 1e-9, row
    row = _run_case("SOLUSD", [
        _bar("SOLUSD", 60, 1.001, 0.999, 1.0),
        _bar("SOLUSD", 180 * 60, 1.001, 0.999, 1.0),
    ], "time", "HOLD LIMIT")
    assert abs(row["exit"] - 1.0) < 1e-9, row


def test_outside_held_coin_no_bar_logs_gap_and_stays_open():
    _reset_contest()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        cfg_p = _cfg(d)
        st_p = d / "state.json"
        st_p.write_text(json.dumps(_state("PENGUUSD")), encoding="utf-8")
        db_p = d / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        # Other coins have a bar, PENGU does not: the exit tick must log a gap.
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T + 60, 1.0, 1.001, 0.999, 1.0, 10.0))
        con.commit()
        logs = []

        class Cap(logging.Handler):
            def emit(self, rec):
                logs.append(rec.getMessage())

        h = Cap()
        rl.logger.addHandler(h)
        old_champ = rl._load_champion
        rl._load_champion = lambda now=None: None
        try:
            st = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                              now=T + 121, send_fn=lambda *a, **k: True)
            assert len(st["open"]) == 1 and st["open"][0]["pair"] == "PENGUUSD", st
            gaps = st.get("data_gaps") or []
            assert any(g.get("pair") == "PENGUUSD" for g in gaps), gaps
            assert any("DATA GAP" in x and "PENGUUSD" in x for x in logs), logs
            # Keep trying: a later bar now closes the same open trade.
            con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                        ("PENGUUSD", T + 120, 1.0, 1.001, 0.98, 0.99, 10.0))
            con.commit()
            st2 = rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                               now=T + 181, send_fn=lambda *a, **k: True)
            assert not st2["open"], st2
            print("PASS PENGUUSD no bar: DATA GAP logged, stayed open, later bar closed it")
        finally:
            rl.logger.removeHandler(h)
            rl._load_champion = old_champ
            con.close()


if __name__ == "__main__":
    test_outside_held_coin_exits()
    test_inside_13_coin_unchanged()
    test_outside_held_coin_no_bar_logs_gap_and_stays_open()
    print("PASS: racer held-coin exit tests are green")
