"""Pull Kraken prints for the 13 sandbox coins, without stalling the backfill.

NOT started yet. It waits for the 1-minute backfill to pass 1 October and then
runs at a slower rate than the backfill, so it can never starve it.

Cost, measured before spending it:
  13 coins x 21 Sep - 30 Nov (71 days) at ~94 calls per coin-day  = ~6,700 calls
  That is ~2.5 hours at 0.75 calls/s. The 21 Sep - 30 Sep slice alone
  (10 days, 13 coins) is ~1,200 calls, about 27 minutes. That first slice is
  what I will spend first, because it is the thinning month that our print
  tapes do not cover yet.

Guards:
  * it writes only into sandbox/prints.db, never sandbox.db;
  * it reads the backfill cursor and refuses to start until that cursor is
    past 2026-10-01 00:00 UTC;
  * RATE_S = 1.4 s per call, slower than the backfill's 1.0 s, so the backfill
    keeps priority on the public rate limit;
  * it pauses 60 s if the backfill heartbeat file is older than 10 minutes,
    so a stall on our side is visible and we yield.

Usage:
    python sandbox/printcollect.py --status
    python sandbox/printcollect.py --calls 200       run a chunk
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
SB = ROOT / "sandbox.db"
HB = ROOT / "logs" / "backfill.hb"
API = "https://api.kraken.com/0/public/Trades"
RATE_S = 1.4
GATE_NS = int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp() * 1e9)
START = datetime(2026, 9, 21, tzinfo=timezone.utc)
END = datetime(2026, 11, 30, tzinfo=timezone.utc)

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
    c = sqlite3.connect(pstore.DB, timeout=60)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    return c


def backfill_cursor():
    c = sqlite3.connect(f"file:{SB.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        v = c.execute("SELECT min(next_since_ns) FROM cursor").fetchone()[0]
    finally:
        c.close()
    return v


def gate_ok() -> tuple[bool, str]:
    v = backfill_cursor()
    if v is None:
        return False, "no backfill cursor"
    d = datetime.fromtimestamp(v / 1e9, timezone.utc)
    if v < GATE_NS:
        return False, f"backfill cursor is {d:%Y-%m-%d %H:%M}, waiting for 1 Oct"
    return True, f"backfill cursor is {d:%Y-%m-%d %H:%M}"


def heartbeat_age():
    if not HB.exists():
        return None
    return time.time() - float(HB.read_text().strip() or 0)


def status():
    c = con()
    print("plan: 13 coins, 21 Sep - 30 Nov 2026, ~6,700 calls, ~2.5 h")
    ok, why = gate_ok()
    print("gate:", "OPEN" if ok else "closed", "-", why)
    hb = heartbeat_age()
    print("backfill heartbeat:", "missing" if hb is None else f"{hb:.0f}s old")
    for pair, wire in PAIRS:
        r = c.execute("SELECT next_ns, calls, done FROM pcursor WHERE pair=?",
                      (pair,)).fetchone()
        n = c.execute("SELECT count(*) FROM prints WHERE pair=?", (pair,)).fetchone()[0]
        if not r:
            print(f"  {pair:<9} stored {n:>9,}  not started")
        else:
            d = datetime.fromtimestamp(r[0] / 1e9, timezone.utc)
            print(f"  {pair:<9} stored {n:>9,}  at {d:%Y-%m-%d %H:%M}  "
                  f"calls {r[1]}  done {r[2]}")
    c.close()


def run(max_calls: int | None):
    ok, why = gate_ok()
    if not ok:
        print("refusing to start:", why)
        return
    c = con()
    calls = 0
    for pair, wire in PAIRS:
        row = c.execute("SELECT next_ns, calls, done FROM pcursor WHERE pair=?",
                        (pair,)).fetchone()
        start = row[0] if row else int(START.timestamp() * 1e9)
        done = row[2] if row else 0
        if done:
            continue
        if not row:
            c.execute("INSERT INTO pcursor(pair,next_ns,calls,done,updated) "
                      "VALUES (?,?,0,0,?)", (pair, start,
                                             datetime.now(timezone.utc).isoformat()))
        end_ns = int(END.timestamp() * 1e9)
        while start < end_ns:
            if max_calls is not None and calls >= max_calls:
                c.close()
                print(f"chunk stop: {calls} calls")
                return
            hb = heartbeat_age()
            if hb is not None and hb > 600:
                print("backfill heartbeat is stale, pausing 60s to yield")
                time.sleep(60)
            url = f"{API}?pair={wire}&since={start}&count=1000"
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "scout-sandbox/prints"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    doc = json.loads(r.read().decode())
                if doc.get("error"):
                    raise RuntimeError(str(doc["error"]))
            except Exception as exc:  # noqa: BLE001
                print(f"{pair}: {exc}; pausing 15s")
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
                      "WHERE pair=?", (nxt, datetime.now(timezone.utc).isoformat(),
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
    ap.add_argument("--wait", action="store_true",
                    help="wait for the gate, then run the whole window")
    a = ap.parse_args()
    if a.status:
        status()
    elif a.wait:
        while True:
            ok, why = gate_ok()
            if ok:
                print(f"gate OPEN ({why}); starting collection", flush=True)
                break
            print(f"waiting: {why}", flush=True)
            time.sleep(300)
        run(a.calls)
    else:
        run(a.calls)


if __name__ == "__main__":
    main()
