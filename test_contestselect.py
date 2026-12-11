"""test_contestselect.py — the console's contest choice survives a restart.

Dec 11: selecting a contest starts the Scout's practice contest at that size;
the choice is a file read at start; a restart resumes the same id, size, ledger
and high; a missing/unreadable choice never blanks the account.
Run: python test_contestselect.py
"""
import json
import logging
import pathlib
import tempfile

import contest_select as cs

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS ", name)
    else:
        FAIL += 1
        print("FAIL ", name, detail)


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.rows = []

    def emit(self, rec):
        self.rows.append(rec.getMessage())


tmp = pathlib.Path(tempfile.mkdtemp())
state = tmp / "contest_account.json"
sel = tmp / "contest_selection.json"

check("0.1 the selector lists the contests the Scout knows",
      len(cs.choices()) == 3 and [t for t, _ in cs.choices()] == [1000, 5000, 10000],
      cs.choices())

s = cs.select(1000, state_path=state, selection_path=sel)
check("1.1 selecting starts the contest at that size",
      s["contest_size"] == 1000.0 and s["current_balance"] == 1000.0
      and s["tier"] == 1000, s)
check("1.2 ... and saves the choice with its id, size, high and ledger",
      sel.exists() and json.loads(sel.read_text())["ledger"] == "contest_trades.jsonl",
      sel.read_text() if sel.exists() else "missing")

# a restart is a fresh call: resume() reads the file
r = cs.resume(state_path=state, selection_path=sel)
check("2.1 a restart resumes the same contest id", r["contest_id"] == s["contest_id"], r)
check("2.2 ... at the same size", r["contest_size"] == 1000.0, r)
check("2.3 ... with the same ledger name on the choice",
      json.loads(sel.read_text())["ledger"] == "contest_trades.jsonl")

# a blank/zero state must be restored from the choice, never come back zero
state.write_text(json.dumps({"tier": 5000, "contest_size": 5000.0,
                             "current_balance": 0.0, "contest_high": 0.0,
                             "contest_id": "other"}), encoding="utf-8")
r2 = cs.resume(state_path=state, selection_path=sel)
check("3.1 a zeroed state is restored from the saved choice, not from zero",
      r2["current_balance"] == 1000.0 and r2["contest_id"] == s["contest_id"], r2)
check("3.2 ... and the high is restored too", r2["contest_high"] == 1000.0, r2)

# corrupt the choice: keep the current contest, say so once, never blank
cap = _Cap()
cs.log.addHandler(cap)
cs.log.setLevel(logging.INFO)
keep = {"tier": 5000, "contest_size": 5000.0, "current_balance": 4996.82,
        "contest_high": 5009.89, "contest_id": "keep-me"}
state.write_text(json.dumps(keep), encoding="utf-8")
sel.write_text("{not json", encoding="utf-8")
r3 = cs.resume(state_path=state, selection_path=sel)
check("4.1 an unreadable choice keeps the current contest",
      r3 is None and json.loads(state.read_text())["contest_id"] == "keep-me")
check("4.2 ... and says so in one log line",
      len([m for m in cap.rows if "CONTEST SELECTION unreadable" in m]) == 1, cap.rows)

sel.unlink()
r4 = cs.resume(state_path=state, selection_path=sel)
check("4.3 a missing choice is silent and keeps the contest",
      r4 is None and json.loads(state.read_text())["current_balance"] == 4996.82)
cs.log.removeHandler(cap)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
