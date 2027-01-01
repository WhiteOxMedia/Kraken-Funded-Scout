"""Tests for the live Quick Check LED readers (Jan 1, 2027).

Missing source files must give a clear UNKNOWN result, never a stale
value from the last scan or a fallback default.

Run: python -X utf8 test_qc_leds_live_20270101.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not ok else ""))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


def main():
    import qc_leds as q

    tmp = tempfile.TemporaryDirectory(prefix="qc_leds_live_test_")
    td = Path(tmp.name)

    # ── missing files -> unknown, never an old/default value ────────────
    missing_lock = td / "rotation_lockout.json"
    rot = q.read_rotation("BTC", lock_path=missing_lock,
                          gate_fn=lambda *a, **k: (True, "", False, 0.0))
    check("missing rotation_lockout.json gives ROTATION UNKNOWN",
          rot["known"] is False and rot["unknown"] is True
          and "missing" in rot["reason"] and rot["allowed"] is False, rot)

    missing_db = td / "ohlcv_cache.db"
    called = {"n": 0}

    def _ctx(_pair):
        called["n"] += 1
        return {"shape": "trend", "detail": "old value"}

    yest = q.read_yesterday("BTC/USD", db_path=missing_db, ctx_fn=_ctx)
    check("missing ohlcv_cache.db gives YESTERDAY UNKNOWN (no stale ctx)",
          yest["known"] is False and yest["context"] is None
          and "missing" in yest["reason"] and called["n"] == 0, yest)

    missing_flips = td / "tide_bar_flips.json"
    tb = q.read_tidebar("RISING", flips_path=missing_flips)
    check("missing tide_bar_flips.json gives TIDE BAR UNKNOWN",
          tb["known"] is False and "missing" in tb["reason"]
          and tb["flipped"] is False, tb)

    # ── present sources read live values ────────────────────────────────
    missing_db.write_text("", encoding="utf-8")
    yest_ok = q.read_yesterday("BTC/USD", db_path=missing_db, ctx_fn=_ctx)
    check("present yesterday source reads live context",
          yest_ok["known"] is True and yest_ok["context"]["shape"] == "trend"
          and called["n"] == 1, yest_ok)

    missing_lock.write_text("{}", encoding="utf-8")
    rot_ok = q.read_rotation(
        "BTC", lock_path=missing_lock,
        gate_fn=lambda a, confirm_window_min=0: (True, "re-entry", True, 0.0))
    check("present rotation source reads live gate result",
          rot_ok["known"] is True and rot_ok["allowed"] is True
          and rot_ok["reentry"] is True and rot_ok["reason"] == "re-entry",
          rot_ok)

    missing_flips.write_text(json.dumps(
        {"RISING": {"flipped": True}, "OUT": {"flipped": False}}),
        encoding="utf-8")
    tb_ok = q.read_tidebar("RISING", flips_path=missing_flips)
    check("present tide-bar source reads live flip state",
          tb_ok["known"] is True and tb_ok["flipped"] is True, tb_ok)
    tb_missing_state = q.read_tidebar("FLAT", flips_path=missing_flips)
    check("tide-bar state absent is a refusal, not a stale flip",
          tb_missing_state["known"] is False
          and tb_missing_state["flipped"] is False, tb_missing_state)

    # ── tide / candles / book / trend unknown paths ─────────────────────
    tide_old = q.read_tide(lambda: {"fresh": False, "state": "RISING",
                                    "reason": "collector behind"})
    check("stale tide gives TIDE UNKNOWN, not the old RISING state",
          tide_old["known"] is False and tide_old["state"] is None
          and "collector behind" in tide_old["reason"], tide_old)
    tide_live = q.read_tide(lambda: {"fresh": True, "state": "FLAT",
                                     "pct": 55.0, "age_min": 3.0})
    check("fresh tide reads live state",
          tide_live["known"] is True and tide_live["state"] == "FLAT",
          tide_live)

    trend_missing = q.read_trend(None, SimpleNamespace(), 100.0)
    check("missing candles gives TREND UNKNOWN, not UP",
          trend_missing["known"] is False and trend_missing["trend"] is None,
          trend_missing)

    book_bad = q.read_carry("BTC/USD", 1000.0,
                            book_fn=lambda: {"ok": False,
                                             "reason": "book unavailable"})
    check("unreadable book gives BOOK CARRY UNKNOWN",
          book_bad["known"] is False and book_bad["carry_usd"] is None
          and "book unavailable" in book_bad["reason"], book_bad)
    book_ok = q.read_carry(
        "BTC/USD", 1000.0,
        book_fn=lambda: {"ok": True, "book": {"ask_tob": 5000.0}})
    check("readable book gives live carry ($1000 = 20% of ask depth)",
          book_ok["known"] is True and book_ok["carry_usd"] == 1000.0,
          book_ok)

    goal_missing = q.read_goal(SimpleNamespace(), "BTC/USD",
                               goal_fn=lambda *a: (_ for _ in ()).throw(
                                   RuntimeError("no engine")))
    check("goal read failure gives GOAL UNKNOWN",
          goal_missing["known"] is False and goal_missing["goal_pct"] is None,
          goal_missing)
    move_missing = q.read_raw_move(
        "BTC/USD", move_fn=lambda *a: (_ for _ in ()).throw(
            RuntimeError("no engine")))
    check("engine expected-move failure gives ENGINE UNKNOWN",
          move_missing["known"] is False and move_missing["raw_move"] is None,
          move_missing)

    # ── one missing source only marks its own LED unknown ───────────────
    class _FakeKraken:
        exchange = object()

    class _FakeCfg:
        challenge_balance = 1000.0
        ema_short = 9
        ema_long = 21

    live = q.live_state(
        _FakeKraken(), "BTC/USD", _FakeCfg(), "BTC",
        tide_fn=lambda: {"fresh": True, "state": "RISING", "pct": 70.0,
                         "age_min": 2.0},
        rotation_path=td / "no_rotation_here.json",
        rotation_fn=lambda *a, **k: (True, "", False, 0.0),
        yesterday_path=td / "no_db_here.db",
        yesterday_fn=_ctx,
        tidebar_path=missing_flips,
        goal_fn=lambda *a: 1.5,
        raw_move_fn=lambda *a: 2.0,
        book_fn=lambda: {"ok": True, "book": {"ask_tob": 5000.0}},
        fetch_df_fn=lambda *a: (_ for _ in ()).throw(
            RuntimeError("candles missing")),
        lone_wolf_fn=lambda *a: (0, ""))
    check("live refresh isolates a missing source per LED",
          live["tide"]["known"] is True and live["rotation"]["known"] is False
          and live["yesterday"]["known"] is False
          and live["candles"]["known"] is False
          and live["trend"]["known"] is False
          and live["chase"]["known"] is False
          and live["tidebar"]["known"] is True
          and live["goal"]["known"] is True
          and live["carry"]["known"] is True, live)

    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    tmp.cleanup()
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
