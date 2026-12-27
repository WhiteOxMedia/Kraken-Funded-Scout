"""Hourly turnover history from the Scout's own hourly table (read-only).

turnover_usd = volume in coins x that hour's close. Empty hours (volume 0) are
dropped, because a zero-volume hour is flat filler, not a quiet market.

Stores one row per coin per hour in sandbox/sandbox.db, then reports the median
hour and the thin hour (10th percentile) month by month, and which coins clear a
$1,000 / $2,500 / $5,000 slot on the thin hour.

Usage: python sandbox/depth_hourly.py
"""
from __future__ import annotations

import csv
import json
import sqlite3
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path.home() / "Workspace" / "kraken_scout" / "ohlcv_cache.db"
SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent

SLOTS = (1000, 2500, 5000)
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]


def main() -> None:
    live = sqlite3.connect(f"file:{LIVE.as_posix()}?mode=ro", uri=True, timeout=15)
    live.execute("PRAGMA query_only=1")
    rows = live.execute(
        "SELECT pair, ts, close, volume FROM ohlcv WHERE volume > 0 ORDER BY pair, ts"
    ).fetchall()
    live.close()

    sb = sqlite3.connect(SB, timeout=30)
    sb.execute("PRAGMA journal_mode=WAL")
    sb.execute("""CREATE TABLE IF NOT EXISTS depth_hourly (
        pair TEXT NOT NULL,
        hour_ts INTEGER NOT NULL,   -- hour start, unix seconds (UTC)
        close REAL NOT NULL,
        volume REAL NOT NULL,
        turnover_usd REAL NOT NULL,
        PRIMARY KEY (pair, hour_ts))""")
    payload = []
    for pair, ts_ms, close, vol in rows:
        pair = str(pair).replace("/", "")
        hour = int(ts_ms) // 1000
        payload.append((pair, hour, float(close), float(vol), float(close) * float(vol)))
    sb.executemany("INSERT INTO depth_hourly(pair,hour_ts,close,volume,turnover_usd)"
                   " VALUES (?,?,?,?,?) ON CONFLICT(pair,hour_ts) DO UPDATE SET"
                   " close=excluded.close, volume=excluded.volume,"
                   " turnover_usd=excluded.turnover_usd", payload)
    sb.commit()

    by_pair_month: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for pair, hour, _c, _v, turn in payload:
        m = datetime.fromtimestamp(hour, timezone.utc).strftime("%Y-%m")
        by_pair_month[pair][m].append(turn)

    summary = {}
    for pair, months in by_pair_month.items():
        summary[pair] = {}
        for m, vals in sorted(months.items()):
            vals.sort()
            summary[pair][m] = {
                "hours": len(vals),
                "median": round(statistics.median(vals), 2),
                "p10": round(vals[max(0, int(round(0.10 * (len(vals) - 1))))], 2),
                "total_usd": round(sum(vals), 2),
            }

    (OUT / "depth_summary.json").write_text(json.dumps(summary, indent=1))

    # full table: coin, month, hours, median, thin (p10)
    with (OUT / "depth_monthly.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "month", "hours", "median_usd", "p10_usd", "total_usd"])
        for pair in sorted(summary):
            for m, d in sorted(summary[pair].items()):
                w.writerow([pair, m, d["hours"], d["median"], d["p10"], d["total_usd"]])

    months = sorted({m for p in summary.values() for m in p})
    print(f"coins stored: {len(summary)}  months: {months}")
    print(f"hours stored: {sum(d['hours'] for p in summary.values() for d in p.values())}")
    print()
    hdr = f"{'coin':<9}" + "".join(f"{m:>22}" for m in months)
    print(hdr)
    print(f"{'':<9}" + "".join(f"{'median / thin':>22}" for _ in months))
    for pair in KEYS:
        if pair not in summary:
            print(f"{pair:<9} not in hourly table")
            continue
        line = f"{pair:<9}"
        for m in months:
            d = summary[pair].get(m)
            line += (f"{d['median']:>10,.0f} / {d['p10']:<9,.0f}" if d
                     else f"{'-':>22}")
        print(line)

    print("\nslot clearance on the thin hour (p10), by month")
    for m in months:
        print(f"\n{m}")
        for slot in SLOTS:
            coins = [p for p in summary if summary[p].get(m) and summary[p][m]["p10"] >= slot]
            named = [p for p in KEYS if p in coins]
            print(f"  ${slot:>5,} slot: {len(coins):>3} coins "
                  f"({len(named)}/13 requested: {', '.join(n.replace('USD','') for n in named) or 'none'})")
    sb.close()


if __name__ == "__main__":
    main()
