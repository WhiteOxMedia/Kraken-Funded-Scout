"""extract_1m_q3.py — 1-minute bars from Kraken's published OHLCVT file.

The quarterly file is the only public route to real 1-minute bars: the OHLC
API returns 720 bars (12 hours) per call, and the trade-tick route would need
hundreds of calls per pair.

Read-only. No key. Writes into ohlcv_cache.db, table ohlcv1m.
"""
import csv
import io
import sqlite3
import sys
import time
import zipfile

ZIP = sys.argv[1] if len(sys.argv) > 1 else "/tmp/kraken_q3.zip"
PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
         "XPLUSD", "GRASSUSD", "NEARUSD"]
# the last four weeks inside the published file (Q3 ends 2026-09-30)
START = int(time.mktime(time.strptime("2026-09-03", "%Y-%m-%d")))
END = int(time.mktime(time.strptime("2026-10-01", "%Y-%m-%d")))

con = sqlite3.connect("ohlcv_cache.db")
con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
            "open real, high real, low real, close real, volume real, "
            "primary key (pair, ts))")
# a volume column may be missing from an older table
cols = [r[1] for r in con.execute("pragma table_info(ohlcv1m)")]
if "volume" not in cols:
    con.execute("alter table ohlcv1m add column volume real")

zf = zipfile.ZipFile(ZIP)
names = zf.namelist()
print(f"zip members: {len(names)}")
done, missing = {}, []
for p in PAIRS:
    # EXACT member only: a substring match grabbed FARTCOINUSDC and JITOSOLUSD
    hits = [n for n in names if n.split("/")[-1] == f"{p}_1.csv"]
    if not hits:
        missing.append(p)
        continue
    n = hits[0]
    con.execute("delete from ohlcv1m where pair=? and ts>=? and ts<?", (p, START, END))
    rows = 0
    with zf.open(n) as fh, io.TextIOWrapper(fh, encoding="utf-8", errors="ignore") as txt:
        rd = csv.reader(txt)
        batch = []
        for row in rd:
            if not row or not row[0].isdigit():
                continue
            ts = int(row[0])
            if ts < START or ts >= END:
                continue
            try:
                o, h, l, c = (float(row[1]), float(row[2]), float(row[3]),
                              float(row[4]))
            except (IndexError, ValueError):
                continue
            vol = 0.0
            try:
                vol = float(row[6]) if len(row) > 6 else 0.0
            except ValueError:
                vol = 0.0
            batch.append((p, ts, o, h, l, c, vol))
            rows += 1
            if len(batch) >= 5000:
                con.executemany("insert or replace into ohlcv1m values (?,?,?,?,?,?,?)", batch)
                batch = []
        if batch:
            con.executemany("insert or replace into ohlcv1m values (?,?,?,?,?,?,?)", batch)
    con.commit()
    done[p] = rows
    print(f"  {p:<14} member {n}  bars {rows}")

print("\npairs done:", len(done))
for p, n in done.items():
    rng = con.execute("select min(ts), max(ts) from ohlcv1m where pair=?",
                      (p,)).fetchone()
    print(f"  {p:<14} {n:>6} bars  {time.strftime('%Y-%m-%d', time.localtime(rng[0]))}"
          f" .. {time.strftime('%Y-%m-%d', time.localtime(rng[1]))}")
if missing:
    print("no usable 1-minute file for:", ", ".join(missing))
print("total bars in table:",
      con.execute("select count(*) from ohlcv1m").fetchone()[0])
