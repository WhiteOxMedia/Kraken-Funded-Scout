"""Finish the back print tape faster.

Same database, schema, window and pair list as printcollect_back.py. It reads
the existing pcursor, splits each unfinished pair's remaining time range into
several fetch segments, fetches pages in parallel, and writes all prints through
one SQLite writer. It does not touch prints.db or the live Scout files.

Usage:
    python sandbox/printcollect_back_fast.py
    python sandbox/printcollect_back_fast.py --rate 0.02
"""
from __future__ import annotations

import argparse
import json
import queue
import sqlite3
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import printcollect_back as pb

ROOT = Path(__file__).resolve().parent
DB = ROOT / "prints_back.db"
API = "https://api.kraken.com/0/public/Trades"

# More segments for the high-print coins.
SEGMENTS = {
    "BTCUSD": 6,
    "ETHUSD": 4,
    "ZECUSD": 3,
    "TAOUSD": 2,
    "TRXUSD": 1,
    "NEARUSD": 1,
}
DEFAULT_SEGMENTS = 1


def fetch_segment(pair, wire, seg_start, seg_end, rate, outq, seg_id):
    cur = int(seg_start)
    end = int(seg_end)
    calls = 0
    while cur < end:
        url = f"{API}?pair={wire}&since={cur}&count=1000"
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "scout-sandbox/prints-back"})
            with urllib.request.urlopen(req, timeout=30) as r:
                doc = json.loads(r.read().decode())
            if doc.get("error"):
                raise RuntimeError(str(doc["error"]))
        except Exception as exc:  # noqa: BLE001
            print(f"{pair} seg {seg_id}: {exc}; pause 8s", flush=True)
            time.sleep(8)
            continue
        res = doc["result"]
        key = next((k for k in res if k != "last"), None)
        trades = res.get(key) or []
        nxt = int(res.get("last") or cur)
        rows = []
        for t in trades:
            try:
                rows.append((pair, int(round(float(t[2]) * 1e6)),
                             float(t[0]), float(t[1]), str(t[3])))
            except (TypeError, ValueError, IndexError):
                continue
        if not trades:
            nxt = min(nxt + 3_600 * 1_000_000_000, end)
        if nxt <= cur:
            nxt = min(cur + 3_600 * 1_000_000_000, end)
        calls += 1
        outq.put(("data", pair, rows, calls, seg_id))
        cur = nxt
        if rate > 0:
            time.sleep(rate)
    outq.put(("done", pair, seg_id, calls))


def status_text(conn, done_pairs):
    rows = conn.execute(
        "SELECT pair, count(*) FROM prints GROUP BY pair ORDER BY pair").fetchall()
    counts = dict(rows)
    parts = []
    for p, _ in pb.PAIRS:
        parts.append(f"{p}:{counts.get(p, 0):,}")
    return " ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate", type=float, default=0.02,
                    help="sleep seconds between pages in each worker")
    ap.add_argument("--out", default="logs/printcollect_back_fast.log")
    args = ap.parse_args()

    conn = pb.con()
    conn.execute("PRAGMA synchronous=NORMAL")
    start_ns0 = int(pb.START.timestamp() * 1e9)
    end_ns = int(pb.END.timestamp() * 1e9)

    jobs = []
    seg_counts = {}
    for pair, wire in pb.PAIRS:
        row = conn.execute(
            "SELECT next_ns, calls, done FROM pcursor WHERE pair=?",
            (pair,)).fetchone()
        if row and row[2]:
            print(f"{pair} already done", flush=True)
            continue
        start = int(row[0]) if row else start_ns0
        if not row:
            conn.execute(
                "INSERT INTO pcursor(pair,next_ns,calls,done,updated) "
                "VALUES (?,?,0,0,?)",
                (pair, start, datetime.now(timezone.utc).isoformat()))
            conn.commit()
        nseg = SEGMENTS.get(pair, DEFAULT_SEGMENTS)
        if start >= end_ns:
            conn.execute(
                "UPDATE pcursor SET next_ns=?, done=1, updated=? WHERE pair=?",
                (end_ns, datetime.now(timezone.utc).isoformat(), pair))
            conn.commit()
            continue
        span = end_ns - start
        for k in range(nseg):
            s = start + (span * k) // nseg
            e = start + (span * (k + 1)) // nseg
            jobs.append((pair, wire, s, e, k))
            seg_counts[pair] = seg_counts.get(pair, 0) + 1

    if not jobs:
        print("all 13 pairs are already done", flush=True)
        return 0

    q = queue.Queue(maxsize=300)
    threads = []
    for pair, wire, s, e, k in jobs:
        th = threading.Thread(
            target=fetch_segment,
            args=(pair, wire, s, e, args.rate, q, k),
            daemon=True)
        th.start()
        threads.append(th)

    total_segments = len(jobs)
    done_segments = 0
    done_by_pair = {}
    fetched_by_pair = {}
    total_calls = 0
    total_rows = 0
    last_log = 0.0
    t0 = time.time()

    while done_segments < total_segments:
        item = q.get()
        kind = item[0]
        if kind == "data":
            _, pair, rows, calls, _ = item
            if rows:
                conn.executemany(
                    "INSERT OR IGNORE INTO prints VALUES (?,?,?,?,?)", rows)
            conn.commit()
            total_calls += calls
            total_rows += len(rows)
            fetched_by_pair[pair] = fetched_by_pair.get(pair, 0) + calls
        elif kind == "done":
            _, pair, _, calls = item
            done_segments += 1
            done_by_pair[pair] = done_by_pair.get(pair, 0) + 1
            if done_by_pair[pair] >= seg_counts[pair]:
                conn.execute(
                    "UPDATE pcursor SET next_ns=?, calls=calls+?, done=1, "
                    "updated=? WHERE pair=?",
                    (end_ns, fetched_by_pair.get(pair, 0),
                     datetime.now(timezone.utc).isoformat(), pair))
                conn.commit()
                print(f"PAIR DONE {pair} pages={fetched_by_pair.get(pair, 0)} "
                      f"elapsed={time.time()-t0:.0f}s", flush=True)
        now = time.time()
        if now - last_log >= 10:
            last_log = now
            print(f"pages={total_calls} rows={total_rows:,} "
                  f"segments={done_segments}/{total_segments} "
                  f"elapsed={now-t0:.0f}s", flush=True)

    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.commit()
    print(f"ALL DONE pages={total_calls} rows={total_rows:,} "
          f"elapsed={time.time()-t0:.0f}s", flush=True)
    print(status_text(conn, set()), flush=True)
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
