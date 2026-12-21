"""watchdog_jobs.py — keep the Scout's jobs alive and tell the phone once.

Dec 11: the first version watched the collector and the books.
Dec 14: it reads the same job table as start_scout_jobs.ps1, so it covers the
books runner, the price collector and the data backfill, plus its own pulse.

A job is DOWN when its heartbeat is older than the job's stuck_s limit
(120 seconds for the three jobs). A book is also down when its newest bar is
more than 5 minutes behind the clock, even if its heartbeat is fresh.

ONE line goes to the phone when a job goes down: "Scout Down: <job>".
ONE line goes when it comes back: "Scout Back: <job>".
No repeat while the state does not change. A down job is restarted at once and
then at most once every 5 minutes. A job that must not be restarted (the
watchdog itself) has "restart": false in the job table.

The daily book record stays: one line per book per day after 08:00 Denver.

Usage:
    python watchdog_jobs.py --loop
    python watchdog_jobs.py --once
    python watchdog_jobs.py --once --dry-run     # report only, no restart, no push
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
PY = sys.executable
HERE = Path(__file__).resolve().parent
LOGS = HERE / "logs"
LOGS.mkdir(exist_ok=True)
CONFIG = HERE / "ops" / "scout_jobs.json"
STATE = HERE / "watchdog_state.json"
HB = LOGS / "watchdog_jobs.hb"
PID_FILE = HERE / "watchdog_jobs.pid"
LOCAL_ALERT_LOG = LOGS / "local_alerts.log"
NOTICE_FILE = HERE / "scout_notices.jsonl"
RESTART_GAP = 300       # seconds between two restarts of the same job

DRY = False


def load_jobs() -> dict:
    """The shared job table, as the watchdog sees each job."""
    doc = json.loads(CONFIG.read_text(encoding="utf-8"))
    jobs = {}
    for name, j in (doc.get("jobs") or {}).items():
        if not j.get("enabled", True):
            continue
        cwd = Path(j["cwd"])
        script = j["script"]
        args = list(j.get("args") or [])
        py = j.get("python") or PY
        jobs[name] = {
            "script": script,
            "base": Path(script).name,
            "cmd": [py, script] + args,
            "cwd": cwd,
            "hb": cwd / j["heartbeat"],
            "pid": (cwd / j["pid"]) if j.get("pid") else None,
            "log": cwd / j["log"],
            "err": cwd / (j.get("err") or str(j["log"]).replace(".log", ".err")),
            "bar": (cwd / j["bar"]) if j.get("bar") else None,
            "bar_max": int(j.get("bar_max_s", 300)),
            "stuck": int(j.get("stuck_s", 120)),
            "restart": bool(j.get("restart", True)),
        }
    return jobs


def load_state() -> dict:
    try:
        s = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        s = {}
    s.setdefault("down", {})
    s.setdefault("summary_day", "")
    return s


def save_state(s: dict) -> None:
    tmp = str(STATE) + ".tmp"
    Path(tmp).write_text(json.dumps(s, indent=1), encoding="utf-8")
    Path(tmp).replace(STATE)


def _desktop_popup(text: str, title: str) -> None:
    """Local desktop alert only; never a phone push. Auto-closes in 20s."""
    if os.environ.get("SCOUT_NO_POPUP") == "1":
        return
    try:
        env = os.environ.copy()
        env["SCOUT_ALERT_TEXT"] = str(text)
        env["SCOUT_ALERT_TITLE"] = str(title)
        ps = ("$w=New-Object -ComObject WScript.Shell; "
              "[void]$w.Popup($env:SCOUT_ALERT_TEXT,20,$env:SCOUT_ALERT_TITLE,48)")
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden",
             "-Command", ps],
            env=env,
            creationflags=0x00000008 | 0x08000000,
            close_fds=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def local_alert(text: str, title: str) -> None:
    """Record and show an alert on this computer only (no ntfy/phone)."""
    now = datetime.now(MST)
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with open(LOCAL_ALERT_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{now.isoformat(timespec='seconds')} {title}: {text}" + chr(10))
    except OSError:
        pass
    try:
        row = {"ts": now.isoformat(timespec="seconds"),
               "kind": "WATCHDOG", "text": f"{title}: {text}"[:300]}
        with open(NOTICE_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + chr(10))
    except OSError:
        pass
    _desktop_popup(text, title)


def push(text: str, title: str) -> int | str | None:
    # Standing rule (2026-12-15): no Kraken Scout push reaches the phone
    # until Overwatch is ready and Anthony is asked to enter a real trade.
    # Keep the local record, never call ntfy. Local computer alert only.
    try:
        with open(HERE / "watchdog_push.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now(MST).isoformat(),
                                 "title": title, "text": text,
                                 "http": "disabled_no_push"}) + chr(10))
    except OSError:
        pass
    local_alert(text, title)
    return "disabled_no_push"


def age_s(path: Path) -> float:
    try:
        return time.time() - path.stat().st_mtime
    except OSError:
        return 1e9


def _python_pids() -> list:
    """(pid, command line) for every python process on this machine."""
    cmd = ("Get-CimInstance Win32_Process | "
           "Where-Object { $_.Name -eq 'python.exe' } | "
           "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
                           capture_output=True, text=True, timeout=90,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = json.loads(r.stdout or "[]")
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    return [(int(d["ProcessId"]), str(d.get("CommandLine") or "")) for d in data]


def kill_job(job) -> list:
    """Kill every copy of this job, matched on the script name only."""
    killed = []
    pattern = re.compile(r'(^|[\\/\s"])' + re.escape(job["base"]) + r'(\s|"|$)')
    for pid, line in _python_pids():
        if pid == os.getpid() or not pattern.search(line):
            continue
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            killed.append(pid)
        except Exception:
            pass
    pidf = job.get("pid")
    if pidf is not None:
        try:
            pidf.unlink()
        except OSError:
            pass
    return killed


def start(job) -> int | None:
    job["log"].parent.mkdir(parents=True, exist_ok=True)
    job["err"].parent.mkdir(parents=True, exist_ok=True)
    flags = 0x00000008 | 0x08000000          # DETACHED_PROCESS | CREATE_NO_WINDOW
    with open(job["log"], "a", encoding="utf-8") as out, \
            open(job["err"], "a", encoding="utf-8") as err:
        p = subprocess.Popen(job["cmd"], cwd=str(job["cwd"]),
                             stdout=out, stderr=err,
                             creationflags=flags, close_fds=True)
    if job.get("pid") is not None:
        try:
            job["pid"].write_text(str(p.pid), encoding="ascii")
        except OSError:
            pass
    return p.pid


def process_alive(job, pids) -> bool:
    """True when a running python process matches this job's script name."""
    if not pids:
        return True
    pattern = re.compile(r'(^|[\\/\s"])' + re.escape(job["base"]) + r'(\s|"|$)')
    for _pid, line in pids:
        if pattern.search(line):
            return True
    return False


def stuck_reason(job, pids=None) -> str | None:
    if pids is not None and not process_alive(job, pids):
        return "process missing"
    hb = job["hb"]
    if not hb.exists():
        return "heartbeat missing"
    a = age_s(hb)
    if a > job["stuck"]:
        return f"heartbeat {a / 60:.0f}m old"
    if job.get("bar") is not None:
        try:
            ts = float(json.loads(job["bar"].read_text(encoding="utf-8"))["ts"])
        except Exception:
            return None
        lag = time.time() - ts
        if lag > job["bar_max"]:
            return f"last bar {lag / 60:.0f}m behind"
    return None


def restart(name: str, job, reason: str) -> dict:
    killed = kill_job(job)
    new = start(job)
    print(f"  RESTART {name}: {reason} | killed {killed} | new pid {new}",
          flush=True)
    return {"name": name, "reason": reason, "killed": killed, "new": new}


def check(restart_jobs: bool = True) -> list:
    st = load_state()
    down = dict(st.get("down") or {})
    seen = []
    now = time.time()
    pids = _python_pids()
    for name, job in load_jobs().items():
        reason = stuck_reason(job, pids=pids)
        was_down = name in down
        row = {"name": name,
               "hb": round(age_s(job["hb"]) / 60, 1),
               "why": reason, "state": "DOWN" if reason else "OK"}
        seen.append(row)

        if reason:
            if not was_down:
                code = None if DRY else push(f"Scout Down: {name}", "Scout Down")
                down[name] = {"since": now, "reason": reason, "push": code,
                              "last_try": 0.0}
                print(f"  PUSH Scout Down: {name} ({code})", flush=True)
            last_try = float(down[name].get("last_try") or 0.0)
            if restart_jobs and job["restart"] and not DRY and now - last_try > RESTART_GAP:
                row["acted"] = restart(name, job, reason)
                down[name]["last_try"] = now
        else:
            if was_down:
                code = None if DRY else push(f"Scout Back: {name}", "Scout Back")
                down.pop(name, None)
                print(f"  PUSH Scout Back: {name} ({code})", flush=True)

    if not DRY:
        st["down"] = down
        save_state(st)
    return seen


def _book_state(key: str) -> dict:
    try:
        return json.loads((HERE / f"paper_{key.lower()}_state.json").read_text(encoding="utf-8"))
    except Exception:
        return {"balance": 1000.0, "contest": 1, "trades": 0, "passes": 0,
                "fails": 0, "record": [], "started": time.time()}


def _book_line(key: str, day: str | None) -> tuple:
    s = _book_state(key)
    rec = s.get("record") or []
    rows = [r for r in rec if day is None or str(r.get("at", ""))[:10] == day]
    wins = sum(1 for r in rows if float(r.get("net") or 0) > 0)
    net = sum(float(r.get("net") or 0) for r in rows)
    stale_rows = [r for r in rows if r.get("stale_min")]
    clean_rows = [r for r in rows if not r.get("stale_min")]
    net_stale = sum(float(r.get("net") or 0) for r in stale_rows)
    net_clean = net - net_stale
    totals_w = sum(1 for r in rec if float(r.get("net") or 0) > 0)
    totals_net = sum(float(r.get("net") or 0) for r in rec)
    mean = totals_net / len(rec) if rec else 0.0
    days = max(1, int((time.time() - float(s.get("started") or time.time())) // 86400) + 1)
    when = "today" if day else "since start"
    # Clean and stale are counted apart, so the clean record can be read alone.
    text = (f"Book {key}: {when} {len(rows)} trades ({len(clean_rows)} clean "
            f"${net_clean:+,.2f}, {len(stale_rows)} stale ${net_stale:+,.2f}) "
            f"{wins}W {len(rows)-wins}L net ${net:+,.2f} | all {len(rec)} trades "
            f"{totals_w}W {len(rec)-totals_w}L net ${totals_net:+,.2f} "
            f"book ${float(s.get('balance') or 0):,.2f} "
            f"contests {(s.get('passes') or 0)+(s.get('fails') or 0)} "
            f"{s.get('passes') or 0}P {s.get('fails') or 0}F mean ${mean:+,.2f} | {days} days")
    return text, {"day": day or "totals", "book": key, "trades": len(rows),
                  "wins": wins, "losses": len(rows) - wins, "net": round(net, 2),
                  "trades_clean": len(clean_rows),
                  "trades_stale": len(stale_rows),
                  "net_clean": round(net_clean, 2),
                  "net_stale": round(net_stale, 2),
                  "balance": round(float(s.get("balance") or 0), 2),
                  "contests": (s.get("passes") or 0) + (s.get("fails") or 0),
                  "passes": s.get("passes") or 0, "fails": s.get("fails") or 0,
                  "mean_per_trade": round(mean, 4)}


DAILY = HERE / "paper_daily.jsonl"


def books_summary() -> str:
    day = datetime.now(MST).date().isoformat()
    return chr(10).join(_book_line(k, day)[0] for k in ("A", "B", "C", "D", "E", "F"))


def daily_append(day: str) -> str | None:
    """Append one day once. A day that already has a line is never rewritten."""
    try:
        for line in open(DAILY, encoding="utf-8"):
            row = json.loads(line)
            if row.get("day") == day:
                return None
    except OSError:
        pass
    lines = []
    for key in ("A", "B", "C", "D", "E", "F"):
        _text, row = _book_line(key, day)
        lines.append(json.dumps(row))
    with open(DAILY, "a", encoding="utf-8") as fh:
        fh.write(chr(10).join(lines) + chr(10))
    return chr(10).join(lines)


def maybe_summary() -> None:
    now = datetime.now(MST)
    st = load_state()
    day = now.date().isoformat()
    if now.hour >= 8 and st.get("summary_day") != day:
        yday = (now.date() - timedelta(days=1)).isoformat()
        text = None
        try:
            text = daily_append(yday)
        except Exception as exc:
            print("  daily append failed:", exc)
        # NO daily summary push (Dec 11): the record is the file, not the phone.
        st["summary_day"] = day
        save_state(st)
        print(f"  DAILY APPEND {yday}: {'written' if text else 'already there'}",
              flush=True)


def beat() -> None:
    try:
        HB.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def main() -> None:
    global DRY, CONFIG
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true",
                    help="report only: no restart, no push, no state change")
    ap.add_argument("--config", default="")
    a = ap.parse_args()
    if a.config:
        CONFIG = Path(a.config)
    DRY = bool(a.dry_run)
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass

    while True:
        beat()
        seen = check()
        if not DRY:
            maybe_summary()
        print(f"[{datetime.now(MST):%H:%M:%S}] " + " ".join(
            f"{s['name']}={s['hb']}m" + (f"({s['why']})" if s["why"] else "")
            for s in seen), flush=True)
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
