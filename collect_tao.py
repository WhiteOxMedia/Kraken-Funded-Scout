"""collect_tao.py — keep Kraken's 1-minute TAOUSD bars current.

TAOUSD is one of the 13 plan coins, but it was in neither pairs40.json nor
collect_new_coins.py, so ohlcv1m had no TAOUSD rows.  This small sidecar
writes only TAOUSD to the same ohlcv_cache.db / ohlcv1m table, on its own
heartbeat and log, without touching the running collectors.

Usage:
    python collect_tao.py --once
    python collect_tao.py --loop
"""
import argparse
import json
import os
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "ohlcv_cache.db"
PIDFILE = ROOT / "collect_tao.pid"
HB = ROOT / "logs" / "collect_tao.hb"
LOG = ROOT / "logs" / "collect_tao.log"
PAIR = "TAOUSD"
WIRE = "TAOUSD"


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def fetch():
    url = (f"https://api.kraken.com/0/public/OHLC?pair={WIRE}&interval=1")
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout/tao-1m"})
    with urllib.request.urlopen(req, timeout=25) as r:
        doc = json.loads(r.read().decode())
    if doc.get("error"):
        raise RuntimeError(str(doc["error"]))
    res = doc.get("result") or {}
    key = next(k for k in res if k != "last")
    out = []
    for x in res[key]:
        try:
            out.append((PAIR, int(x[0]), float(x[1]), float(x[2]),
                        float(x[3]), float(x[4]),
                        float(x[6]) if len(x) > 6 else 0.0))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def collect_once(verbose=True):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
                "open real, high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    added = 0
    last_ts = None
    try:
        row = con.execute("select max(ts) from ohlcv1m where pair=?",
                          (PAIR,)).fetchone()
        since = (row[0] // 60 - 1) if row and row[0] else None
        bars = fetch()
        bars = [b for b in bars if since is None or b[1] // 60 >= since]
        for attempt in range(4):
            try:
                before = con.total_changes
                con.executemany(
                    "insert or ignore into ohlcv1m values (?,?,?,?,?,?,?)",
                    bars)
                con.commit()
                added = con.total_changes - before
                break
            except sqlite3.OperationalError as exc:
                try:
                    con.rollback()
                except Exception:
                    pass
                if attempt == 3 or "locked" not in str(exc).lower():
                    raise
                time.sleep(1.0 * (attempt + 1))
        row = con.execute("select max(ts), count(*) from ohlcv1m where pair=?",
                          (PAIR,)).fetchone()
        last_ts = row[0]
        if verbose:
            newest = (datetime.fromtimestamp(last_ts, timezone.utc)
                      .strftime("%Y-%m-%d %H:%M") if last_ts else "-")
            log(f"{PAIR}: {len(bars)} fetched, {added} new, "
                f"{row[1]} stored, newest {newest}")
    finally:
        con.close()
        try:
            HB.parent.mkdir(parents=True, exist_ok=True)
            HB.write_text(str(time.time()), encoding="utf-8")
        except OSError:
            pass
    return added


def _claim_pid():
    try:
        old = int(PIDFILE.read_text().strip())
        if old:
            out = os.popen(f'tasklist /FI "PID eq {old}" /NH').read().lower()
            # Only a live PYTHON on that pid is a collector (recycled pids on
            # other programs are stale locks, not a running collector).
            if str(old) in out and "python" in out:
                log(f"another TAO collector is running (pid {old}); exit")
                return False
    except Exception:
        pass
    PIDFILE.write_text(str(os.getpid()))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    if args.once:
        collect_once()
        return
    if not _claim_pid():
        return
    while True:
        try:
            collect_once()
        except Exception as exc:
            log(f"{PAIR}: pass failed ({exc})")
            try:
                HB.parent.mkdir(parents=True, exist_ok=True)
                HB.write_text(str(time.time()), encoding="utf-8")
            except OSError:
                pass
        for _ in range(2):
            time.sleep(30)
            try:
                HB.write_text(str(time.time()), encoding="utf-8")
            except OSError:
                pass


if __name__ == "__main__":
    main()
