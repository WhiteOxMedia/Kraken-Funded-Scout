"""diag_continuous.py — the pass test with no time limit (Dec 11).

Kraken Funded has no time limit, so a contest does not end at midnight. This
runs the contests continuously: $1,000 start, trades in order, the contest ends
only at $1,120 (PASS) or $970 (FAIL), and the next one starts at $1,000 on the
next trade.

Same 865 wick setups, 1.5% target, 120-minute clock. Stops: $3, $5, $7.50, $10.
At $1,000 the death line is $970 — $30 of room.
"""
import sqlite3
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE = 1000.0
COST = SIZE * 0.0008
THRUST = 0.005
TARGET = 0.015
MINUTES = 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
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


def nets_for(stop_usd):
    out = []
    for p, entry, k, rows in setups:
        stop = entry - (stop_usd + COST) / SIZE
        target = entry * (1 + TARGET)
        d = datetime.fromtimestamp(rows[k][0], MST).date()
        end = k
        while end + 1 < len(rows) and datetime.fromtimestamp(rows[end + 1][0], MST).date() == d:
            end += 1
        end = min(k + MINUTES, end)
        px, cause = None, None
        for j in range(k + 1, end + 1):
            if rows[j][3] <= stop:
                px, cause = stop, "stop"
                break
            if rows[j][2] >= target:
                px, cause = target, "target"
                break
        if px is None:
            px, cause = rows[end][4], "clock"
        net = max((px / entry - 1.0) * SIZE - COST, -stop_usd)
        out.append((rows[k][0], rows[end][0], net, cause))
    return out


def run_cont(trades):
    bal = START
    cstart = None
    contests = []          # (result, days)
    for t_open, t_close, net, _c in trades:
        if cstart is None:
            cstart = t_open
        bal += net
        if bal >= PASS:
            contests.append(("pass", (t_close - cstart) / 86400.0))
            bal, cstart = START, None
        elif bal <= FAIL:
            contests.append(("fail", (t_close - cstart) / 86400.0))
            bal, cstart = START, None
    open_res = (bal, cstart is not None)
    return contests, open_res


def three_losses(trades):
    n = 0
    s = [1 if t[2] < 0 else 0 for t in trades]
    for i in range(len(s) - 2):
        if s[i] and s[i + 1] and s[i + 2]:
            n += 1
    return n


half = len(setups) // 2
split_ts = setups[half][3][setups[half][2]][0]
print(f"split at {datetime.fromtimestamp(split_ts, MST)}")

results = {}
for stop_usd in (3.0, 5.0, 7.5, 10.0):
    tr = nets_for(stop_usd)
    nets = [t[2] for t in tr]
    stop_hits = sum(1 for t in tr if t[3] == "stop")
    contests, open_res = run_cont(tr)
    ps = [c for c in contests if c[0] == "pass"]
    fs = [c for c in contests if c[0] == "fail"]
    days_pass = [d for _r, d in ps]
    rate = 100 * len(ps) / max(1, len(contests))
    print(f"\nSTOP ${stop_usd:<5} n={len(nets)} win={100*sum(1 for x in nets if x>0)/len(nets):.1f}% "
          f"mean=${mean(nets):.2f} med=${median(sorted(nets)):.2f} total=${sum(nets):.2f} "
          f"stops={stop_hits}")
    print(f"  continuous: contests={len(contests)} pass={len(ps)} fail={len(fs)} "
          f"rate={rate:.0f}% mean_days_pass={mean(days_pass) if days_pass else 0:.1f} "
          f"median_days={median(days_pass) if days_pass else 0:.1f} "
          f"fastest={min(days_pass) if days_pass else 0:.2f}d "
          f"longest_fail={max((d for _r, d in fs), default=0):.1f}d "
          f"left_open_bal=${open_res[0]:.2f} three_losses={three_losses(tr)}")

    tr2 = [t for t in tr if t[0] >= split_ts]
    c2, o2 = run_cont(tr2)
    p2 = [c for c in c2 if c[0] == "pass"]
    f2 = [c for c in c2 if c[0] == "fail"]
    print(f"  held-back half: contests={len(c2)} pass={len(p2)} fail={len(f2)} "
          f"rate={100*len(p2)/max(1,len(c2)):.0f}% three_losses={three_losses(tr2)} "
          f"left_open=${o2[0]:.2f}")
    results[stop_usd] = {"rate": rate, "contests": len(contests),
                         "pass": len(ps), "fail": len(fs),
                         "mean_days": mean(days_pass) if days_pass else 0,
                         "three": three_losses(tr), "held": 100 * len(p2) / max(1, len(c2))}

best = max(results, key=lambda k: results[k]["rate"])
print(f"\nbest pass rate: ${best} stop at {results[best]['rate']:.0f}% "
      f"({results[best]['pass']} of {results[best]['contests']}), "
      f"held-back {results[best]['held']:.0f}%")
