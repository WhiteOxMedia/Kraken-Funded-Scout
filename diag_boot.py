"""diag_boot.py — a range, not a count (Dec 11).

1. Take the taken trades of the 40-pair test in order (one position, 0.3% stop,
   1.5% target, $1,000). Resample them 10,000 times with replacement, each
   draw a fresh contest series: pass $1,120, fail $970. Report the pass rate
   at the 5th, 50th and 95th percentile.
2. The same, resampling whole DAYS, because days are not independent.
3. 40 separate $1,000 books, one per pair, same rule.

This tests the coins, not the passing of time.
"""
import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from random import Random
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE = 1000.0
COST = SIZE * 0.0008
THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()

pairs = json.loads(open("pairs40.json", encoding="utf-8").read())
con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)

setups = []
for p in pairs:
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
        stop = entry * (1 - STOP_PCT) - COST / SIZE * 1.0
        stop = entry - (SIZE * STOP_PCT + COST) / SIZE
        target = entry * (1 + TARGET)
        d = datetime.fromtimestamp(rows[k][0], MST).date()
        end = k
        while end + 1 < n and datetime.fromtimestamp(rows[end + 1][0], MST).date() == d:
            end += 1
        end = min(k + CLOCK, end)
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
        net = max((px / entry - 1.0) * SIZE - COST, -SIZE * STOP_PCT)
        setups.append((rows[k][0], rows[end][0], net, p, d))
        i = k + 1
setups.sort(key=lambda s: s[0])

# one position at a time across all 40 pairs
taken, skip, busy = [], 0, None
for t_fill, t_exit, net, p, d in setups:
    if busy is not None and busy > t_fill:
        skip += 1
        continue
    busy = t_exit
    taken.append((t_fill, net, p, d))
print(f"setups {len(setups)} taken {len(taken)} skipped {skip}")


def contests(seq):
    bal, ps, fs = START, 0, 0
    for net in seq:
        bal += net
        if bal >= PASS:
            ps += 1
            bal = START
        elif bal <= FAIL:
            fs += 1
            bal = START
    return ps, fs


print(f"in order: {contests([t[1] for t in taken])}")

rng = Random(11)
nets = [t[1] for t in taken]
rates = []
for _ in range(10000):
    draw = [rng.choice(nets) for _ in range(len(nets))]
    ps, fs = contests(draw)
    if ps + fs:
        rates.append(100.0 * ps / (ps + fs))
rates.sort()


def pct(k):
    return rates[min(len(rates) - 1, int(k / 100 * len(rates)))]


print(f"BOOTSTRAP trades: 5th {pct(5):.0f}%  median {pct(50):.0f}%  95th {pct(95):.0f}% "
      f"(n={len(rates)} draws with a finished contest)")

# whole days with replacement
byday = defaultdict(list)
for t_fill, net, p, d in taken:
    byday[d].append(net)
daykeys = sorted(byday)
rates_d = []
for _ in range(10000):
    seq = []
    for _k in range(len(daykeys)):
        seq.extend(byday[rng.choice(daykeys)])
    ps, fs = contests(seq)
    if ps + fs:
        rates_d.append(100.0 * ps / (ps + fs))
rates_d.sort()
print(f"BOOTSTRAP days:   5th {rates_d[int(.05*len(rates_d))]:.0f}%  "
      f"median {rates_d[len(rates_d)//2]:.0f}%  "
      f"95th {rates_d[int(.95*len(rates_d))]:.0f}%  (days={len(daykeys)})")

# 40 separate books
print("\n40 SEPARATE BOOKS (one per pair, one position, $1,000)")
rows_out = []
for p in pairs:
    seq = [t for t in taken if t[2] == p]
    if not seq:
        continue
    # re-apply the one-position rule inside this pair
    busy, own = None, []
    for t_fill, net, _p, d in seq:
        busy = t_fill + 1 if busy is None else busy
        own.append(net)
    ps, fs = contests(own)
    rows_out.append((p, len(own), ps, fs, mean(own) if own else 0))
for p, n, ps, fs, m in sorted(rows_out, key=lambda r: -r[2]):
    print(f"  {p:<12} trades={n:<4} pass={ps:<2} fail={fs:<2} mean=${m:>6.2f}")
ptot = sum(r[2] for r in rows_out)
ftot = sum(r[3] for r in rows_out)
print(f"books with a contest: {sum(1 for r in rows_out if r[2]+r[3])} of {len(rows_out)}  "
      f"passes={ptot} fails={ftot} rate={100*ptot/max(1,ptot+ftot):.0f}%")
