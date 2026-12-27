"""Density facts: real volume share in the live tables, and a cross-check of
the sandbox bars against Kraken's daily OHLC for the same day."""
import json
import sqlite3
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path.home() / "Workspace" / "kraken_scout"
SB = Path(__file__).resolve().parent / "sandbox.db"
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]


def ro(p):
    c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)
    c.execute("PRAGMA query_only=1")
    return c


con = ro(LIVE / "ohlcv_cache.db")
print("== live ohlcv1m: rows, share with volume>0, per month (key pairs)")
for p in KEYS:
    rows = con.execute("SELECT ts, volume FROM ohlcv1m WHERE pair=? ORDER BY ts", (p,)).fetchall()
    if not rows:
        print(f"  {p:<8} no rows")
        continue
    by_month = {}
    for ts, v in rows:
        m = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m")
        a = by_month.setdefault(m, [0, 0])
        a[0] += 1
        if v and v > 0:
            a[1] += 1
    txt = ", ".join(f"{m}:{n} rows/{100.0*r/n:.0f}% real" for m, (n, r) in sorted(by_month.items()))
    print(f"  {p:<8} {len(rows):>6}  {txt}")

print("\n== live ohlcv (hourly): rows, share of hours with volume>0")
for p in KEYS:
    key = f"{p[:-3]}/USD"
    rows = con.execute('SELECT ts, volume FROM ohlcv WHERE pair=? ORDER BY ts', (key,)).fetchall()
    if not rows:
        print(f"  {key:<10} no rows")
        continue
    real = sum(1 for _t, v in rows if v and v > 0)
    first = datetime.fromtimestamp(rows[0][0] / 1000, timezone.utc)
    last = datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc)
    print(f"  {key:<10} {len(rows):>5}  {first:%Y-%m-%d %H:%M} -> {last:%m-%d %H:%M}  "
          f"real {100.0*real/len(rows):.1f}%")
con.close()

print("\n== cross-check: sandbox Aug 13 daily volume vs Kraken 1d OHLC")
sb = sqlite3.connect(SB)
for p, wire in (("XRPUSD", "XRPUSD"), ("SOLUSD", "SOLUSD"), ("BTCUSD", "XBTUSD")):
    day = int(datetime(2026, 8, 13, tzinfo=timezone.utc).timestamp())
    r = sb.execute("SELECT sum(volume), count(*), sum(trade_count) FROM ohlcv1m "
                   "WHERE pair=? AND ts>=? AND ts<?", (p, day, day + 86400)).fetchone()
    if not r or not r[0]:
        print(f"  {p}: no sandbox bars yet")
        continue
    url = f"https://api.kraken.com/0/public/OHLC?pair={wire}&interval=1440&since={day}"
    req = urllib.request.Request(url, headers={"User-Agent": "scout-sandbox/check"})
    with urllib.request.urlopen(req, timeout=25) as fh:
        doc = json.loads(fh.read().decode())
    res = doc["result"]
    key = next(k for k in res if k != "last")
    bar = next((x for x in res[key] if int(x[0]) == day), None)
    print(f"  {p}: sandbox vol={r[0]:,.4f} trades={r[2]} bars={r[1]} | "
          f"kraken 1d vol={float(bar[6]):,.4f} | diff={100*(r[0]/float(bar[6])-1):+.3f}%"
          if bar else f"  {p}: no kraken daily bar")
sb.close()
