"""Third waiter: runs the Round 10 search on the 8.7-month back tape.

It fires ONLY when logs/chain_back.done appears (the back tape whole and the
first waiter finished). It runs, with the same fixed search grid and
thresholds as the front tape:

    python round10.py back 0
    python round10.py back 1
    python round10.py back 2

Each run itself checks harmony_back.ready() and refuses a partial tape. It
writes round10_back_s{0,1,2}.json (and _entries.npz), logs/round10_back.log,
logs/chain_round10.hb (heartbeat) and logs/chain_round10.done. It does not
touch the collector, waiter 1, waiter 2, or the shadow logger.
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
LOG = LOGS / "chain_round10.log"
HB = LOGS / "chain_round10.hb"
DONE = LOGS / "chain_round10.done"
RUNLOG = LOGS / "round10_back.log"


def say(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def main():
    LOGS.mkdir(exist_ok=True)
    if DONE.exists():
        say("already done (logs/chain_round10.done exists); exiting")
        return 0
    say("waiter 3 started: waiting for logs/chain_back.done; nothing runs "
        "before that file appears")
    last_log = 0.0
    while True:
        exists = WAIT_FOR.exists()
        try:
            HB.write_text(json.dumps(dict(
                at=time.time(), waiting_for=str(WAIT_FOR), present=exists)),
                encoding="utf-8")
            if time.time() - last_log >= 1800 and not exists:
                last_log = time.time()
        except OSError:
            pass
        now = time.time()
        if now - last_log >= 1800 and not exists:
            last_log = now
            say("waiting: logs/chain_back.done not present; nothing runs "
                "before it appears")
        if exists:
            break
        time.sleep(60)

    say("logs/chain_back.done appeared: starting the Round 10 back-tape "
        "search, shifts 0, 1, 2")
    rcs = {}
    for s in (0, 1, 2):
        say(f"running round10.py back {s}")
        with open(RUNLOG, "a", encoding="utf-8") as fh:
            fh.write(f"\n=== {datetime.now(timezone.utc).isoformat()} "
                     f"round10.py back {s} ===\n")
            fh.flush()
            rc = subprocess.call(
                [sys.executable, "-u", str(HERE / "round10.py"), "back", str(s)],
                cwd=str(HERE), stdout=fh, stderr=subprocess.STDOUT)
        rcs[str(s)] = rc
        say(f"round10.py back {s} finished rc={rc}")
    DONE.write_text(json.dumps(dict(
        finished_at=datetime.now(timezone.utc).isoformat(), rcs=rcs,
        files=[f"round10_back_s{s}.json" for s in (0, 1, 2)])), encoding="utf-8")
    say("all three back-tape shifts finished; wrote logs/chain_round10.done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
