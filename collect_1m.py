"""collect_1m.py — keep Kraken's public 1-minute bars, gap-free (Dec 11).

Kraken's OHLC call returns at most 720 one-minute bars (12 hours) per call.
This job runs every hour, asks for the bars after the newest one it already
holds for each pair, and appends them to ohlcv_cache.db (table ohlcv1m).

* idempotent: (pair, ts) is the primary key, so a bar is never stored twice;
* restart-safe: the newest stored bar is the resume point, so a job that was
  off for hours fills the gap on its next run;
* read-only, no key.

Usage:  python collect_1m.py --once     one pass
        python collect_1m.py --loop     every hour (the live job)
"""
import argparse
import json
import sqlite3
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
DEFAULT_PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
                 "XPLUSD", "GRASSUSD", "NEARUSD"]


def _pairs():
    """The 40 liquid pairs when the study has written them (Dec 11)."""
    try:
        doc = json.loads(open("pairs40.json", encoding="utf-8").read())
        if isinstance(doc, list) and len(doc) >= 30:
            return [str(p) for p in doc]
    except Exception:
        pass
    return DEFAULT_PAIRS


PAIRS = _pairs()
BASE = "https://api.kraken.com/0/public/OHLC"
DB = "ohlcv_cache.db"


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
    rows = [(int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]),
             float(x[6]) if len(x) > 6 else 0.0) for x in res[key]]
    return rows


def collect_once(verbose=True):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
                "open real, high real, low real, close real, volume real, "
                "primary key (pair, ts))")
    added_total = 0
    for p in PAIRS:
        try:
            open("logs/collect_1m.hb", "w").write(str(time.time()))
        except OSError:
            pass
        row = con.execute("select max(ts) from ohlcv1m where pair=?", (p,)).fetchone()
        since = (row[0] // 60 - 1) if row and row[0] else None
        mine = 0
        for _page in range(8):
            try:
                bars = fetch(p, since)
            except Exception as exc:
                print(f"  {p}: fetch failed ({exc})")
                break
            new = [b for b in bars if since is None or b[0] * 60 >= since * 60]
            if not new:
                break
            before = con.total_changes
            con.executemany("insert or ignore into ohlcv1m values (?,?,?,?,?,?,?)",
                            [(p, b[0], b[1], b[2], b[3], b[4], b[5]) for b in new])
            con.commit()
            mine += con.total_changes - before
            since = max(b[0] for b in new) // 60
            if len(new) < 700:
                break
            time.sleep(0.6)
        added_total += mine
        if verbose:
            rng = con.execute("select min(ts), max(ts), count(*) from ohlcv1m "
                              "where pair=?", (p,)).fetchone()
            print(f"  {p:<13} +{mine:<5} bars  {time.strftime('%m-%d %H:%M', time.localtime(rng[1]))} "
                  f"total {rng[2]}")
    con.close()
    try:
        open("logs/collect_1m.hb", "w").write(str(time.time()))
    except OSError:
        pass
    return added_total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    if a.loop:
        while True:
            n = collect_once()
            print(f"[{datetime.now(MST):%Y-%m-%d %H:%M}] +{n} bars", flush=True)
            time.sleep(3600)
    else:
        n = collect_once()
        print(f"done: +{n} bars")


if __name__ == "__main__":
    main()
