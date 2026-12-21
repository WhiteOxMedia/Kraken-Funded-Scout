"""Focused tests for the Dec 19 2026 audit fixes (Scout side).

Run from the scout folder:
    .venv/Scripts/python.exe test_audit_20261219.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


# 1. Timing feedback callers read the dict contract (no tuple unpack).
src = (ROOT / "background_scanner.py").read_text(encoding="utf-8")
check("1.1 scanner no longer unpacks entry_check as a 2-tuple",
      "_tf_ok, _tf_res = _tf.entry_check" not in src
      and "_tf_m_ok, _tf_m_res = _tf.entry_check" not in src)
check("1.2 scanner reads entry_check allow from the dict",
      "_tf_res = _tf.entry_check(" in src
      and '_tf_res.get("allow")' in src
      and '_tf_m_res.get("allow")' in src)

# 2. Nightly self-check ignores WARNING lines, still fails hard errors.
import nightly_selfcheck as ns
check("2.1 WARNING line is not a hard self-check failure",
      ns.stderr_problem_lines("09:47 AM [WARNING] advisory only\n") == [])
check("2.2 ERROR / Traceback still fail",
      ns.stderr_problem_lines("09:47 AM [ERROR] boom\n") != []
      and ns.stderr_problem_lines("Traceback (most recent call last):\n") != [])

# 3. Volatility engine writer retries Windows contention, not other errors.
import volatility_engine as ve
calls = {"n": 0}


def fake_replace_once(tmp, target):
    calls["n"] += 1
    if calls["n"] == 1:
        raise OSError(13, "Access is denied")


real_replace = ve.os.replace
try:
    ve.os.replace = fake_replace_once
    td = Path(tempfile.mkdtemp(prefix="ve_test_"))
    t = td / "target.json"
    t.write_text("{}", encoding="utf-8")
    ve._replace_atomic(str(t), str(t))
    check("3.1 atomic replace retries transient contention", calls["n"] == 2)

    def fake_missing(tmp, target):
        raise FileNotFoundError("no tmp")

    ve.os.replace = fake_missing
    raised = False
    try:
        ve._replace_atomic(str(t), str(t))
    except FileNotFoundError:
        raised = True
    check("3.2 non-contention error raises immediately", raised)
finally:
    ve.os.replace = real_replace

# 4. contest_account keeps balance and applied ledger in step (cents).
import contest_account as ca
td = Path(tempfile.mkdtemp(prefix="ca_test_"))
ca.STATE_FILE = td / "contest_account.json"
ca.STATE_LOCK_FILE = ca.STATE_FILE.with_suffix(".json.lock")
ca.TRADES_FILE = td / "contest_trades.jsonl"
doc = {
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "updated_at": "2026-12-19T10:00:00-07:00",
    "contest_id": "2026-12-19T10:00:00-07:00",
    "applied_trades": {}, "applied_pnl_total": 0.0, "applied_closes": 0,
}
ca.STATE_FILE.write_text(json.dumps(doc), encoding="utf-8")
key = ca.current_contest_id()
ok, bal, _ = ca.apply_pnl(1.006, key, dedupe_key="TEST/USD|1")
st = json.loads(ca.STATE_FILE.read_text(encoding="utf-8"))
check("4.1 balance delta equals applied_pnl_total and applied entry",
      ok and abs((bal - 1000.0) - 1.01) < 1e-9
      and abs(st["applied_pnl_total"] - 1.01) < 1e-9
      and abs(st["applied_trades"]["TEST/USD|1"] - 1.01) < 1e-9,
      (bal, st.get("applied_pnl_total"), st.get("applied_trades")))

# 5. Collector pid locks: recycled non-python pid does not block; no os.kill.
import collect_1m
import collect_tao
import collect_new_coins

src_cnc = (ROOT / "collect_new_coins.py").read_text(encoding="utf-8")
check("5.1 collect_new_coins no longer calls os.kill(pid, 0)",
      "os.kill(old, 0)" not in src_cnc)
import csv
import io

td = Path(tempfile.mkdtemp(prefix="pid_test_"))
# A live process that is NOT python (recycled-pid shape).
non_python_pid = None
for row in csv.reader(io.StringIO(os.popen("tasklist /FO CSV /NH").read())):
    if len(row) >= 2 and row[1].isdigit() and "python" not in row[0].lower():
        non_python_pid = int(row[1])
        break
check("5.0 found a live non-python pid for the lock test",
      non_python_pid is not None)
for mod, name in ((collect_1m, "c1"), (collect_tao, "tao"),
                  (collect_new_coins, "cnc")):
    old_pidfile = mod.PIDFILE
    try:
        pf = td / f"{name}.pid"
        pf.write_text(str(non_python_pid), encoding="utf-8")
        mod.PIDFILE = pf
        claimed = bool(mod._claim_pid())
        check(f"5.2 {name} stale non-python pid is taken over", claimed,
              (non_python_pid, claimed))
    finally:
        mod.PIDFILE = old_pidfile

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
raise SystemExit(1 if FAILS else 0)
