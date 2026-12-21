"""Signal-bar fallback and catch-up tests for racer_live (Dec 16).

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_racer_signal_fallback.py

No phone push is sent. The ZEC Dec 15 case is read from the local 1m cache.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Isolate runtime stores so tests never touch live files.
_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="racer_fallback_test_")
_TD = Path(_TEST_RUNTIME.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_RACER_SUSPEND_FILE"] = str(_TD / "missing_suspend.json")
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

import racer_live as rl

DB = Path(r"C:\Users\birds\Workspace\kraken_scout\ohlcv_cache.db")
SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 0.2, "goal": 0.008, "stop": 0.05, "trail": None,
    "hold": 720, "partial": "half1", "ladder": "3step",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
TIER = {"start": 1000, "slot_usd": 1000, "slots": 1, "push_usd": 0.2,
        "depth_usd": 5000}


def _ts(h: int, m: int) -> int:
    return int(datetime(2026, 12, 15, h, m, tzinfo=timezone.utc).timestamp())


def _copy_zec_window(dst: Path, start: int, end: int, drop_ts: int | None = None,
                     zero_vol_ts: int | None = None):
    src = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con = sqlite3.connect(dst)
    con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                "high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    rows = src.execute(
        "SELECT pair, ts, open, high, low, close, volume FROM ohlcv1m "
        "WHERE pair='ZECUSD' AND ts>=? AND ts<=? ORDER BY ts",
        (start, end)).fetchall()
    for r in rows:
        if drop_ts is not None and int(r[1]) == int(drop_ts):
            continue
        if zero_vol_ts is not None and int(r[1]) == int(zero_vol_ts):
            r = (r[0], r[1], r[2], r[3], r[4], r[5], 0.0)
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)", r)
    con.commit()
    src.close()
    return con


def test_zec_case():
    # Actual ZEC Dec 15 thrust at 18:06 UTC (11:06 MST, inside the downtime).
    t0 = _ts(17, 35)
    t1 = _ts(18, 35)
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "zec.db"
        con = _copy_zec_window(db, t0, t1)
        bar = con.execute("SELECT ts, open, high, low, close, volume FROM ohlcv1m "
                          "WHERE pair='ZECUSD' AND ts=?", (_ts(18, 6),)).fetchone()
        sig = rl.signal_strength(con, "ZECUSD", int(bar[0]), bar, 24)
        assert sig and sig["strength"] >= 0.025, sig
        assert sig["used"] == "bar", sig
        print(f"PASS ZEC 18:06 actual bar: +{sig['strength']*100:.2f}% over 24m")

        # Zero-volume filler minute at 18:14: old filter dropped it (vol=0,
        # open==close). New filter uses the last known trade price (18:13).
        bar14 = con.execute("SELECT ts, open, high, low, close, volume FROM ohlcv1m "
                            "WHERE pair='ZECUSD' AND ts=?", (_ts(18, 14),)).fetchone()
        assert float(bar14[5]) == 0.0 and float(bar14[1]) == float(bar14[4])
        sig14 = rl.signal_strength(con, "ZECUSD", int(bar14[0]), bar14, 24)
        assert sig14 and sig14["strength"] >= 0.025 and sig14["used"] == "last_trade", sig14
        print(f"PASS ZEC 18:14 zero-volume filler: +{sig14['strength']*100:.2f}% "
              f"using last trade price {sig14['px']:.2f}")
        con.close()

        # Missing exact 24m bar (17:42): nearest earlier bar 17:41 must be used.
        db2 = Path(td) / "zec_missing_prev.db"
        con2 = _copy_zec_window(db2, t0, t1, drop_ts=_ts(17, 42))
        bar6 = con2.execute("SELECT ts, open, high, low, close, volume FROM ohlcv1m "
                            "WHERE pair='ZECUSD' AND ts=?", (_ts(18, 6),)).fetchone()
        assert rl._close_at(con2, "ZECUSD", _ts(17, 42)) is None
        sig6 = rl.signal_strength(con2, "ZECUSD", int(bar6[0]), bar6, 24)
        assert sig6 and sig6["strength"] >= 0.025, sig6
        assert sig6["prev_ts"] == _ts(17, 41), sig6
        print(f"PASS ZEC 18:06 missing exact 24m bar: nearest {sig6['prev_ts']} "
              f"gives +{sig6['strength']*100:.2f}%")
        con2.close()

        # Zero-volume signal bar at 18:07: old filter dropped it; new uses 18:06.
        db3 = Path(td) / "zec_zero_signal.db"
        con3 = _copy_zec_window(db3, t0, t1, zero_vol_ts=_ts(18, 7))
        bar7 = con3.execute("SELECT ts, open, high, low, close, volume FROM ohlcv1m "
                            "WHERE pair='ZECUSD' AND ts=?", (_ts(18, 7),)).fetchone()
        assert float(bar7[5]) == 0.0
        sig7 = rl.signal_strength(con3, "ZECUSD", int(bar7[0]), bar7, 24)
        assert sig7 and sig7["strength"] >= 0.025 and sig7["used"] == "last_trade", sig7
        print(f"PASS ZEC 18:07 zero-volume signal bar: +{sig7['strength']*100:.2f}% "
              f"using last trade price {sig7['px']:.2f}")
        con3.close()


def test_tape():
    """Run the old and new filters over the Dec 15 tape for every cached pair."""
    start = _ts(0, 0)
    end = _ts(23, 59)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    pairs = [r[0] for r in con.execute(
        "SELECT DISTINCT pair FROM ohlcv1m WHERE ts>=? AND ts<=? ORDER BY pair",
        (start, end)).fetchall()]
    old_n = new_n = 0
    new_only = []
    for pair in pairs:
        rows = con.execute(
            "SELECT ts, open, high, low, close, volume FROM ohlcv1m "
            "WHERE pair=? AND ts>=? AND ts<=? ORDER BY ts",
            (pair, start, end)).fetchall()
        for row in rows:
            ts, op, hi, lo, cl, vol = row
            old = False
            if cl > op and (vol or 0) > 0:
                prev = rl._close_at(con, pair, int(ts) - 24 * 60)
                if prev and prev > 0 and cl / prev - 1.0 >= 0.025:
                    old = True
            sig = rl.signal_strength(con, pair, int(ts), row, 24)
            new = bool(sig and sig["strength"] >= 0.025)
            old_n += int(old)
            new_n += int(new)
            if new and not old:
                new_only.append((pair, int(ts), sig["strength"], sig["used"]))
    con.close()
    assert new_n >= old_n, (old_n, new_n)
    assert new_only, "new filter found no signal the old filter dropped"
    zec = [x for x in new_only if x[0] == "ZECUSD" and x[1] == _ts(18, 14)]
    assert zec, "ZEC 18:14 zero-volume signal was not recovered on the tape"
    print(f"PASS tape Dec 15: {len(pairs)} pairs, old={old_n} new={new_n} "
          f"new-only={len(new_only)} (ZEC 18:14 recovered)")


def test_catchup():
    T = 1800000000
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        cfg_p = tdir / "racer_config.json"
        cfg = json.loads(Path("racer_config.json").read_text(encoding="utf-8"))
        cfg["active_setting"] = SETTING
        cfg["tiers"]["1k"] = TIER
        cfg_p.write_text(json.dumps(cfg), encoding="utf-8")
        db_p = tdir / "bars.db"
        con = sqlite3.connect(db_p)
        con.execute("CREATE TABLE ohlcv1m (pair text, ts integer, open real, "
                    "high real, low real, close real, volume real, "
                    "primary key (pair, ts))")
        # 24m-ago bar, missed signal bar (T-120), missed trigger bar (T-60),
        # and the current closed bar (T).
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T - 120 - 1440, 100.0, 100.0, 100.0, 100.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T - 120, 102.0, 103.0, 102.0, 103.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T - 60, 103.1, 104.0, 103.0, 104.0, 10.0))
        con.execute("INSERT INTO ohlcv1m VALUES (?,?,?,?,?,?,?)",
                    ("SOLUSD", T, 104.0, 104.2, 103.8, 104.1, 10.0))
        con.commit()
        con.close()

        st_p = tdir / "state.json"
        # Same rule, old cursor and an old pending signal: catch-up must log
        # MISSED SIGNAL (new signal on a past bar) and MISSED ENTRY (old
        # pending trigger on a past bar), and must not open a position.
        st0 = {"version": 1, "rule_hash": rl._setting_hash(SETTING),
               "plan_announced": True,
               "coin_cursor": {"SOLUSD": T - 180},
               "pending_signals": [{
                   "pair": "SOLUSD", "signal_ts": T - 120, "signal_px": 103.0,
                   "strength": 0.03, "trigger_px": 103.09,
                   "expires_ts": T + 600,
               }],
               "open": [], "push_queue": []}
        st_p.write_text(json.dumps(st0), encoding="utf-8")
        sent = []
        rl.scan_once(config_path=cfg_p, state_path=st_p, db_path=db_p,
                     now=T + 61, send_fn=lambda *a, **k: sent.append(a) or True)
        st = json.loads(st_p.read_text(encoding="utf-8"))
        assert not sent, sent
        assert not st["open"], st["open"]
        assert st["coin_cursor"]["SOLUSD"] == T, st["coin_cursor"]
        reasons = {m.get("reason") for m in st.get("missed_signals", [])}
        assert "too_old_catchup" in reasons, st.get("missed_signals")
        texts = " | ".join(m.get("text", "") for m in st.get("missed_signals", []))
        assert "MISSED SIGNAL" in texts and "too old to enter" in texts, texts
        assert "MISSED ENTRY" in texts, texts
        print("PASS catch-up: replayed missed bars, logged MISSED SIGNAL + "
              "MISSED ENTRY, took no past trade")

        # Rule switch: old rule hash differs; old cursor must be preserved
        # and missed bars replayed under the new rule (no past trade).
        st_p3 = tdir / "state_switch.json"
        st_switch = {"version": 1, "rule_hash": "old-rule",
                     "plan_announced": True,
                     "coin_cursor": {"SOLUSD": T - 180},
                     "pending_signals": [], "open": [], "push_queue": []}
        st_p3.write_text(json.dumps(st_switch), encoding="utf-8")
        sent.clear()
        rl.scan_once(config_path=cfg_p, state_path=st_p3, db_path=db_p,
                     now=T + 61, send_fn=lambda *a, **k: sent.append(a) or True)
        st3 = json.loads(st_p3.read_text(encoding="utf-8"))
        assert not sent and not st3["open"], (sent, st3["open"])
        assert st3["coin_cursor"]["SOLUSD"] == T, st3["coin_cursor"]
        assert any("MISSED SIGNAL" in m.get("text", "")
                   for m in st3.get("missed_signals", [])), st3.get("missed_signals")
        print("PASS catch-up: rule switch preserved cursor and replayed missed bars")

        # Restart with no state file: cursor checkpoint file must be used.
        st_p2 = tdir / "state2.json"
        cur_p = tdir / "racer_cursor.json"
        cur_p.write_text(json.dumps({"coin_cursor": {"SOLUSD": T - 180}}),
                         encoding="utf-8")
        sent.clear()
        rl.scan_once(config_path=cfg_p, state_path=st_p2, db_path=db_p,
                     now=T + 61, send_fn=lambda *a, **k: sent.append(a) or True)
        st2 = json.loads(st_p2.read_text(encoding="utf-8"))
        assert not sent and not st2["open"], (sent, st2["open"])
        assert any("MISSED SIGNAL" in m.get("text", "")
                   for m in st2.get("missed_signals", [])), st2.get("missed_signals")
        print("PASS catch-up: missing state file used cursor checkpoint and replayed")


def main():
    test_zec_case()
    test_tape()
    test_catchup()
    print("PASS: racer signal fallback and catch-up tests are green")


if __name__ == "__main__":
    main()
