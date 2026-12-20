"""Focused tests for the Overwatch controller PID and lock check."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import overwatch_optimizer as ow

PASS = 0
FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + str(detail) if detail and not ok else ""))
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
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                            creationflags=0x08000000)


tmp = Path(tempfile.mkdtemp(prefix="ow_pid_lock_test_"))
hold = None
child = None
child2 = None
orig_lock = ow._OW_LOCK
try:
    check("current pid is alive", ow._ow_pid_alive(os.getpid()) is True)
    check("missing pid is not alive", ow._ow_pid_alive(99999999) is False)
    check("invalid pid is not alive", ow._ow_pid_alive("not-a-pid") is False)

    # A dead process with a kept handle stays openable, as the watchdog does.
    child = sleeper()
    hold = k32.OpenProcess(QUERY | SYNCHRONIZE, False, child.pid)
    check("held handle opened", bool(hold))
    check("live child is alive", ow._ow_pid_alive(child.pid) is True)
    child.kill()
    child.wait(timeout=10)
    dead_pid = child.pid
    probe = k32.OpenProcess(QUERY, False, dead_pid)
    if probe:
        k32.CloseHandle(probe)
    check("trap reproduced: dead pid still opens with a held handle", bool(probe))
    check("dead pid with held handle is NOT alive", ow._ow_pid_alive(dead_pid) is False)

    # Stale lock from the dead pid is taken over.
    ow._OW_LOCK = tmp / "overwatch.lock"
    ow._OW_LOCK.write_text(str(dead_pid), encoding="utf-8")
    ok, got = ow._ow_acquire_lock()
    check("stale dead-pid lock is taken over",
          ok is True and got == os.getpid()
          and ow._OW_LOCK.read_text(encoding="utf-8").strip() == str(os.getpid()),
          (ok, got))

    # Live process pid in the lock still blocks.
    child2 = sleeper()
    time.sleep(0.1)
    ow._OW_LOCK.write_text(str(child2.pid), encoding="utf-8")
    ok2, got2 = ow._ow_acquire_lock()
    check("live pid in lock still blocks",
          ok2 is False and got2 == child2.pid, (ok2, got2))
finally:
    ow._OW_LOCK = orig_lock
    for p in (child, child2):
        if p is not None and p.poll() is None:
            p.kill()
            p.wait(timeout=10)
    if hold:
        k32.CloseHandle(hold)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
