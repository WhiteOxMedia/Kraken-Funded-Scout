"""racer_watch.py — small independent watcher for racer_live and the Scanner.

Runs as its own process, NOT inside the Scanner. Every loop it:
  - restarts Scanner if its process is gone or its pulse is stale;
  - restarts racer_live.py if it is gone;
  - restarts watchdog_jobs.py if it is gone (mutual coverage);
  - raises local-computer alerts only (no phone push).

It never changes a trading rule and never starts or resumes bot buys.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from watchdog_jobs import local_alert

HERE = Path(__file__).resolve().parent
LOGS = HERE / "logs"
LOGS.mkdir(exist_ok=True)
HB = LOGS / "racer_watch.hb"
PID_FILE = HERE / "racer_watch.pid"
PULSE = HERE / "scanner_pulse.json"
MST = ZoneInfo("America/Denver")
PY314 = Path(r"C:\Python314\python.exe")
SCANNER_STALE_S = 900
SCANNER_BOOT_GRACE_S = 180
SCANNER_LOCK = HERE / "scanner.lock"
LOOP_S = 20.0


def say(msg: str) -> None:
    print(f"[{datetime.now(MST):%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def _python_procs():
    cmd = ("Get-CimInstance Win32_Process | "
           "Where-Object { $_.Name -eq 'python.exe' } | "
           "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
                           capture_output=True, text=True, timeout=90,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = json.loads(r.stdout or "[]")
    except Exception as exc:
        say(f"process query failed: {exc}")
        return None
    if isinstance(data, dict):
        data = [data]
    return [(int(d["ProcessId"]), str(d.get("CommandLine") or "")) for d in data]


def _matches(procs, script: str):
    pat = re.compile(r'(^|[\\/\s"])' + re.escape(script) + r'(\s|"|$)')
    return [(pid, line) for pid, line in procs if pat.search(line)]


def _kill(script: str) -> list[int]:
    procs = _python_procs() or []
    killed = []
    for pid, _line in _matches(procs, script):
        if pid == os.getpid():
            continue
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            killed.append(pid)
        except Exception:
            pass
    return killed


def _spawn(py: Path, args: list[str], cwd: Path, log: Path, err: Path):
    log.parent.mkdir(parents=True, exist_ok=True)
    err.parent.mkdir(parents=True, exist_ok=True)
    flags = 0x00000008 | 0x08000000
    with open(log, "a", encoding="utf-8") as out, \
            open(err, "a", encoding="utf-8") as errf:
        p = subprocess.Popen([str(py)] + args, cwd=str(cwd),
                             stdout=out, stderr=errf,
                             creationflags=flags, close_fds=True)
    return p.pid


def _venv_py() -> Path:
    p = HERE / ".venv" / "Scripts" / "python.exe"
    return p if p.exists() else Path(sys.executable)


def _start_scanner():
    return _spawn(_venv_py(), ["-X", "utf8", "background_scanner.py"], HERE,
                  LOGS / "scanner_stdout.log", LOGS / "scanner_stderr.log")


def _start_racer_live():
    return _spawn(_venv_py(), ["-X", "utf8", "racer_live.py"], HERE,
                  LOGS / "racer_live.log", LOGS / "racer_live.err")


def _start_watchdog():
    py = PY314 if PY314.exists() else Path(sys.executable)
    return _spawn(py, ["-u", "watchdog_jobs.py", "--loop"], HERE,
                  LOGS / "watchdog_jobs.log", LOGS / "watchdog_jobs.err")


def check_once(dry_run: bool = False) -> list[dict]:
    procs = _python_procs()
    if procs is None:
        return []
    rows = []
    scanner = _matches(procs, "background_scanner.py")
    pulse_age = None
    try:
        pulse_age = time.time() - PULSE.stat().st_mtime
    except OSError:
        pulse_age = None
    lock_age = None
    try:
        lock_age = time.time() - SCANNER_LOCK.stat().st_mtime
    except OSError:
        pass
    booting = (bool(scanner) and lock_age is not None
               and lock_age < SCANNER_BOOT_GRACE_S)
    scanner_down = (not scanner or
                    (not booting and pulse_age is not None
                     and pulse_age > SCANNER_STALE_S))
    if scanner_down:
        reason = "process missing" if not scanner else f"pulse {pulse_age / 60:.1f}m old"
        killed = [] if dry_run else _kill("background_scanner.py")
        new = None if dry_run else _start_scanner()
        if not dry_run:
            local_alert(f"Scanner was down ({reason}) — restarted by racer_watch (new pid {new}).",
                        "Scout Scanner Down")
            say(f"RESTART Scanner: {reason} | killed {killed} | new pid {new}")
        rows.append({"name": "scanner", "action": "restart" if not dry_run else "would_restart",
                     "reason": reason, "killed": killed, "new": new})

    racer = _matches(procs, "racer_live.py")
    if not racer:
        new = None if dry_run else _start_racer_live()
        if not dry_run:
            local_alert(f"racer_live was down — restarted by racer_watch (new pid {new}).",
                        "Scout Racer Down")
            say(f"RESTART racer_live: process missing | new pid {new}")
        rows.append({"name": "racer_live",
                     "action": "restart" if not dry_run else "would_restart",
                     "reason": "process missing", "new": new})

    wd = _matches(procs, "watchdog_jobs.py")
    if not wd:
        new = None if dry_run else _start_watchdog()
        if not dry_run:
            local_alert(f"watchdog_jobs was down — restarted by racer_watch (new pid {new}).",
                        "Scout Watchdog Down")
            say(f"RESTART watchdog_jobs: process missing | new pid {new}")
        rows.append({"name": "watchdog", "action": "restart" if not dry_run else "would_restart",
                     "reason": "process missing", "new": new})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass
    say("racer_watch started (independent of Scanner)")
    while True:
        try:
            HB.write_text(str(time.time()), encoding="utf-8")
        except OSError:
            pass
        try:
            rows = check_once(dry_run=a.dry_run)
            for r in rows:
                if r["action"].startswith("would"):
                    say(f"WOULD RESTART {r['name']}: {r['reason']}")
        except Exception as exc:
            say(f"check failed: {exc}")
        if not a.loop:
            break
        time.sleep(LOOP_S)


if __name__ == "__main__":
    main()
