"""Second print collector: the months before September 2026, same 13 coins.

Writes ONLY to sandbox/prints_back.db (own prints table and own pcursor).
Does not touch sandbox/prints.db, sandbox.db, the live Scout or H1's files.
No gate and no heartbeat wait: the 1-minute backfill is finished, so this
collector runs on its own cursor at 1.4 s per call.

Window: 1 Jan 2026 00:00 UTC -> 21 Sep 2026 00:00 UTC (about 8.7 months).

Usage:
    python sandbox/printcollect_back.py --status
    python sandbox/printcollect_back.py --calls 200
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import prints as pstore

ROOT = Path(__file__).resolve().parent
DB = ROOT / "prints_back.db"
API = "https://api.kraken.com/0/public/Trades"
RATE_S = 1.4
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 9, 21, tzinfo=timezone.utc)

PAIRS = [("XRPUSD", "XRPUSD"), ("SOLUSD", "SOLUSD"), ("HYPEUSD", "HYPEUSD"),
         ("SUIUSD", "SUIUSD"), ("AVAXUSD", "AVAXUSD"), ("UNIUSD", "UNIUSD"),
         ("ADAUSD", "ADAUSD"), ("NEARUSD", "NEARUSD"), ("TAOUSD", "TAOUSD"),
         ("TRXUSD", "TRXUSD"), ("BTCUSD", "XBTUSD"), ("ETHUSD", "ETHUSD"),
         ("ZECUSD", "ZECUSD")]

SCHEMA = """
CREATE TABLE IF NOT EXISTS pcursor (
    pair TEXT PRIMARY KEY, next_ns INTEGER NOT NULL, calls INTEGER DEFAULT 0,
    done INTEGER DEFAULT 0, updated TEXT
);
"""


def con():
    c = sqlite3.connect(DB, timeout=60)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(pstore.SCHEMA)
    c.executescript(SCHEMA)
    return c


def status():
    c = con()
    print("back window: 13 coins, 1 Jan 2026 - 21 Sep 2026, writes prints_back.db")
    tot = c.execute("SELECT count(*) FROM prints").fetchone()[0]
    print(f"stored prints: {tot:,}")
    done = 0
    for pair, wire in PAIRS:
        r = c.execute("SELECT next_ns, calls, done FROM pcursor WHERE pair=?",
                      (pair,)).fetchone()
        n = c.execute("SELECT count(*) FROM prints WHERE pair=?",
                      (pair,)).fetchone()[0]
        if not r:
            print(f"  {pair:<9} stored {n:>9,}  not started")
        else:
            d = datetime.fromtimestamp(r[0] / 1e9, timezone.utc)
            done += int(r[2] == 1)
            print(f"  {pair:<9} stored {n:>9,}  at {d:%Y-%m-%d %H:%M}  "
                  f"calls {r[1]}  done {r[2]}")
    print(f"cursors done: {done} of {len(PAIRS)}")
    c.close()


def run(max_calls: int | None):
    c = con()
    calls = 0
    start_ns0 = int(START.timestamp() * 1e9)
    end_ns = int(END.timestamp() * 1e9)
    for pair, wire in PAIRS:
        row = c.execute("SELECT next_ns, calls, done FROM pcursor WHERE pair=?",
                        (pair,)).fetchone()
        start = row[0] if row else start_ns0
        if row and row[2]:
            continue
        if not row:
            c.execute("INSERT INTO pcursor(pair,next_ns,calls,done,updated) "
                      "VALUES (?,?,0,0,?)",
                      (pair, start, datetime.now(timezone.utc).isoformat()))
            c.commit()
        while start < end_ns:
            if max_calls is not None and calls >= max_calls:
                c.close()
                print(f"chunk stop: {calls} calls", flush=True)
                return
            url = f"{API}?pair={wire}&since={start}&count=1000"
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "scout-sandbox/prints-back"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    doc = json.loads(r.read().decode())
                if doc.get("error"):
                    raise RuntimeError(str(doc["error"]))
            except Exception as exc:  # noqa: BLE001
                print(f"{pair}: {exc}; pausing 15s", flush=True)
                time.sleep(15)
                continue
            res = doc["result"]
            key = next((k for k in res if k != "last"), None)
            trades = res.get(key) or []
            nxt = int(res.get("last") or start)
            rows = []
            for t in trades:
                try:
                    rows.append((pair, int(round(float(t[2]) * 1e6)),
                                 float(t[0]), float(t[1]), str(t[3])))
                except (TypeError, ValueError, IndexError):
                    continue
            if rows:
                c.executemany("INSERT OR IGNORE INTO prints VALUES (?,?,?,?,?)",
                              rows)
            if not trades:
                nxt = min(nxt + 3_600 * 1_000_000_000, end_ns)
            calls += 1
            c.execute("UPDATE pcursor SET next_ns=?, calls=calls+1, updated=? "
                      "WHERE pair=?", (nxt,
                                       datetime.now(timezone.utc).isoformat(),
                                       pair))
            c.commit()
            if calls % 25 == 0:
                d = datetime.fromtimestamp(nxt / 1e9, timezone.utc)
                print(f"{calls:5d} calls | {pair:<9} at {d:%m-%d %H:%M} | "
                      f"{len(rows)} prints", flush=True)
            start = nxt
            time.sleep(RATE_S)
        c.execute("UPDATE pcursor SET done=1 WHERE pair=?", (pair,))
        c.commit()
    c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--calls", type=int, default=None)
    a = ap.parse_args()
    if a.status:
        status()
    else:
        run(a.calls)


if __name__ == "__main__":
    main()
