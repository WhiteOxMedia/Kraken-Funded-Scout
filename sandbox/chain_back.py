"""Background waiter: when sandbox/prints_back.db is whole (all 13 coins done
and each covering 1 Jan - 21 Sep 2026), run harmony_back.py by itself and
then the Round-7 volatility-scaled best row on the back tape for start shifts
0, 1 and 2 days.

Polls the pcursor table every 60 s. Writes:
  logs/chain_back.log          this waiter's log (progress, alerts, run output)
  logs/chain_back.hb           heartbeat (time, ready, collector cursor)
  logs/collector_alert.txt     written if the collector looks dead (no cursor
                               update for more than 10 minutes while not done)
  logs/harmony_back.log        output of harmony_back.py
  logs/chain_back.done         written when everything finished
  harmony_back_shift{0,1,2}.json, round4_table_back_s{0,1,2}.json,
  volscale_back_s{0,1,2}.json  the results files

Never runs on a partial tape: ready() in harmony_back.py checks all 13 coins.
Reads prints_back.db read-only. Starts nothing else.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harmony_back as hb          # noqa: E402

LOG = HERE / "logs" / "chain_back.log"
LOG.parent.mkdir(exist_ok=True)
HB = HERE / "logs" / "chain_back.hb"
ALERT = HERE / "logs" / "collector_alert.txt"
DONE = HERE / "logs" / "chain_back.done"


def say(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def cursor_health():
    """(total_calls, newest_update_age_s, done_count, next_dates)."""
    try:
        con = sqlite3.connect(f"file:{hb.BACK_DB.as_posix()}?mode=ro", uri=True)
        rows = con.execute("SELECT pair, next_ns, calls, done, updated "
                           "FROM pcursor").fetchall()
        con.close()
    except sqlite3.Error:
        return 0, None, 0, []
    calls = sum(int(r[2] or 0) for r in rows)
    done = sum(1 for r in rows if r[3])
    ages = []
    for r in rows:
        try:
            t = datetime.fromisoformat(r[4]).timestamp()
            ages.append(time.time() - t)
        except (TypeError, ValueError):
            pass
    age = min(ages) if ages else None
    dates = []
    for r in rows:
        try:
            dates.append(datetime.fromtimestamp(r[1] / 1e9, timezone.utc)
                         .strftime("%Y-%m-%d"))
        except (TypeError, ValueError, OverflowError):
            pass
    return calls, age, done, dates


def main():
    say("waiter started: polling prints_back.db pcursor; harmony_back.py will "
        "run only when all 13 coins are done and cover 1 Jan - 21 Sep 2026")
    last_log = 0.0
    while True:
        ok, rep = hb.ready()
        calls, age, done, dates = cursor_health()
        try:
            HB.write_text(json.dumps(dict(
                at=time.time(), ready=ok, calls=calls, done=done,
                newest_update_age_s=age, next_min=min(dates) if dates else None,
                next_max=max(dates) if dates else None)), encoding="utf-8")
        except OSError:
            pass
        if not ok and age is not None and age > 600:
            msg = (f"COLLECTOR ALERT: newest pcursor update is {int(age)}s old "
                   f"at {done} of 13 done; the collector may have died")
            if not ALERT.exists() or time.time() - ALERT.stat().st_mtime > 1800:
                say(msg)
                try:
                    ALERT.write_text(
                        f"{datetime.now(timezone.utc).isoformat()} {msg}\n"
                        "Restart with: python sandbox/printcollect_back.py "
                        "(detached or background), it resumes from its cursor.\n",
                        encoding="utf-8")
                except OSError:
                    pass
        now = time.time()
        if now - last_log >= 1800 or ok:
            last_log = now
            say(f"waiting: ready={ok} done={done}/13 calls={calls} "
                f"cursors {min(dates) if dates else '-'} .. "
                f"{max(dates) if dates else '-'} update_age="
                f"{None if age is None else int(age)}s")
        if ok:
            break
        time.sleep(60)

    say("prints_back.db is WHOLE: starting harmony_back.py")
    with open(HERE / "logs" / "harmony_back.log", "w", encoding="utf-8") as fh:
        rc = subprocess.call([sys.executable, "-u", str(HERE / "harmony_back.py")],
                             cwd=str(HERE), stdout=fh, stderr=subprocess.STDOUT)
    say(f"harmony_back.py finished rc={rc}")
    say("now the volatility-scaled best row, shifts 0,1,2")
    for s in (0, 1, 2):
        say(f"running volscale.py back {s}")
        rc2 = subprocess.call([sys.executable, "-u", str(HERE / "volscale.py"),
                               "back", str(s)], cwd=str(HERE))
        say(f"volscale.py back {s} finished rc={rc2}")
    DONE.write_text(json.dumps(dict(
        finished_at=datetime.now(timezone.utc).isoformat(),
        files=["harmony_back_shift0.json", "harmony_back_shift1.json",
               "harmony_back_shift2.json", "round4_table_back_s0.json",
               "round4_table_back_s1.json", "round4_table_back_s2.json",
               "volscale_back_s0.json", "volscale_back_s1.json",
               "volscale_back_s2.json"])), encoding="utf-8")
    say("all back-tape runs finished; wrote logs/chain_back.done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
