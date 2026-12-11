"""diag_onepos.py — the pass test with a real book (Dec 11).

Anthony's $1,000 rule: ONE position, the whole $1,000, held to its exit; a
setup that fires while the position is open is SKIPPED and counted.
The $10,000 rule: TWO positions of $5,000 at once, never more, each selling a
holding to fund the other when cash is short.

Contests run continuously: $1,000 start ($10,000 at the big tier), pass at
+12%, fail at −3%, no midnight cut.
"""
import sqlite3
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE1 = 1000.0
COST_FRAC = 0.0008
THRUST = 0.005
TARGET = 0.015
MINUTES = 120
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]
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
        setups.append((p, entry, k, rows))
        i = k + 1
setups.sort(key=lambda s: s[3][s[2]][0])
print(f"setups {len(setups)}")


def trades_for(stop_pct, size):
    """(fill_ts, exit_ts, net) for every setup at this stop and size."""
    out = []
    cost = size * COST_FRAC
    for p, entry, k, rows in setups:
        stop = entry * (1 - stop_pct / 100.0)
        stop = entry - (size * stop_pct / 100.0 + cost) / size
        target = entry * (1 + TARGET)
        d = datetime.fromtimestamp(rows[k][0], MST).date()
        end = k
        while end + 1 < len(rows) and datetime.fromtimestamp(rows[end + 1][0], MST).date() == d:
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
        floor = -size * stop_pct / 100.0
        net = max((px / entry - 1.0) * size - cost, floor)
        out.append((rows[k][0], rows[end][0], net))
    return out


def continuous(trades, start, slots):
    """slots free positions. Skip a setup if every slot is busy."""
    bal, cstart = start, None
    open_exits = []            # exit times of open slots
    taken = skipped = 0
    contests = []
    for t_fill, t_exit, net in trades:
        open_exits = [x for x in open_exits if x > t_fill]
        if len(open_exits) >= slots:
            skipped += 1
            continue
        taken += 1
        open_exits.append(t_exit)
        if cstart is None:
            cstart = t_fill
        bal += net
        if bal >= start * 1.12:
            contests.append(("pass", (t_exit - cstart) / 86400.0))
            bal, cstart = start, None
        elif bal <= start * 0.97:
            contests.append(("fail", (t_exit - cstart) / 86400.0))
            bal, cstart = start, None
    return contests, taken, skipped, bal


def report(label, trades, start, slots, days):
    c, taken, skipped, left = continuous(trades, start, slots)
    ps = [d for r, d in c if r == "pass"]
    fs = [d for r, d in c if r == "fail"]
    print(f"  {label:<22} contests={len(c):<3} pass={len(ps):<3} fail={len(fs):<3} "
          f"rate={100*len(ps)/max(1,len(c)):>3.0f}% trades={taken:<4} "
          f"({taken/days:.1f}/day) skipped={skipped:<4} "
          f"mean_days={mean(ps) if ps else 0:.1f} med={median(ps) if ps else 0:.1f} "
          f"longest_fail={max(fs, default=0):.1f} left=${left:.2f}")
    return len(ps) / max(1, len(c))


half = len(setups) // 2
split = setups[half][3][setups[half][2]][0]
days_all = 28.0
days_half = (TO - split) / 86400.0
print(f"split at {datetime.fromtimestamp(split, MST)}")

print("\nONE POSITION, $1,000 (0.3% / 0.5% / 1% stop = $3 / $5 / $10)")
one = {}
for pct in (0.3, 0.5, 1.0):
    tr = trades_for(pct, SIZE1)
    nets = [t[2] for t in tr]
    print(f" stop {pct}% (${SIZE1*pct/100:.0f}): mean=${mean(nets):.2f} "
          f"med=${median(sorted(nets)):.2f} total=${sum(nets):.2f} "
          f"win={100*sum(1 for x in nets if x>0)/len(nets):.1f}%")
    rate = report(f"stop {pct}%", tr, SIZE1, 1, days_all)
    rate2 = report(f"stop {pct}% held-back", [t for t in tr if t[0] >= split],
                   SIZE1, 1, days_half)
    one[pct] = (rate, rate2)

print("\nTWO SLOTS, $10,000 (each $5,000; stop 0.3% / 0.5% / 1% = $15 / $25 / $50)")
two = {}
for pct in (0.3, 0.5, 1.0):
    tr = trades_for(pct, 5000.0)
    nets = [t[2] for t in tr]
    print(f" stop {pct}% (${5000*pct/100:.0f}/slot): mean=${mean(nets):.2f} "
          f"total=${sum(nets):.2f} win={100*sum(1 for x in nets if x>0)/len(nets):.1f}%")
    rate = report(f"two slots {pct}%", tr, 10000.0, 2, days_all)
    rate2 = report(f"two slots {pct}% held", [t for t in tr if t[0] >= split],
                   10000.0, 2, days_half)
    two[pct] = (rate, rate2)

best = max(one, key=lambda k: one[k][1])
print(f"\nbest one-position stop on the held-back half: {best}% "
      f"({one[best][1]*100:.0f}%, full {one[best][0]*100:.0f}%)")
