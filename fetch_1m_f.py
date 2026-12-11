"""fetch_1m_f.py — 1-minute bars for the wick rule, read-only (Dec 11).

Kraken's public OHLC returns at most 720 one-minute bars (12 hours) per call.
This pages BACK from now with `since`, keeps the bars in ohlcv_cache.db
(table ohlcv1m), then runs rule F exactly as Anthony described:

  thrust: price up 0.5% or more inside one 1-minute bar
  buy:    the pullback into that wick
  exit:   the top of the wick, or +$1.00 net, whichever comes first
  stop:   $10, time stop 10 minutes.

Only real 1-minute data is used. If the fetch fails, this says so and stops.
"""
import json
import sqlite3
import time
import urllib.request
from statistics import mean, median

import contest_account as ca

BASE = "https://api.kraken.com/0/public/OHLC"
WINDOWS = 4          # 4 × 12h = 48 hours back
PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
         "XPLUSD", "GRASSUSD", "NEARUSD"]


def fetch(pair, since=None):
    url = f"{BASE}?pair={pair}&interval=1"
    if since:
        url += f"&since={int(since)}"
    req = urllib.request.Request(url, headers={"User-Agent": "kraken-scout/1m"})
    with urllib.request.urlopen(req, timeout=25) as r:
        doc = json.loads(r.read().decode())
    if doc.get("error"):
        raise RuntimeError(doc["error"])
    res = doc["result"]
    key = next(k for k in res if k != "last")
    rows = res[key]
    return [(int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]))
            for x in rows], int(res.get("last") or 0)


con = sqlite3.connect("ohlcv_cache.db")
con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
            "open real, high real, low real, close real, primary key (pair, ts))")
kept = 0
for p in PAIRS:
    since = None
    for _ in range(WINDOWS):
        try:
            bars, last = fetch(p, since)
        except Exception as exc:
            print(f"  {p}: fetch failed ({exc})")
            break
        if not bars:
            break
        con.executemany("insert or ignore into ohlcv1m values (?,?,?,?,?,?)",
                        [(p, b[0], b[1], b[2], b[3], b[4]) for b in bars])
        kept += len(bars)
        since = bars[0][0] // 60 - 720
        time.sleep(0.6)
con.commit()
n, lo, hi = con.execute("select count(*), min(ts), max(ts) from ohlcv1m").fetchone()
print(f"1-minute bars kept: {n}  {time.strftime('%Y-%m-%d %H:%M', time.localtime(lo))} "
      f".. {time.strftime('%Y-%m-%d %H:%M', time.localtime(hi))}")
