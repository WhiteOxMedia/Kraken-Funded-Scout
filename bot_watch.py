"""bot_watch.py — small crash-restart watcher for the trading bot.

No bot_service is running. This independent process checks for a live
bot_runner.py and starts the same bot command if it is gone. It changes no
bot config and never resumes buys: buys stay paused by the bot's own state.
Alerts are local-computer only (no phone push).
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
BOT_DIR = Path(r"C:\Users\birds\Workspace\kraken_xrp_trading_bot")
HB = LOGS / "bot_watch.hb"
PID_FILE = HERE / "bot_watch.pid"
MST = ZoneInfo("America/Denver")
LOOP_S = 30.0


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


def _bot_procs(procs):
    pat = re.compile(r'(^|[\\/\s"])bot_runner\.py(\s|"|$)')
    return [(pid, line) for pid, line in procs if pat.search(line)]


def _start_bot():
    py = BOT_DIR / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = BOT_DIR / "logs" / "bot_runner_stdout.log"
    err = BOT_DIR / "logs" / "bot_runner_stderr.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    err.parent.mkdir(parents=True, exist_ok=True)
    flags = 0x00000008 | 0x08000000
    with open(log, "a", encoding="utf-8") as out, \
            open(err, "a", encoding="utf-8") as errf:
        p = subprocess.Popen(
            [str(py), "-X", "utf8", "bot_runner.py", "--interval", "15"],
            cwd=str(BOT_DIR), stdout=out, stderr=errf,
            creationflags=flags, close_fds=True)
    return p.pid


def check_once(dry_run: bool = False) -> list[dict]:
    procs = _python_procs()
    if procs is None:
        return []
    live = _bot_procs(procs)
    if live:
        return []
    new = None if dry_run else _start_bot()
    if not dry_run:
        local_alert(f"Trading bot was down — restarted by bot_watch (new pid {new}).",
                    "Scout Bot Down")
        say(f"RESTART bot_runner: process missing | new pid {new}")
    return [{"name": "bot_runner",
             "action": "restart" if not dry_run else "would_restart",
             "reason": "process missing", "new": new}]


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
    say("bot_watch started (trading bot crash-restart watcher; buys stay paused)")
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
