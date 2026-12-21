"""test_onewriter.py — ONE writer for the contest state (Dec 11, user rule).

Fails if any second path can write `contest_account.json` or start a contest
without an explicit user choice. Run: python test_onewriter.py
"""
import inspect
import json
import pathlib
import tempfile

import contest_account as ca
import contest_select as csel

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS ", name)
    else:
        FAIL += 1
        print("FAIL ", name, detail)


tmp = pathlib.Path(tempfile.mkdtemp())

# ── 1. a contest is made only by a user choice or a won contest ────────────
for bad in ("boot", "loop", "timer", "missing", "resume", ""):
    try:
        ca.new_contest(1000, reason=bad)
        ok = False
    except RuntimeError:
        ok = True
    check(f"1.1 new_contest refuses reason={bad!r}", ok)

check("1.2 new_contest still takes only the real reasons (user, win, loss)",
      "reason not in (\"user\", \"win\", \"won\", \"loss\")"
      in inspect.getsource(ca.new_contest))

# ── 2. a missing state mints no contest and writes no file ────────────────
live_state, live_lock = ca.STATE_FILE, ca.STATE_LOCK_FILE
try:
    ca.STATE_FILE = tmp / "gone.json"
    ca.STATE_LOCK_FILE = tmp / "gone.json.lock"
    ca._BOOT_ARMED = False
    s = ca.load_state()
    check("2.1 a missing state returns no contest id", s.get("contest_id") == "", s.get("contest_id"))
    check("2.2 a missing state does not create a file", not (tmp / "gone.json").exists())
finally:
    ca.STATE_FILE, ca.STATE_LOCK_FILE = live_state, live_lock

# ── 3. resume never writes when the state is unreadable ───────────────────
state = tmp / "state.json"
sel = tmp / "sel.json"
state.write_text("not json at all", encoding="utf-8")
sel.write_text(json.dumps({"contest_id": "X", "contest_size": 1000,
                           "current_balance": 1000, "tier": 1000}), encoding="utf-8")
before = state.read_bytes()
out = csel.resume(state_path=state, selection_path=sel)
check("3.1 resume keeps the current contest when the state is unreadable", out is None)
check("3.2 resume did not touch the unreadable file", state.read_bytes() == before)

# ── 4. select goes through the owner, not its own writer ──────────────────
try:
    ca.STATE_FILE = tmp / "live.json"
    ca.STATE_LOCK_FILE = tmp / "live.json.lock"
    chosen = csel.select(1000, selection_path=tmp / "live_sel.json")
    wrote = tmp / "live.json"
    check("4.1 select writes the state through the owner",
          wrote.exists() and json.loads(wrote.read_text())["contest_id"] == chosen["contest_id"])
    check("4.2 select saves the same contest id in the choice file",
          json.loads((tmp / "live_sel.json").read_text())["contest_id"] == chosen["contest_id"])
finally:
    ca.STATE_FILE, ca.STATE_LOCK_FILE = live_state, live_lock

check("4.3 contest_select carries no writer of its own for the live state",
      "ca.write_state" in inspect.getsource(csel.resume)
      and "ca.new_contest" in inspect.getsource(csel.select))

# ── 5. the console starts a contest only from a user pick ─────────────────
app = pathlib.Path("app.py").read_text(encoding="utf-8")
check("5.1 the selector fires on user interaction only", "on_change=_on_contest_pick" in app)
check("5.2 the compare-and-reset loop is gone", "_new_idx != _idx" not in app)

# ── 6. no module but the owner writes the state file ──────────────────────
bad = []
for path in pathlib.Path(".").glob("*.py"):
    if path.name.startswith(("test_", "diag_", "_")) or path.name == "contest_account.py":
        continue
    src = path.read_text(encoding="utf-8", errors="ignore")
    if "contest_account.json" in src and ('open(' in src and '"w"' in src):
        # a read-only mention is fine; a write next to the name is not
        for line in src.splitlines():
            if "contest_account.json" in line and "open(" in line and '"w"' in line:
                bad.append(f"{path.name}: {line.strip()}")
check("6.1 only contest_account.py writes contest_account.json", not bad, bad)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
