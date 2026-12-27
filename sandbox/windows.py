"""Cut the stored history into consecutive 15-day test windows.

Each window splits into a tune half (first 7.5 days) and an unseen half (last
7.5 days), so a rule can be tuned on one and checked on the next.

Density is measured two ways and both are reported:
  * hourly: share of the window's 360 hours that carry real volume (Scout table)
  * minute: share of the window's 21,600 minutes with at least one print
    (sandbox 1-minute bars). This number grows as the backfill fills the window.

Usage: python sandbox/windows.py
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent
START = datetime(2026, 9, 21, tzinfo=timezone.utc)   # first full day of hourly data
END = datetime(2026, 12, 14, tzinfo=timezone.utc)
WINDOW_DAYS = 15
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]


def ts(d: datetime) -> int:
    return int(d.timestamp())


LIVE = Path.home() / "Workspace" / "kraken_scout" / "ohlcv_cache.db"


def minute_sets() -> dict[str, set[int]]:
    """Minutes with a real trade, per coin: Scout September tape + sandbox fills."""
    out: dict[str, set[int]] = {p: set() for p in KEYS}
    live = sqlite3.connect(f"file:{LIVE.as_posix()}?mode=ro", uri=True, timeout=15)
    live.execute("PRAGMA query_only=1")
    for pair, tsval in live.execute(
            f"SELECT pair, ts FROM ohlcv1m WHERE volume > 0 AND pair IN "
            f"({','.join('?' * len(KEYS))})", KEYS):
        out[pair].add(int(tsval))
    live.close()
    con = sqlite3.connect(SB)
    for pair, tsval in con.execute(
            f"SELECT pair, ts FROM ohlcv1m WHERE pair IN ({','.join('?' * len(KEYS))})",
            KEYS):
        out[pair].add(int(tsval))
    con.close()
    return out


def main() -> None:
    con = sqlite3.connect(SB)
    minutes = minute_sets()
    windows = []
    i = 0
    start = START
    while start < END:
        end = min(start + timedelta(days=WINDOW_DAYS), END)
        full = (end - start).days == WINDOW_DAYS
        mid = start + timedelta(days=WINDOW_DAYS / 2)
        w = {
            "id": f"W{i + 1}",
            "start": start.strftime("%Y-%m-%d"),
            "end": (end - timedelta(seconds=1)).strftime("%Y-%m-%d"),
            "days": (end - start).days,
            "full": full,
            "tune": [start.strftime("%Y-%m-%d %H:%M"),
                     (mid - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")],
            "unseen": [mid.strftime("%Y-%m-%d %H:%M"),
                       (end - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")],
            "coins": {},
        }
        hours_expected = int((end - start).total_seconds() // 3600)
        minutes_expected = hours_expected * 60
        for pair in KEYS:
            h = con.execute("SELECT count(*) FROM depth_hourly WHERE pair=? AND hour_ts>=? AND hour_ts<?",
                            (pair, ts(start), ts(end))).fetchone()[0]
            m = sum(1 for x in minutes[pair] if ts(start) <= x < ts(end))
            w["coins"][pair] = {
                "hours_with_volume": h,
                "hour_pct": round(100 * h / hours_expected, 1),
                "minutes_with_trade": m,
                "minute_pct": round(100 * m / minutes_expected, 1),
            }
        dense_coins = [p for p, d in w["coins"].items()
                       if d["hour_pct"] >= 95 and d["minute_pct"] >= 50]
        # which whole days inside the window have a minute tape for most coins
        dense_days = []
        day = start
        while day < end:
            d0, d1 = ts(day), ts(day + timedelta(days=1))
            n = 0
            for pair in KEYS:
                hit = sum(1 for x in minutes[pair] if d0 <= x < d1)
                if hit >= 0.5 * 1440:
                    n += 1
            if n >= 9:      # 9 of 13 coins is the most the September tape holds
                dense_days.append(day.strftime("%Y-%m-%d"))
            day += timedelta(days=1)
        w["minute_dense_days"] = dense_days
        w["dense_hour_pct"] = round(sum(d["hour_pct"] for d in w["coins"].values()) / len(KEYS), 1)
        w["dense_minute_pct"] = round(sum(d["minute_pct"] for d in w["coins"].values()) / len(KEYS), 1)
        w["dense_coins"] = len(dense_coins)
        w["coins_with_tape"] = sum(1 for d in w["coins"].values() if d["minutes_with_trade"] > 0)
        w["verdict"] = ("dense" if w["dense_hour_pct"] >= 95 and w["dense_minute_pct"] >= 50
                        else "hourly + part tape" if w["dense_hour_pct"] >= 95 and dense_days
                        else "hourly only" if w["dense_hour_pct"] >= 95 else "thin")
        windows.append(w)
        start = end
        i += 1
    con.close()

    doc = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "rule": "15-day windows, tune = first 7.5 days, unseen = last 7.5 days",
           "full_windows": sum(1 for w in windows if w["full"]),
           "tail_windows": sum(1 for w in windows if not w["full"]),
           "windows": windows}
    (OUT / "windows.json").write_text(json.dumps(doc, indent=1))

    print(f"windows: {doc['full_windows']} full, {doc['tail_windows']} partial")
    print(f"{'id':<4}{'dates':<25}{'days':>5}{'hour%':>7}{'minute%':>9}"
          f"{'dense coins':>12}  verdict")
    for w in windows:
        print(f"{w['id']:<4}{w['start']+' -> '+w['end']:<25}{w['days']:>5}"
              f"{w['dense_hour_pct']:>7.1f}{w['dense_minute_pct']:>9.1f}"
              f"{w['dense_coins']:>12}  {w['verdict']}")
    print("\nwindow halves")
    for w in windows:
        print(f"  {w['id']}: tune {w['tune'][0]} -> {w['tune'][1]} | "
              f"unseen {w['unseen'][0]} -> {w['unseen'][1]}")


if __name__ == "__main__":
    main()
