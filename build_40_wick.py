"""build_40_wick.py — the wick rule on 40 liquid pairs (Dec 11).

A test of the COINS, not of time: same four weeks (3-30 Sep 2026), same
1-minute file, 40 of the most liquid USD pairs instead of the 8.

Ranking: Kraken's public Ticker, 24-hour volume. Extraction: the published
Q3 OHLCVT zip, exact member per pair. Rule: +0.5% thrust, midpoint pullback,
1.5% target, 0.3% stop ($3 at $1,000), 120-minute clock, ONE position at a
time, $1,000 tier, continuous contests (pass +12%, fail -3%).
"""
import csv
import io
import json
import sqlite3
import time
import urllib.request
import zipfile
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

ZIP = r"C:/Users/birds/AppData/Local/Temp/kraken_q3.zip"
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()
SIZE = 1000.0
COST = SIZE * 0.0008
THRUST = 0.005
TARGET = 0.015
STOP_PCT = 0.3
MINUTES = 120

CAND = """XBTUSD ETHUSD SOLUSD XRPUSD ADAUSD DOGEUSD AVAXUSD LINKUSD DOTUSD
POLUSD LTCUSD BCHUSD ATOMUSD NEARUSD APTUSD ARBUSD OPUSD SUIUSD TIAUSD SEIUSD
INJUSD FILUSD AAVEUSD UNIUSD CRVUSD ALGOUSD XLMUSD TRXUSD HBARUSD ICPUSD
RENDERUSD WIFUSD BONKUSD FARTCOINUSD PUMPUSD XPLUSD GRASSUSD JUPUSD PYTHUSD
WLDUSD ENAUSD ONDOUSD LDOUSD ETCUSD XMRUSD ZECUSD TAOUSD HYPEUSD MOODENGUSD
PENGUUSD""".split()
ALIAS = {"XBTUSD": "XXBTZUSD"}


def volume(pair):
    p = ALIAS.get(pair, pair)
    try:
        u = f"https://api.kraken.com/0/public/Ticker?pair={p}"
        d = json.load(urllib.request.urlopen(
            urllib.request.Request(u, headers={"User-Agent": "scout"}), timeout=15))
        r = list(d["result"].values())[0]
        return float(r["v"][1])
    except Exception:
        return 0.0


ranked = []
for p in CAND:
    ranked.append((p, volume(p)))
    time.sleep(0.12)
ranked.sort(key=lambda x: -x[1])
print("top by 24h volume:", [(p, round(v)) for p, v in ranked[:12]])

zf = zipfile.ZipFile(ZIP)
names = zf.namelist()
con = sqlite3.connect("ohlcv_cache.db")
con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
            "open real, high real, low real, close real, volume real, "
            "primary key (pair, ts))")

picked, missing = [], []
for p, v in ranked:
    if len(picked) >= 40:
        break
    member = f"{ALIAS.get(p, p)}_1.csv"
    hit = [n for n in names if n.split("/")[-1] == member]
    if not hit:
        missing.append(p)
        continue
    con.execute("delete from ohlcv1m where pair=? and ts>=? and ts<?", (p, FROM, TO))
    rows = 0
    with zf.open(hit[0]) as fh, io.TextIOWrapper(fh, encoding="utf-8", errors="ignore") as txt:
        batch = []
        for row in csv.reader(txt):
            if not row or not row[0].isdigit():
                continue
            ts = int(row[0])
            if ts < FROM or ts >= TO:
                continue
            try:
                o, h, l, c = float(row[1]), float(row[2]), float(row[3]), float(row[4])
            except (IndexError, ValueError):
                continue
            vol = float(row[6]) if len(row) > 6 and row[6] else 0.0
            batch.append((p, ts, o, h, l, c, vol))
            if len(batch) >= 4000:
                con.executemany("insert or replace into ohlcv1m values (?,?,?,?,?,?,?)", batch)
                batch = []
        if batch:
            con.executemany("insert or replace into ohlcv1m values (?,?,?,?,?,?,?)", batch)
    con.commit()
    n = con.execute("select count(*) from ohlcv1m where pair=? and ts>=? and ts<?",
                    (p, FROM, TO)).fetchone()[0]
    picked.append((p, v, n))
    print(f"  {p:<12} vol {v:>12,.0f}  bars {n}")

print(f"\npicked {len(picked)}  missing file: {missing}")
json.dump([p for p, _v, _n in picked], open("pairs40.json", "w"))

# ── the rule ─────────────────────────────────────────────────────────────
setups = []
for p, _v, _n in picked:
    rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                       "where pair=? and ts>=? and ts<? order by ts",
                       (p, FROM, TO)).fetchall()
    if len(rows) < 200:
        continue
    i, n = 0, len(rows)
    while i < n - 3:
        o, h, l, c = rows[i][1], rows[i][2], rows[i][3], rows[i][4]
        if o <= 0 or (c - o) / o < THRUST:
            i += 1
            continue
        mid = (h + l) / 2.0
        entry = k = None
        for j in (i + 1, i + 2):
            if n > j and rows[j][3] <= mid:
                entry, k = mid, j
                break
        if entry is None:
            i += 1
            continue
        stop = entry - (SIZE * STOP_PCT / 100.0 + COST) / SIZE
        target = entry * (1 + TARGET)
        d = datetime.fromtimestamp(rows[k][0], MST).date()
        end = k
        while end + 1 < n and datetime.fromtimestamp(rows[end + 1][0], MST).date() == d:
            end += 1
        end = min(k + MINUTES, end)
        px = None
        for j in range(k + 1, end + 1):
            if rows[j][3] <= stop:
                px = stop
                break
            if rows[j][2] >= target:
                px = target
                break
        if px is None:
            px = rows[end][4]
        net = max((px / entry - 1.0) * SIZE - COST, -SIZE * STOP_PCT / 100.0)
        setups.append((rows[k][0], rows[end][0], net, p, len(picked)))
        i = k + 1
setups.sort(key=lambda s: s[0])
print(f"\nsetups {len(setups)}")


def run(rows, label):
    bal, cstart = SIZE, None
    open_exit = None
    taken = skipped = passn = failn = 0
    days_pass = []
    for t_fill, t_exit, net, p, _g in rows:
        if open_exit is not None and open_exit > t_fill:
            skipped += 1
            continue
        taken += 1
        open_exit = t_exit
        if cstart is None:
            cstart = t_fill
        bal += net
        if bal >= SIZE * 1.12:
            passn += 1
            days_pass.append((t_exit - cstart) / 86400.0)
            bal, cstart = SIZE, None
        elif bal <= SIZE * 0.97:
            failn += 1
            bal, cstart = SIZE, None
    nets = [r[2] for r in rows]
    c = passn + failn
    print(f"  {label:<18} setups={len(rows):<5} taken={taken:<4} skipped={skipped:<5} "
          f"({taken/28:.1f}/day) mean=${mean(nets):.2f} med=${median(sorted(nets)):.2f} "
          f"total=${sum(nets):>9.2f} contests={c:<3} pass={passn:<3} fail={failn:<3} "
          f"rate={100*passn/max(1,c):>3.0f}% days={mean(days_pass) if days_pass else 0:.1f}")
    return passn, c


run(setups, "all 40")
order = [p for p, _v, _n in picked]
run([s for s in setups if s[3] in order[:10]], "top 10")
run([s for s in setups if s[3] in order[10:20]], "next 10")
run([s for s in setups if s[3] in order[20:40]], "next 20")
run([s for s in setups if s[3] in PAIRS8] if False else
    [s for s in setups if s[3] in {"FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD",
                                   "SOLUSD", "XPLUSD", "GRASSUSD", "NEARUSD"}], "the first 8")
