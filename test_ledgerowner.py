"""test_ledgerowner.py — one owner for the contest money facts (Dec 11).

The console showed $5,000 and 0 ledger rows while the contest was $1,000 with
3,412 rows, because a panel re-derived the facts from its own read. This test
fails if any reader goes back to a second source.
Run: python test_ledgerowner.py
"""
import inspect
import json
import pathlib

import contest_account as ca
import ledger_truth as lt

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS ", name)
    else:
        FAIL += 1
        print("FAIL ", name, detail)


# a clean checkout has no live ledger; seed two clean rows and remove them
seeded_ledger = False
if not ca.TRADES_FILE.exists():
    _rows = [{"pair": "SOLUSD", "at": "2026-09-01T10:00:00", "net": 1.0},
             {"pair": "NEARUSD", "at": "2026-09-01T11:00:00", "net": 2.0}]
    ca.TRADES_FILE.write_text("".join(json.dumps(r) + chr(10) for r in _rows),
                              encoding="utf-8")
    seeded_ledger = True

state = ca.load_state()
owner = ca.contest_ledger()
panel = lt.contest_truth()

check("1.1 the owner reads the live state",
      owner["balance"] == round(float(state["current_balance"]), 2)
      and owner["contest_size"] == round(float(state["contest_size"]), 2)
      and owner["contest_high"] == round(float(state.get("contest_high") or 0), 2),
      owner)

check("1.2 the ledger count is every clean applied row, not zero on a new contest",
      owner["rows"] > 0, owner["rows"])

check("2.1 the console panel is the SAME dict values as the owner",
      all(panel.get(k) == owner.get(k) for k in
          ("balance", "contest_size", "contest_high", "rows", "ledger_net",
           "contest_id", "residual")), (panel, owner))

check("3.1 the panel function cannot re-derive the facts: it delegates",
      "contest_account" in inspect.getsource(lt.contest_truth)
      and "float(state.get" not in inspect.getsource(lt.contest_truth))

# app.py must not format contest money from any other function
src = pathlib.Path("app.py").read_text(encoding="utf-8")
check("4.1 app.py builds the contest panel from contest_truth() only",
      "ledger_truth as _lt" in src and "_ct = _lt.contest_truth()" in src
      and "_ct['balance']" in src)

# and the numbers MOVE with the contest: a changed state changes the panel
tmp = pathlib.Path("contest_account.json")
_watch_tmp = pathlib.Path("contest_watch.json")
_had_watch = _watch_tmp.exists()
# a clean checkout has no live state; build one, and remove it after
made = not tmp.exists()
if made:
    import contest_account as _ca
    _ca.new_contest(1000, reason="user")
before = tmp.read_text(encoding="utf-8")
try:
    doc = json.loads(before)
    doc["current_balance"] = 4321.0
    doc["contest_high"] = 4444.0
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    fresh = lt.contest_truth()
    check("5.1 a changed contest moves the panel (no cache, no second file)",
          fresh["balance"] == 4321.0 and fresh["contest_high"] == 4444.0, fresh)
finally:
    tmp.write_text(before, encoding="utf-8")
    if made:
        tmp.unlink(missing_ok=True)
        if not _had_watch:
            _watch_tmp.unlink(missing_ok=True)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
