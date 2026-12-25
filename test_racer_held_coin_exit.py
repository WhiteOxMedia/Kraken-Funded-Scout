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


def test_outside_held_coin_exits():
    # Goal: +2% high, low holds above -1.5% stop.
    row = _run_case("PENGUUSD", [_bar("PENGUUSD", 60, 1.025, 0.999, 1.02)],
                    "goal", "GOAL HIT")
    assert abs(row["exit"] - 1.02) < 1e-9, row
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
    row = _run_case("SOLUSD", [_bar("SOLUSD", 60, 1.025, 0.999, 1.02)],
                    "goal", "GOAL HIT")
    assert abs(row["exit"] - 1.02) < 1e-9, row
    row = _run_case("SOLUSD", [_bar("SOLUSD", 60, 1.001, 0.98, 0.99)],
                    "stop", "STOP HIT")
    assert abs(row["exit"] - 0.985) < 1e-9, row
    row = _run_case("SOLUSD", [
        _bar("SOLUSD", 60, 1.001, 0.999, 1.0),
        _bar("SOLUSD", 180 * 60, 1.001, 0.999, 1.0),
    ], "time", "HOLD LIMIT")
    assert abs(row["exit"] - 1.0) < 1e-9, row


def test_outside_held_coin_no_bar_logs_gap_and_stays_open():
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
                        ("PENGUUSD", T + 120, 1.0, 1.03, 0.999, 1.02, 10.0))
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
