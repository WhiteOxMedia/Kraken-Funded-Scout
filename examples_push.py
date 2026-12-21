"""examples_push.py — the exact push text for two real live setups (Dec 11).

Reads the newest 1-minute bars, finds the last two wick setups, and prints the
entry push and the exit push for each. Sends NOTHING. No order, no money.
"""
import sqlite3
from datetime import datetime

import scout_push as sp

PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
         "XPLUSD", "GRASSUSD", "NEARUSD"]
THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
SIZE = 1000.0

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
found = []
for p in PAIRS:
    rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                       "where pair=? order by ts desc limit 400", (p,)).fetchall()[::-1]
    for i in range(len(rows) - 2):
        ts, op, hi, lo, cl = rows[i]
        if op <= 0 or (cl - op) / op < THRUST:
            continue
        mid = (hi + lo) / 2
        for j in (i + 1, i + 2):
            if j < len(rows) and rows[j][3] <= mid:
                found.append((rows[j][0], p, mid, rows[j][0]))
                break
found.sort(reverse=True)
for ts, p, entry, ets in found[:2]:
    target, stop = entry * (1 + TARGET), entry * (1 - STOP_PCT)
    at = datetime.fromtimestamp(ets)
    print("=" * 46)
    print(f"{p}  setup at {at:%Y-%m-%d %H:%M}  (trade id {sp.trade_id(p, ets)})")
    print("-" * 46)
    print(sp.entry_text(p, SIZE, entry, target, stop, CLOCK, at=at))
    print("-" * 46)
    print(sp.exit_text(p, "target", target, SIZE * TARGET - SIZE * 0.0008,
                       SIZE + SIZE * TARGET - SIZE * 0.0008))
    print()
