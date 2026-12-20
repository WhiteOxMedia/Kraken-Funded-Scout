"""Focused tests for the contest_account state lock PID check."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import contest_account as ca

PASS = 0
FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name
          + ("  " + str(detail) if detail and not ok else ""))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.OpenProcess.restype = wintypes.HANDLE
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.CloseHandle.restype = wintypes.BOOL
SYNCHRONIZE = 0x00100000
QUERY = 0x1000


def sleeper():
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        creationflags=0x08000000)


tmp = Path(tempfile.mkdtemp(prefix="ca_pid_lock_test_"))
hold = None
child = None
child2 = None
orig_lock = ca.STATE_LOCK_FILE
try:
    check("current pid is alive", ca._pid_alive(os.getpid()) is True)
    check("missing pid is not alive", ca._pid_alive(99999999) is False)
    check("invalid pid is not alive", ca._pid_alive("not-a-pid") is False)

    # A dead process with a kept handle stays openable, as the watchdog does.
    child = sleeper()
    hold = k32.OpenProcess(QUERY | SYNCHRONIZE, False, child.pid)
    check("held handle opened", bool(hold))
    check("live child is alive", ca._pid_alive(child.pid) is True)
    child.kill()
    child.wait(timeout=10)
    dead_pid = child.pid
    probe = k32.OpenProcess(QUERY, False, dead_pid)
    if probe:
        k32.CloseHandle(probe)
    check("trap reproduced: dead pid still opens with a held handle",
          bool(probe))
    check("dead pid with held handle is NOT alive",
          ca._pid_alive(dead_pid) is False)

    # Stale lock from the dead pid is taken over on a fresh (young) lock.
    ca.STATE_LOCK_FILE = tmp / "contest_account.json.lock"
    fresh_ts = datetime.now(timezone.utc).isoformat()
    ca.STATE_LOCK_FILE.write_text(
        f"{dead_pid}|{fresh_ts}|tok", encoding="utf-8")
    with ca._StateLock() as lk:
        check("young stale dead-pid lock is taken over", lk.held is True)
    check("lock released after use", not ca.STATE_LOCK_FILE.exists())

    # Live process pid in the lock still blocks.
    child2 = sleeper()
    time.sleep(0.1)
    ca.STATE_LOCK_FILE.write_text(
        f"{child2.pid}|{datetime.now(timezone.utc).isoformat()}|tok",
        encoding="utf-8")
    with ca._StateLock() as lk2:
        check("live pid in lock still blocks", lk2.held is False)
    ca.STATE_LOCK_FILE.unlink(missing_ok=True)
finally:
    ca.STATE_LOCK_FILE = orig_lock
    for p in (child, child2):
        if p is not None and p.poll() is None:
            p.kill()
            p.wait(timeout=10)
    if hold:
        k32.CloseHandle(hold)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
