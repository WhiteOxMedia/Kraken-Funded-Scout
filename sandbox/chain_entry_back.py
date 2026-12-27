"""Second waiter: fires ONLY when logs/chain_back.done appears.

It never runs before that file exists. When it appears (the first waiter has
finished harmony_back.py and the Round-7 best row on the whole back tape), it
runs the three registered Round-9 rows on 1 Jan - 21 Sep 2026 with start
shifts 0, 1, 2 days:

    python entry_back.py 0
    python entry_back.py 1
    python entry_back.py 2

Writes entry_back_s{0,1,2}.json, logs/chain_entry.log, logs/chain_entry.hb
(heartbeat) and logs/chain_entry.done. Does not touch the collector, the
first waiter, or any of their files.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGS = HERE / "logs"
WAIT_FOR = LOGS / "chain_back.done"
LOG = LOGS / "chain_entry.log"
HB = LOGS / "chain_entry.hb"
DONE = LOGS / "chain_entry.done"


def say(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def main():
    LOGS.mkdir(exist_ok=True)
    if DONE.exists():
        say("already done (logs/chain_entry.done exists); exiting")
        return 0
    say("waiter 2 started: waiting for logs/chain_back.done; nothing runs before "
        "that file appears")
    last_log = 0.0
    while True:
        exists = WAIT_FOR.exists()
        try:
            HB.write_text(json.dumps(dict(
                at=time.time(), waiting_for=str(WAIT_FOR), present=exists)),
                encoding="utf-8")
        except OSError:
            pass
        now = time.time()
        if now - last_log >= 1800 and not exists:
            last_log = now
            say("waiting: logs/chain_back.done not present; nothing runs before it appears")
        if exists:
            break
        time.sleep(60)

    say("logs/chain_back.done appeared: starting the three registered rows, "
        "shifts 0, 1, 2")
    rcs = {}
    for s in (0, 1, 2):
        say(f"running entry_back.py {s}")
        rc = subprocess.call([sys.executable, "-u", str(HERE / "entry_back.py"),
                              str(s)], cwd=str(HERE))
        rcs[str(s)] = rc
        say(f"entry_back.py {s} finished rc={rc}")
    DONE.write_text(json.dumps(dict(
        finished_at=datetime.now(timezone.utc).isoformat(), rcs=rcs,
        files=[f"entry_back_s{s}.json" for s in (0, 1, 2)])), encoding="utf-8")
    say("all three shifts finished; wrote logs/chain_entry.done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
