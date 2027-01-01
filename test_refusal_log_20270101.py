"""Tests for the guard/gate refusal JSONL log (Jan 1, 2027).

Run: python -X utf8 test_refusal_log_20270101.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
    import refusal_log as rl

    tmp = tempfile.TemporaryDirectory(prefix="refusal_log_test_")
    td = Path(tmp.name)
    path = td / "guard_refusals.jsonl"
    t0 = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)

    # ── 1. a refusal writes one line with all fields ─────────────────────
    rec = rl.log_if_blocked(
        True, coin="BTC/USD", action="buy", guard="entry_drift_guard",
        reason="price is above the drift cap",
        values={"signal_px": 100.0, "current_px": 104.0, "max_pct": 3.0},
        now=t0, path=path)
    lines = path.read_text(encoding="utf-8").splitlines()
    check("one refusal writes exactly one line", len(lines) == 1, lines)
    obj = json.loads(lines[0])
    check("record has all required fields",
          set(obj) == {"time_utc", "coin", "action", "guard", "reason",
                       "values"}, obj)
    check("UTC time is ISO-8601 Z",
          obj["time_utc"] == "2026-12-30T12:00:00Z", obj["time_utc"])
    check("pair reduces to coin", obj["coin"] == "BTC", obj["coin"])
    check("action, guard and plain reason recorded",
          obj["action"] == "buy" and obj["guard"] == "entry_drift_guard"
          and obj["reason"] == "price is above the drift cap", obj)
    check("decision values recorded",
          obj["values"] == {"signal_px": 100.0, "current_px": 104.0,
                            "max_pct": 3.0}, obj["values"])
    check("helper returns the appended record", rec == obj, rec)

    # ── 2. no refusal writes nothing ────────────────────────────────────
    none_path = td / "no_refusal.jsonl"
    got = rl.log_if_blocked(
        False, coin="ETH/USD", action="buy", guard="survival_guard.entry_gate",
        reason="guard clear", values={"blocked": False},
        now=t0, path=none_path)
    check("no refusal writes no line and creates no file",
          got is None and not none_path.exists(), got)

    # ── 3. same-day appends stay in one file ────────────────────────────
    rl.log_refusal("ETH/USD", "exit", "small_profit_exit_floor",
                   "gain below round-trip cost",
                   {"gain_pct": 0.1, "round_trip_pct": 0.3385},
                   now=t0 + timedelta(minutes=5), path=path)
    lines = path.read_text(encoding="utf-8").splitlines()
    check("second refusal appends to the same file",
          len(lines) == 2 and json.loads(lines[1])["coin"] == "ETH", lines)

    # ── 4. next UTC day rotates, keeping the old file as a backup ───────
    t1 = t0 + timedelta(days=1)
    rl.log_refusal("SOL/USD", "buy", "contest_rules6.entry_gate",
                   "rule 6: one open trade", {"rule": 6},
                   now=t1, path=path)
    backup = td / "guard_refusals.jsonl.2026-12-30"
    cur = path.read_text(encoding="utf-8").splitlines()
    old = backup.read_text(encoding="utf-8").splitlines() \
        if backup.exists() else []
    check("midnight UTC rotation moves yesterday to a dated backup",
          backup.exists() and len(old) == 2
          and json.loads(cur[0])["time_utc"].startswith("2026-12-31")
          and len(cur) == 1, (backup.exists(), len(old), cur))

    # ── 5. rotation keeps 14 backups (same as other logs) ───────────────
    day = t1
    for _ in range(16):
        day = day + timedelta(days=1)
        rl.log_refusal("BTC/USD", "buy", "survival_guard.entry_gate",
                       "guard paused", {"blocked": True},
                       now=day, path=path)
    backups = sorted(td.glob("guard_refusals.jsonl.2*"))
    check("rotation keeps at most 14 backups", len(backups) == 14,
          len(backups))
    check("newest backup is kept and oldest pruned",
          backups and backups[-1].name.endswith("2027-01-15")
          and not any(p.name.endswith("2026-12-30") for p in backups),
          [p.name for p in backups[:2]] + [p.name for p in backups[-2:]])

    # ── 6. default path is under the sandbox state folder ───────────────
    old_sb = os.environ.get("SCOUT_SANDBOX_DIR")
    old_sb2 = os.environ.get("SCOUT_SANDBOX")
    old_log = os.environ.get("SCOUT_GUARD_REFUSAL_LOG")
    try:
        os.environ["SCOUT_SANDBOX_DIR"] = str(td / "sandbox_state")
        os.environ.pop("SCOUT_SANDBOX", None)
        os.environ.pop("SCOUT_GUARD_REFUSAL_LOG", None)
        check("default refusal log lives under the sandbox state folder",
              rl.log_path() == td / "sandbox_state" / "guard_refusals.jsonl",
              rl.log_path())
    finally:
        if old_sb is None:
            os.environ.pop("SCOUT_SANDBOX_DIR", None)
        else:
            os.environ["SCOUT_SANDBOX_DIR"] = old_sb
        if old_sb2 is None:
            os.environ.pop("SCOUT_SANDBOX", None)
        else:
            os.environ["SCOUT_SANDBOX"] = old_sb2
        if old_log is None:
            os.environ.pop("SCOUT_GUARD_REFUSAL_LOG", None)
        else:
            os.environ["SCOUT_GUARD_REFUSAL_LOG"] = old_log

    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    tmp.cleanup()
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
