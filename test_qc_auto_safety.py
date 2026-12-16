"""Tests for the two QC auto safety fixes (Dec 16).

1. app.py pace read: a failed read keeps the last good pace, marks it
   stale, logs one line, and skips auto decisions when no last good exists.
2. worth_ladder.qc_decide: two concurrent calls for the same candidate
   decide exactly once (one apply or one drop, never both).

Run: python -X utf8 test_qc_auto_safety.py
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
import types
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  [{detail}]" if detail and not ok else ""))


class Capture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def test_pace_read():
    import app as app_mod
    from datetime import datetime, timedelta

    tmp = Path(tempfile.mkdtemp(prefix="qc_pace_test_"))
    cache = tmp / "last_good_pace.json"
    cap = Capture()
    old_level = app_mod.logger.level
    app_mod.logger.setLevel(logging.WARNING)
    app_mod.logger.addHandler(cap)
    state_a = {"contest_id": "contest-A", "contest_size": 10000.0,
               "tier": 10000}
    state_b = {"contest_id": "contest-A", "contest_size": 5000.0,
               "tier": 5000}

    def _ca(state, pace=None, fail=None):
        def _load():
            return dict(state)

        def _pace(st):
            if fail:
                raise RuntimeError(fail)
            return pace
        return types.SimpleNamespace(load_state=_load, daily_pace_usd=_pace)

    try:
        first = app_mod._qc_read_daily_pace(
            ca_mod=_ca(state_a, pace=171.43), cache_path=cache)
        saved = json.loads(cache.read_text(encoding="utf-8"))
        check("PACE 1 good read returns the pace and saves last good + identity",
              first.get("pace") == 171.43 and first.get("stale") is False
              and first.get("available") is True
              and saved.get("last_good_pace") == 171.43
              and saved.get("stale") is False
              and saved.get("contest", {}).get("contest_size") == 10000.0,
              (first, saved))

        fail_same = _ca(state_a, fail="contest state unreadable")
        cap.lines.clear()
        second = app_mod._qc_read_daily_pace(ca_mod=fail_same, cache_path=cache)
        stale_saved = json.loads(cache.read_text(encoding="utf-8"))
        warn_lines = [x for x in cap.lines if "QC AUTO PACE STALE" in x]
        check("PACE 2 fresh same-contest failure keeps last good pace and marks it stale",
              second.get("pace") == 171.43 and second.get("stale") is True
              and second.get("available") is True
              and "contest state unreadable" in second.get("reason", "")
              and stale_saved.get("last_good_pace") == 171.43
              and stale_saved.get("stale") is True,
              (second, stale_saved))
        check("PACE 3 failed read logs exactly one stale line naming the last good pace",
              len(warn_lines) == 1
              and "using last good pace $171.43/day" in warn_lines[0],
              cap.lines)

        fresh_cache = tmp / "no_last_good.json"
        cap.lines.clear()
        third = app_mod._qc_read_daily_pace(ca_mod=fail_same,
                                           cache_path=fresh_cache)
        warn_lines = [x for x in cap.lines if "QC AUTO PACE STALE" in x]
        check("PACE 4 failed read with no last good skips decisions instead of using 0",
              third.get("pace") is None and third.get("stale") is True
              and third.get("available") is False
              and len(warn_lines) == 1
              and "auto decisions skipped" in warn_lines[0],
              (third, cap.lines))

        old_ts = (datetime.now().astimezone()
                  - timedelta(minutes=30)).isoformat()
        cache.write_text(json.dumps({
            "last_good_pace": 171.43, "last_good_ts": old_ts,
            "contest": {"contest_id": "contest-A",
                        "contest_size": 10000.0, "tier": 10000},
            "stale": False, "stale_reason": ""}), encoding="utf-8")
        cap.lines.clear()
        aged = app_mod._qc_read_daily_pace(ca_mod=fail_same,
                                           cache_path=cache)
        warn_lines = [x for x in cap.lines if "QC AUTO PACE STALE" in x]
        check("PACE 5 a 30-minute-old pace is refused and logged",
              aged.get("pace") is None and aged.get("stale") is True
              and aged.get("available") is False
              and len(warn_lines) == 1
              and "refused" in warn_lines[0]
              and "30.0 min" in warn_lines[0]
              and "limit 15 min" in warn_lines[0]
              and "auto decisions skipped" in warn_lines[0]
              and "using last good pace" not in warn_lines[0],
              (aged, cap.lines))

        cache.write_text(json.dumps({
            "last_good_pace": 171.43,
            "last_good_ts": datetime.now().astimezone().isoformat(),
            "contest": {"contest_id": "contest-A",
                        "contest_size": 10000.0, "tier": 10000},
            "stale": False, "stale_reason": ""}), encoding="utf-8")
        cap.lines.clear()
        other = app_mod._qc_read_daily_pace(
            ca_mod=_ca(state_b, fail="contest state unreadable"),
            cache_path=cache)
        warn_lines = [x for x in cap.lines if "QC AUTO PACE STALE" in x]
        check("PACE 6 a pace saved for a different contest size is refused and logged",
              other.get("pace") is None and other.get("stale") is True
              and other.get("available") is False
              and len(warn_lines) == 1
              and "refused" in warn_lines[0]
              and "contest identity changed" in warn_lines[0]
              and "cached contest_size=10000.0" in warn_lines[0]
              and "current contest_size=5000.0" in warn_lines[0]
              and "auto decisions skipped" in warn_lines[0]
              and "using last good pace" not in warn_lines[0],
              (other, cap.lines))

        src = (BASE / "app.py").read_text(encoding="utf-8")
        start = src.find("def _worth_ladder_qc_controls")
        end = src.find("\ndef ", start + 1)
        body = src[start:(end if end > -1 else None)]
        check("PACE 7 app uses the safe pace helper and never falls back to 0.0",
              "_qc_read_daily_pace()" in body
              and "daily_pace=0" not in body
              and "_pace = 0.0" not in body
              and "if _pace is not None:" in body
              and "STALE" in body,
              body[:400])
    finally:
        app_mod.logger.removeHandler(cap)
        app_mod.logger.setLevel(old_level)


def test_concurrent_decisions():
    import worth_ladder as wl

    tmp = Path(tempfile.mkdtemp(prefix="qc_atomic_test_"))
    saved = (wl.EVIDENCE_DIR, wl.LEDGER_FILE, wl.CONSOLE_STATE,
             os.environ.get("WORTH_LADDER_ENABLED"),
             os.environ.get("WORTH_LADDER_ARMED_CELL"))
    wl.EVIDENCE_DIR = tmp / "evidence"
    wl.LEDGER_FILE = wl.EVIDENCE_DIR / "worth_ladder_ledger.jsonl"
    wl.CONSOLE_STATE = tmp / "console_state.json"
    cell = tmp / "armed_cell.json"
    cell.write_text(json.dumps({"tier": 10000, "worth_floor_frac": 0.25}),
                    encoding="utf-8")
    os.environ["WORTH_LADDER_ENABLED"] = "1"
    os.environ["WORTH_LADDER_ARMED_CELL"] = str(cell)
    watch = [{"pair": "A/USD", "entry": 1.0, "size": 5000.0,
              "goal_pct": 2.0},
             {"pair": "B/USD", "entry": 1.0, "size": 5000.0,
              "goal_pct": 2.0}]
    try:
        # Confirm race: two concurrent confirmed calls -> one apply.
        pay = wl.propose_from_rotation(
            rotation_id="2026-12-16-atomic-confirm", score=80.0,
            realized_usd=40.0, total_left_usd=0.0, current_floor=0.25)
        barrier = threading.Barrier(2)
        successes, errors = [], []

        def _confirm():
            barrier.wait()
            try:
                successes.append(wl.qc_decide(
                    pay, operator="rerun", decision="confirmed",
                    watch_rows=watch, daily_pace=240.0))
            except Exception as exc:
                errors.append(str(exc))

        threads = [threading.Thread(target=_confirm) for _ in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        qc_rows = [r for r in wl._ledger_rows(kind="qc_decision")
                   if r.get("rotation_id") == pay["rotation_id"]]
        apply_rows = [r for r in wl._ledger_rows(kind="apply")
                      if r.get("rotation_id") == pay["rotation_id"]]
        floor = wl.current_floor_frac()
        check("ATOMIC 1 two concurrent confirms apply exactly once",
              len(successes) == 1 and successes[0].get("applied") is True
              and len(errors) == 1 and "already decided" in errors[0]
              and len(qc_rows) == 1 and len(apply_rows) == 1
              and abs(floor - 0.275) < 1e-9,
              (successes, errors, qc_rows, apply_rows, floor))

        # Drop race: two concurrent rejected calls -> one drop row, no apply.
        pay2 = wl.propose_from_rotation(
            rotation_id="2026-12-16-atomic-reject", score=80.0,
            realized_usd=40.0, total_left_usd=0.0, current_floor=floor)
        barrier2 = threading.Barrier(2)
        rej_successes, rej_errors = [], []

        def _reject():
            barrier2.wait()
            try:
                rej_successes.append(wl.qc_decide(
                    pay2, operator="rerun", decision="rejected",
                    reason="concurrent drop"))
            except Exception as exc:
                rej_errors.append(str(exc))

        threads = [threading.Thread(target=_reject) for _ in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        rej_rows = [r for r in wl._ledger_rows(kind="qc_decision")
                    if r.get("rotation_id") == pay2["rotation_id"]]
        rej_applies = [r for r in wl._ledger_rows(kind="apply")
                       if r.get("rotation_id") == pay2["rotation_id"]]
        check("ATOMIC 2 two concurrent drops write exactly one decision and apply nothing",
              len(rej_successes) == 1
              and rej_successes[0].get("decision") == "rejected"
              and rej_successes[0].get("applied") is False
              and len(rej_errors) == 1 and "already decided" in rej_errors[0]
              and len(rej_rows) == 1 and not rej_applies
              and abs(wl.current_floor_frac() - floor) < 1e-9,
              (rej_successes, rej_errors, rej_rows, rej_applies))
        pay3 = wl.propose_from_rotation(
            rotation_id="2026-12-16-atomic-after", score=80.0,
            realized_usd=40.0, total_left_usd=0.0, current_floor=floor)
        after = wl.qc_decide(pay3, operator="rerun", decision="rejected",
                             reason="lock released")
        check("ATOMIC 3 lock is released after the concurrent calls",
              after.get("decision") == "rejected"
              and after.get("applied") is False,
              after)
    finally:
        wl.EVIDENCE_DIR, wl.LEDGER_FILE, wl.CONSOLE_STATE = saved[:3]
        for key, val in (("WORTH_LADDER_ENABLED", saved[3]),
                         ("WORTH_LADDER_ARMED_CELL", saved[4])):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


def main():
    test_pace_read()
    test_concurrent_decisions()
    fails = [r for r in results if not r[1]]
    print(f"\nRESULT: {len(results) - len(fails)} passed, {len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
