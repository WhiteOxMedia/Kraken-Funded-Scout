"""Tests for the Overwatch one-line hindsight journal."""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import overwatch_hindsight as hs

PASS = 0
FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(detail) if detail and not ok else ""))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


tmp = Path(tempfile.mkdtemp(prefix="ow_hindsight_test_"))
try:
    log = tmp / "overwatch_hindsight.jsonl"
    num = tmp / "contest_account.json"
    num.write_text(json.dumps({"current_balance": 1000.0}), encoding="utf-8")
    t0 = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)

    # 1. One change line with reason and the balance before.
    cid = hs.record_change(source="test_source", reason="3-loss run: smaller",
                           changes=[{"field": "size_mult", "from": 1.0, "to": 0.9}],
                           at=t0, number=1000.0, log_path=log, key="k1")
    rows = hs._read_rows(log)
    check("one JSON line per change", len(rows) == 1 and rows[0]["type"] == "change", rows)
    check("change carries reason and before number",
          rows[0]["reason"] == "3-loss run: smaller"
          and rows[0]["number_before"] == 1000.0
          and rows[0]["number_name"] == "contest_balance_usd", rows[0])
    check("change line is readable one-line text",
          "CHANGE" in rows[0]["line"] and "1000.00" in rows[0]["line"], rows[0]["line"])
    cid2 = hs.record_change(source="test_source", reason="duplicate",
                            at=t0, number=1000.0, log_path=log, key="k1")
    check("duplicate key does not add a second change line",
          cid2 == cid and len(hs._read_rows(log)) == 1)

    # 2. No grade before the set time.
    grades = hs.grade_due(now=t0 + timedelta(hours=23), log_path=log,
                          number_path=num)
    check("no grade before 24h", grades == [], grades)

    # 3. Right when the number rose after 24h.
    num.write_text(json.dumps({"current_balance": 1002.5}), encoding="utf-8")
    grades = hs.grade_due(now=t0 + timedelta(hours=25), log_path=log,
                          number_path=num)
    check("grades once after 24h", len(grades) == 1, grades)
    g = grades[0]
    check("right verdict when balance rose",
          g["verdict"] == "right" and g["delta_usd"] == 2.5
          and g["number_before"] == 1000.0 and g["number_after"] == 1002.5, g)
    check("grade line is readable one-line text",
          "GRADE" in g["line"] and "RIGHT" in g["line"], g["line"])
    check("second grade call adds nothing",
          hs.grade_due(now=t0 + timedelta(hours=30), log_path=log,
                       number_path=num) == [])
    allrows = hs._read_rows(log)
    check("journal has one change line and one grade line",
          len(allrows) == 2 and allrows[1]["type"] == "grade", allrows)

    # 4. Wrong when the number fell, flat when unchanged.
    t1 = t0 + timedelta(days=1)
    hs.record_change(source="s", reason="r1", at=t1, number=2000.0,
                     log_path=log, key="k2")
    num.write_text(json.dumps({"current_balance": 1998.0}), encoding="utf-8")
    gr = hs.grade_due(now=t1 + timedelta(hours=24, minutes=1),
                      log_path=log, number_path=num)
    check("wrong verdict when balance fell",
          gr and gr[0]["verdict"] == "wrong" and gr[0]["delta_usd"] == -2.0, gr)
    t2 = t1 + timedelta(days=1)
    hs.record_change(source="s", reason="r2", at=t2, number=1998.0,
                     log_path=log, key="k3")
    gr = hs.grade_due(now=t2 + timedelta(hours=24, minutes=1),
                      log_path=log, number_path=num)
    check("flat verdict when balance did not move",
          gr and gr[0]["verdict"] == "flat" and gr[0]["delta_usd"] == 0.0, gr)

    # 5. Micro-adjustment sync: no old backfill, new one recorded once.
    state = tmp / "overwatch_state.json"
    cursor = tmp / "cursor.json"
    mlog = tmp / "micro.jsonl"
    old = {"at": "2026-12-18T10:00:00-07:00", "close": "c-old",
           "confidence_delta": 1.0, "goal_delta_pct": -0.05, "size_delta": 0.1,
           "confidence_bias_points": -1.0, "goal_bias_pct": -0.35,
           "size_mult": 0.9, "reason": "3-win run"}
    state.write_text(json.dumps({"adjustments": [old]}), encoding="utf-8")
    out = hs.sync_micro_adjustments(state_path=state, cursor_path=cursor,
                                    log_path=mlog, number_path=num)
    check("first sync only sets the cursor (no old backfill)",
          out == [] and cursor.exists() and not mlog.exists(), out)
    new = {"at": "2026-12-18T19:00:00-07:00", "close": "c-new",
           "confidence_delta": -1.0, "goal_delta_pct": -0.05, "size_delta": -0.1,
           "confidence_bias_points": -2.0, "goal_bias_pct": -0.4,
           "size_mult": 0.8, "reason": "3-loss run"}
    state.write_text(json.dumps({"adjustments": [old, new]}), encoding="utf-8")
    out = hs.sync_micro_adjustments(state_path=state, cursor_path=cursor,
                                    log_path=mlog, number_path=num)
    mrows = hs._read_rows(mlog)
    check("new micro adjustment recorded once",
          len(out) == 1 and len(mrows) == 1
          and mrows[0]["source"] == "overwatch_micro_adjust"
          and mrows[0]["reason"] == "3-loss run", mrows)
    out2 = hs.sync_micro_adjustments(state_path=state, cursor_path=cursor,
                                     log_path=mlog, number_path=num)
    check("repeat sync adds nothing",
          out2 == [] and len(hs._read_rows(mlog)) == 1)

    # 6. Source wiring checks.
    src = (BASE / "overwatch_optimizer.py").read_text(encoding="utf-8")
    check("write_config records real config changes",
          "_hindsight_config_changes(old_live, cfg)" in src
          and "record_change(source=source" in src)
    check("refresh records micro changes and grades due",
          "_hindsight_after_refresh(snap)" in src
          and "hs.grade_due()" in src)
    check("controller cycle syncs micro and grades due",
          "sync_micro_adjustments()" in src and "grade_due()" in src)
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
