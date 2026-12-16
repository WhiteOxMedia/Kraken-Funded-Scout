"""Keep Kraken's prints, not only the bars.

The 1-minute backfill aggregates prints into minute bars and drops the prints.
This module stores the prints themselves, so a fill can be priced at the first
print through a level instead of "assume it filled at the stop".

Sources, cheapest first:
  * print tapes already on disk (`scout/feeds/orderflow_*.jsonl`), real Kraken
    public trades, no API calls;
  * the same Kraken /0/public/Trades endpoint the backfill uses, if a coin has
    no tape on disk.

Storage: sandbox/prints.db (a separate file, so the running backfill is never
blocked or slowed by a write lock).

Usage:
    python sandbox/prints.py --ingest scout/feeds/orderflow_SOLUSD_history.jsonl
    python sandbox/prints.py --status
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "prints.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS prints (
    pair TEXT NOT NULL,
    ts_us INTEGER NOT NULL,
    px REAL NOT NULL,
    vol REAL NOT NULL,
    side TEXT
);
CREATE INDEX IF NOT EXISTS prints_pair_ts ON prints(pair, ts_us);
CREATE TABLE IF NOT EXISTS source (
    pair TEXT, path TEXT, first_us INTEGER, last_us INTEGER, rows INTEGER,
    at TEXT, PRIMARY KEY (pair, path)
);
"""


def connect(path=DB):
    con = sqlite3.connect(path, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    return con


def ingest(path: Path, pair: str | None = None, t0: float | None = None,
           t1: float | None = None, verbose: bool = True) -> dict:
    """Stream one print file into the store. Returns a summary."""
    con = connect()
    rows = []
    kept = seen = 0
    first = last = None
    name = None
    with Path(path).open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#"):
                continue
            if not line.strip():
                continue
            seen += 1
            try:
                d = json.loads(line)
                ts = float(d["ts"])
                px = float(d["px"])
                vol = float(d.get("vol") or 0.0)
            except (ValueError, KeyError, TypeError):
                continue
            p = d.get("pair") or pair
            if pair and p != pair:
                continue
            if t0 is not None and ts < t0:
                continue
            if t1 is not None and ts >= t1:
                continue
            name = p
            us = int(round(ts * 1_000_000))
            rows.append((p, us, px, vol, d.get("side")))
            first = us if first is None else min(first, us)
            last = us if last is None else max(last, us)
            if len(rows) >= 50_000:
                con.executemany("INSERT OR IGNORE INTO prints VALUES (?,?,?,?,?)",
                                rows)
                kept += len(rows)
                rows.clear()
                if verbose:
                    print(f"  {kept:,} prints", flush=True)
    if rows:
        con.executemany("INSERT OR IGNORE INTO prints VALUES (?,?,?,?,?)", rows)
        kept += len(rows)
    con.execute("INSERT OR REPLACE INTO source VALUES (?,?,?,?,?,?)",
                (name, str(path), first, last, kept,
                 datetime.now(timezone.utc).isoformat(timespec="seconds")))
    con.commit()
    con.close()
    return dict(pair=name, rows=kept, read=seen,
                first=datetime.fromtimestamp(first / 1e6, timezone.utc)
                if first else None,
                last=datetime.fromtimestamp(last / 1e6, timezone.utc)
                if last else None)


def load(pair: str, t0: float, t1: float, db=None) -> list[tuple[float, float]]:
    """Prints as (unix seconds, price), in time order."""
    con = connect(db or DB)
    rows = con.execute(
        "SELECT ts_us, px FROM prints WHERE pair=? AND ts_us>=? AND ts_us<? "
        "ORDER BY ts_us", (pair, int(t0 * 1e6), int(t1 * 1e6))).fetchall()
    con.close()
    return [(us / 1e6, px) for us, px in rows]


def status() -> None:
    con = connect()
    print(f"{'pair':<10}{'prints':>10}{'first (UTC)':>18}{'last (UTC)':>18}"
          f"{'days':>7}")
    for pair, n, lo, hi in con.execute(
            "SELECT pair, count(*), min(ts_us), max(ts_us) FROM prints "
            "GROUP BY pair ORDER BY count(*) DESC"):
        d = (hi - lo) / 1e6 / 86400
        print(f"{pair:<10}{n:>10,}"
              f"{datetime.fromtimestamp(lo/1e6, timezone.utc):%Y-%m-%d %H:%M}"
              f"  {datetime.fromtimestamp(hi/1e6, timezone.utc):%Y-%m-%d %H:%M}"
              f"{d:>7.1f}")
    print("\nsources")
    for r in con.execute("SELECT pair, path, rows, first_us, last_us FROM source"):
        print(f"  {r[0]:<10}{r[2]:>10,}  {Path(r[1]).name}")
    con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ingest", default=None)
    ap.add_argument("--pair", default=None)
    ap.add_argument("--from", dest="t0", default=None)
    ap.add_argument("--to", dest="t1", default=None)
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        status()
        return
    if not a.ingest:
        raise SystemExit("give --ingest FILE or --status")
    t0 = (datetime.strptime(a.t0, "%Y-%m-%d").replace(tzinfo=timezone.utc)
          .timestamp() if a.t0 else None)
    t1 = (datetime.strptime(a.t1, "%Y-%m-%d").replace(tzinfo=timezone.utc)
          .timestamp() if a.t1 else None)
    out = ingest(Path(a.ingest), a.pair, t0, t1)
    print(f"kept {out['rows']:,} of {out['read']:,} lines for {out['pair']}: "
          f"{out['first']} to {out['last']}")


if __name__ == "__main__":
    main()
