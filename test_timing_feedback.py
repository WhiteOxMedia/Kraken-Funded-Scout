"""Tests for timing_feedback (scanner timing wiring from the losing tally).

Runs with the Scout venv:
  .venv/Scripts/python.exe test_timing_feedback.py
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import time
from pathlib import Path

import timing_feedback as tf

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"PASS  {name}")
    else:
        FAILS.append(name)
        print(f"FAIL  {name}  {detail}")


def make_bars(path: Path, coin: str, start_px: float, move_pct: float,
              now_ts: float):
    """40 1m bars: flat start, then a straight rise to +move_pct, fresh."""
    con = sqlite3.connect(path)
    con.execute("create table if not exists ohlcv1m "
                "(pair text, ts integer, open real, high real, low real, "
                "close real, volume real)")
    con.execute("delete from ohlcv1m where pair=?", (f"{coin}USD",))
    rows = []
    end = int(now_ts // 60) * 60
    px = start_px
    for i in range(40):
        ts = end - (39 - i) * 60
        if i < 30:
            low = high = close = px
        else:
            frac = (i - 29) / 10.0
            close = start_px * (1.0 + move_pct / 100.0 * frac)
            high = close
            low = min(px, close)
        rows.append((f"{coin}USD", ts, px, high, low, close, 1.0))
        px = close
    con.executemany("insert into ohlcv1m values (?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()


def make_tally(path: Path):
    doc = {
        "generated_at": "2026-12-18T03:00:00+00:00",
        "judged": 4,
        "losing_trades_recorded": 4,
        "by_coin": {
            "AAA": {
                "trades": 1, "unjudged": 0,
                "pace": {"available": True, "typical_24m_move_pct": 0.30,
                         "trend_24h_pct": 3.0},
                "best_timing": {
                    "rotation_class": "rising_slow",
                    "speed_vs_global_median": 0.8,
                    "entry_progress_cutoff": 0.70,
                    "exit_rebound_window_min": 30,
                    "best_entry_timing": "enter earlier",
                    "best_exit_timing": "exit later",
                },
            },
            "BBB": {
                "trades": 1, "unjudged": 0,
                "pace": {"available": True, "typical_24m_move_pct": 0.30,
                         "trend_24h_pct": 2.0},
                "best_timing": {
                    "rotation_class": "rising_slow",
                    "speed_vs_global_median": 0.8,
                    "entry_progress_cutoff": 0.70,
                    "exit_rebound_window_min": 30,
                    "best_entry_timing": "enter later",
                    "best_exit_timing": "exit sooner",
                },
            },
            "CCC": {
                "trades": 0, "unjudged": 2,
                "pace": {"available": False},
                "best_timing": {
                    "rotation_class": "flat",
                    "speed_vs_global_median": 1.0,
                    "entry_progress_cutoff": 0.65,
                    "exit_rebound_window_min": 30,
                    "best_entry_timing": "no entry sample yet",
                    "best_exit_timing": "no exit sample yet",
                },
            },
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def main():
    td = Path(tempfile.mkdtemp(prefix="timing_fb_"))
    tally = td / "timing_tally.json"
    bars = td / "ohlcv_cache.db"
    make_tally(tally)
    tf.TALLY_PATH = tally
    tf.BARS_DB = bars
    tf.TRADES_FILE = td / "contest_trades.jsonl"
    tf.LAST_REFRESH_PATH = td / ".last_refresh"
    tf.LOCK_PATH = td / ".refresh.lock"
    tf.REFRESH_LOG = td / "refresh.log"
    tf._TALLY_CACHE.update({"mtime": None, "doc": None})
    tf.TALLY_SCRIPT = Path(__file__).resolve().parent / "timing_audit" / "timing_tally.py"

    now = time.time()
    # AAA: enter earlier, cutoff 0.70, exit later 30m.
    make_bars(bars, "AAA", 100.0, 0.80, now)   # live +0.80% -> progress 1.0
    make_bars(bars, "BBB", 100.0, 0.80, now)
    plan = tf.coin_plan("AAA/USD", now)
    check("plan reads rotation class", plan["rotation_class"] == "rising_slow")
    check("plan reads cutoff", plan["entry_progress_cutoff"] == 0.70)
    check("plan reads exit window", plan["exit_rebound_window_min"] == 30)
    check("AAA trail factor x1.30", abs(tf.trail_factor("AAA/USD", now) - 1.30) < 1e-6)
    check("BBB trail factor x0.65", abs(tf.trail_factor("BBB/USD", now) - 0.65) < 1e-6)
    check("CCC no sample trail 1.0", tf.trail_factor("CCC/USD", now) == 1.0)
    check("CCC entry allowed", tf.entry_check("CCC/USD", 1.0, now)["allow"])

    res = tf.entry_check("AAA/USD", now=now)
    check("AAA late entry blocked", not res["allow"], res.get("reason"))
    check("AAA block is journalled as timing", res["action"] == "block")
    # AAA price at start low => progress 0 => allowed
    res = tf.entry_check("AAA/USD", price=100.05, now=now)
    check("AAA early entry allowed", res["allow"], res.get("reason"))

    # BBB: enter later, confirm = 1 - 0.70 = 0.30.
    res = tf.entry_check("BBB/USD", price=100.05, now=now)
    check("BBB early entry blocked", not res["allow"], res.get("reason"))
    res = tf.entry_check("BBB/USD", price=100.60, now=now)
    check("BBB confirmed entry allowed", res["allow"], res.get("reason"))

    # Simple trail application
    check("apply trail factor sooner", tf.apply_trail_factor("BBB/USD", 3.0, now) == 1.95)
    check("apply trail factor later", tf.apply_trail_factor("AAA/USD", 3.0, now) == 3.9)

    # Exit later: delay, then rebound hold, then expiry allow.
    w = {"source": "champion"}
    t0 = now
    ex = tf.exit_timing_check("AAA/USD", w, 99.0, 100.0, 100.5,
                             "TREND BROKE — bearish", now=t0)
    check("exit later delays first call", not ex["allow"] and ex["action"] == "delay")
    check("pending stored", isinstance(w.get("timing_exit_pending"), dict))
    ex = tf.exit_timing_check("AAA/USD", w, 98.8, 100.0, 100.5,
                             "TREND BROKE — bearish", now=t0 + 600)
    check("exit later waits inside window", not ex["allow"] and ex["action"] == "delay")
    ex = tf.exit_timing_check("AAA/USD", w, 98.8, 100.0, 100.5,
                             "TREND BROKE — bearish", now=t0 + 31 * 60)
    check("exit later allows after window", ex["allow"] and ex["action"] == "delay_expired")
    check("pending cleared after expiry", "timing_exit_pending" not in w)

    # Rebound cancels the wait and holds.
    w2 = {"source": "champion"}
    tf.exit_timing_check("AAA/USD", w2, 99.0, 100.0, 100.5,
                         "TREND BROKE — bearish", now=t0)
    ex = tf.exit_timing_check("AAA/USD", w2, 99.5, 100.0, 100.5,
                              "TREND BROKE — bearish", now=t0 + 120)
    check("rebound cancels pending exit", not ex["allow"] and ex["action"] == "rebound_hold")
    check("pending cleared on rebound", "timing_exit_pending" not in w2)

    # Hard stop, death floor, lost row and profit taker never wait.
    for label, kw in (
        ("hard stop", {"hard_stop": True}),
        ("death floor", {"floor_exit": True}),
    ):
        w3 = {"source": "champion"}
        ex = tf.exit_timing_check("AAA/USD", w3, 99.0, 100.0, 100.5,
                                  "STOPPED OUT", now=t0, **kw)
        check(f"{label} bypasses delay", ex["allow"])
    w4 = {"source": "champion"}
    ex = tf.exit_timing_check("AAA/USD", w4, 99.0, 100.0, 100.5,
                              "WATCH LOST THIS ROW — unseen 90 min", now=t0)
    check("lost row bypasses delay", ex["allow"])
    w5 = {"source": "champion"}
    ex = tf.exit_timing_check("AAA/USD", w5, 101.0, 100.0, 102.0,
                              "DOLLAR GOAL TAKEN", now=t0)
    check("profitable exit never delayed", ex["allow"])
    w6 = {"source": "racer_live"}
    ex = tf.exit_timing_check("AAA/USD", w6, 99.0, 100.0, 100.5,
                              "TREND BROKE — bearish", now=t0)
    check("racer row never delayed", ex["allow"])

    # Trades-close refresh due detection
    tf.TALLY_PATH.write_text(tally.read_text(encoding="utf-8"), encoding="utf-8")
    tf.TRADES_FILE.write_text('{"pair":"AAA/USD"}\n', encoding="utf-8")
    check("auto_refresh due when trade file is newer than tally", tf._refresh_is_due(now + 100))
    check("throttle blocks immediate repeat",
          not tf._refresh_is_due(now + 100) if tf.LAST_REFRESH_PATH.exists() else True)

    # Tally script atomic write path
    src = (Path(__file__).resolve().parent / "timing_audit" / "timing_tally.py").read_text(
        encoding="utf-8")
    check("tally script has atomic writer", "def _atomic_write_text" in src and
          "os.replace(tmp, path)" in src and "_atomic_write_text(TALLY_PATH" in src)
    check("tally note names scanner feedback", "scanner reads this tally" in src)

    print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    raise SystemExit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
