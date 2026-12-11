"""watchdog_jobs.py — keep the collector and the paper book alive (Dec 11).

Every minute it checks a heartbeat file for each job. A job that stops writing
for 3 minutes is restarted. A job that misses a full hour sends ONE alert
titled "Scout Down" (once an hour, not once a minute).

It also sends ONE daily summary at 08:00 Denver time, titled "Scout Paper".

Usage: python watchdog_jobs.py --loop     (or --once for one check)
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
PY = sys.executable
HERE = Path(__file__).resolve().parent
JOBS = {
    "collector": {"cmd": [PY, "collect_1m.py", "--loop"],
                  "hb": HERE / "logs" / "collect_1m.hb",
                  "log": HERE / "logs" / "collect_1m.log"},
    "paper": {"cmd": [PY, "wick_paper.py", "--loop"],
              "hb": HERE / "logs" / "wick_paper.hb",
              "log": HERE / "logs" / "wick_paper.log"},
}
STATE = HERE / "watchdog_state.json"


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"alerted": {}, "summary_day": ""}


def save_state(s):
    tmp = str(STATE) + ".tmp"
    Path(tmp).write_text(json.dumps(s, indent=1), encoding="utf-8")
    Path(tmp).replace(STATE)


def push(text: str, title: str) -> int | str | None:
    import urllib.request
    try:
        topic = open(HERE / "push_topic.txt", encoding="utf-8").read().strip()
    except Exception:
        return None
    if not topic:
        return None
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=str(text).encode("utf-8"),
        headers={"Title": title, "Priority": "high"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            code = r.status
    except Exception as exc:
        code = f"error: {exc}"
    try:
        with open(HERE / "watchdog_push.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now(MST).isoformat(),
                                 "title": title, "text": text,
                                 "http": code}) + "\n")
    except OSError:
        pass
    return code


def age_s(path: Path) -> float:
    try:
        return time.time() - path.stat().st_mtime
    except OSError:
        return 1e9


def start(name: str) -> None:
    j = JOBS[name]
    log = open(j["log"], "a", encoding="utf-8")
    flags = 0x00000008 | 0x08000000          # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen(j["cmd"], cwd=str(HERE), stdout=log, stderr=log,
                     creationflags=flags, close_fds=True)
    print(f"  restarted {name}")


def check(restart: bool = True) -> dict:
    st = load_state()
    out = {}
    for name, j in JOBS.items():
        a = age_s(j["hb"])
        out[name] = a
        if a > 90 and restart:
            start(name)
        if a > 3600:
            last = st["alerted"].get(name, 0)
            if time.time() - last > 3600:
                code = push(f"Scout Down: {name}", "Scout Down")
                st["alerted"][name] = time.time()
                print(f"  ALERT Scout Down: {name} ({code})")
    save_state(st)
    return out


def summary_text() -> str:
    try:
        s = json.loads((HERE / "wick_paper_state.json").read_text(encoding="utf-8"))
    except Exception:
        s = {"balance": 1000.0, "contest": 1, "passes": 0, "fails": 0,
             "trades": 0, "open": None}
    today = datetime.now(MST).date().isoformat()
    t_today = 0
    try:
        for line in open(HERE / "wick_paper.jsonl", encoding="utf-8"):
            row = json.loads(line)
            if row.get("event") == "exit" and str(row.get("at", ""))[:10] == today:
                t_today += 1
    except Exception:
        pass
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{HERE/'ohlcv_cache.db'}?mode=ro", uri=True)
        mx = con.execute("select max(ts) from ohlcv1m").fetchone()[0]
        con.close()
        fresh = (time.time() - mx) < 5400
    except Exception:
        fresh = False
    op = s.get("open")
    op_txt = (f"{op['pair']} at {op['entry']}" if op else "none")
    # THE RECORD, NOT A STORY (Dec 11): entries, wins, losses and net for
    # today and for the day before. Counted from the closed trades in the
    # state file, so a restart cannot change the number.
    yday = (datetime.now(MST).date() - timedelta(days=1)).isoformat()
    def _day(day):
        rows = [r for r in (s.get("record") or [])
                if str(r.get("at", ""))[:10] == day]
        wins = sum(1 for r in rows if float(r.get("net") or 0) > 0)
        return (len(rows), wins, len(rows) - wins,
                sum(float(r.get("net") or 0) for r in rows))
    te, tw, tl, tn = _day(today)
    ye, yw, yl, yn = _day(yday)
    return (f"Balance ${s.get('balance', 0):,.2f} | contests {s.get('contest', 1)} | "
            f"passes {s.get('passes', 0)} | fails {s.get('fails', 0)} | "
            f"today {te} entries {tw}W {tl}L net ${tn:+,.2f} | "
            f"yesterday {ye} entries {yw}W {yl}L net ${yn:+,.2f} | "
            f"all time {s.get('trades', 0)} | open {op_txt} | "
            f"collector {'current' if fresh else 'STALE'}")


def maybe_summary() -> None:
    now = datetime.now(MST)
    st = load_state()
    day = now.date().isoformat()
    if now.hour >= 8 and st.get("summary_day") != day:
        yday = (now.date() - timedelta(days=1)).isoformat()
        try:
            daily_append(yday)
        except Exception as exc:
            print("  daily append failed:", exc)
        # NO daily summary push (Dec 11): the record is the file, not the phone.
        code = None
        st["summary_day"] = day
        save_state(st)
        print(f"  DAILY SUMMARY ({code}): {text}")


# ── TWO PAPER BOOKS (Dec 11) ─────────────────────────────────────────
# A is Anthony's wick, B is big moves. Each keeps its own state file. The
# daily record is APPEND ONLY: one line per book per day, written once at
# 08:00, and a day that already has a line is never rewritten.
DAILY = HERE / "paper_daily.jsonl"


def _book_state(key: str) -> dict:
    try:
        return json.loads((HERE / f"paper_{key.lower()}_state.json").read_text(encoding="utf-8"))
    except Exception:
        return {"balance": 1000.0, "contest": 1, "trades": 0, "passes": 0,
                "fails": 0, "record": [], "started": time.time()}


def _book_line(key: str, day: str | None) -> tuple[str, dict]:
    s = _book_state(key)
    rec = s.get("record") or []
    rows = [r for r in rec if day is None or str(r.get("at", ""))[:10] == day]
    wins = sum(1 for r in rows if float(r.get("net") or 0) > 0)
    net = sum(float(r.get("net") or 0) for r in rows)
    totals_w = sum(1 for r in rec if float(r.get("net") or 0) > 0)
    totals_net = sum(float(r.get("net") or 0) for r in rec)
    mean = totals_net / len(rec) if rec else 0.0
    days = max(1, int((time.time() - float(s.get("started") or time.time())) // 86400) + 1)
    when = "today" if day else "since start"
    text = (f"Book {key}: {when} {len(rows)} trades {wins}W {len(rows)-wins}L "
            f"net ${net:+,.2f} | all {len(rec)} trades {totals_w}W {len(rec)-totals_w}L "
            f"net ${totals_net:+,.2f} book ${float(s.get('balance') or 0):,.2f} "
            f"contests {(s.get('passes') or 0)+(s.get('fails') or 0)} "
            f"{s.get('passes') or 0}P {s.get('fails') or 0}F mean ${mean:+,.2f} | {days} days")
    return text, {"day": day or "totals", "book": key, "trades": len(rows),
                  "wins": wins, "losses": len(rows) - wins, "net": round(net, 2),
                  "balance": round(float(s.get("balance") or 0), 2),
                  "contests": (s.get("passes") or 0) + (s.get("fails") or 0),
                  "passes": s.get("passes") or 0, "fails": s.get("fails") or 0,
                  "mean_per_trade": round(mean, 4)}


def books_summary() -> str:
    day = datetime.now(MST).date().isoformat()
    a, _ = _book_line("A", day)
    b, _ = _book_line("B", day)
    st_a = _book_state("A")
    days = max(1, int((time.time() - float(st_a.get("started") or time.time())) // 86400) + 1)
    return a + chr(10) + b + chr(10) + f"Days running: {days}"


def daily_append(day: str) -> str | None:
    """Append yesterday once. A day that already has a line is never rewritten."""
    try:
        for line in open(DAILY, encoding="utf-8"):
            row = json.loads(line)
            if row.get("day") == day:
                return None
    except OSError:
        pass
    lines = []
    for key in ("A", "B", "C"):
        _text, row = _book_line(key, day)
        lines.append(json.dumps(row))
    with open(DAILY, "a", encoding="utf-8") as fh:
        fh.write(chr(10).join(lines) + chr(10))
    return chr(10).join(lines)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    while True:
        ages = check()
        maybe_summary()
        print(f"[{datetime.now(MST):%H:%M}] " +
              " ".join(f"{k}={v/60:.1f}m" for k, v in ages.items()), flush=True)
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
