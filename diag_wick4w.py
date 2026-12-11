"""diag_wick4w.py — Anthony's wick rule on four weeks of 1-minute bars.

The rule, exactly: a thrust of +0.5% or more inside one 1-minute bar, then buy
the pullback into the wick, exit at the top of the wick or at +$1.00 net,
whichever comes first. Hard stop $10 (the 1% floor), time stop 10 minutes.

Size $90 (9% of $1,000). Cost 0.08% round trip. One position at a time per
pair. Pass test: $1,000 start, pass $1,120, fail $970, one day one contest.
"""
import sqlite3
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE = 90.0
COST_FRAC = 0.0008
THRUST = 0.005
STOP_USD = 10.0
TAKE_USD = 1.00
TIME_STOP = 10
START, PASS, FAIL = 1000.0, 1120.0, 970.0
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]

trades = []            # (exit_ts, net, why)
thrusts = fills = 0
outcomes = {"wick_top": 0, "take_$1": 0, "stop": 0, "time": 0}
days = set()
for p in pairs:
    rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                       "where pair=? and ts>=? and ts<? order by ts",
                       (p, FROM, TO)).fetchall()
    if len(rows) < 100:
        continue
    i, n = 0, len(rows)
    while i < n - 2:
        o, h, l, c = rows[i][1], rows[i][2], rows[i][3], rows[i][4]
        if o <= 0 or (c - o) / o < THRUST:
            i += 1
            continue
        thrusts += 1
        wick_top = h
        mid = (h + l) / 2.0
        entry = k = None
        for j in (i + 1, i + 2):
            if j < n and rows[j][3] <= mid:
                entry, k = mid, j
                break
        if entry is None:
            i += 1
            continue
        fills += 1
        stop = entry - (STOP_USD + SIZE * COST_FRAC) / SIZE
        take = entry + (TAKE_USD + SIZE * COST_FRAC) / SIZE
        exit_px = why = None
        j = k
        for j in range(k + 1, min(k + 1 + TIME_STOP, n)):
            lo, hi, cl = rows[j][3], rows[j][2], rows[j][4]
            if lo <= stop:
                exit_px, why = stop, "stop"
                break
            if hi >= min(take, wick_top):
                exit_px = min(take, wick_top)
                why = "take_$1" if take <= wick_top else "wick_top"
                break
        if exit_px is None:
            j = min(k + TIME_STOP, n - 1)
            exit_px, why = rows[j][4], "time"
        net = max((exit_px / entry - 1.0) * SIZE - SIZE * COST_FRAC, -STOP_USD)
        trades.append((rows[j][0], net, why))
        outcomes[why] += 1
        days.add(datetime.fromtimestamp(rows[k][0], MST).date())
        i = j + 1

trades.sort()
nets = [t[1] for t in trades]
if not nets:
    print("no setups")
    raise SystemExit
s = sorted(nets)
total = sum(nets)
print(f"F on 4 weeks of 1-minute bars ({len(pairs)} pairs)")
print(f"  closes={len(nets)} win={100*sum(1 for x in nets if x>0)/len(nets):.1f}% "
      f"mean=${mean(nets):.2f} median=${median(s):.2f} total=${total:.2f} "
      f"worst=${s[0]:.2f} top5_share={100*sum(s[-5:])/total if total else 0:.1f}%")
print("  exits:", outcomes)
print(f"  thrusts={thrusts} filled={fills} ({100*fills/max(1,thrusts):.0f}% of thrusts) "
      f"trading days={len(days)}")
print(f"  per day: thrusts {thrusts/max(1,len(days)):.1f}, setups {len(nets)/max(1,len(days)):.1f}")
print(f"  wins to +$1: {outcomes['take_$1']}  wick top: {outcomes['wick_top']}  "
      f"stops: {outcomes['stop']}  time: {outcomes['time']}")


def pass_test(ts_list, label):
    byday = defaultdict(list)
    for t, net, _w in ts_list:
        byday[datetime.fromtimestamp(t, MST).date()].append(net)
    ps = fs = op = 0
    longest = cur = 0
    for d in sorted(byday):
        bal, res = START, "open"
        for net in byday[d]:
            bal += net
            if bal >= PASS:
                res = "pass"
                break
            if bal <= FAIL:
                res = "fail"
                break
        if res == "pass":
            ps += 1
            cur = 0
        elif res == "fail":
            fs += 1
            cur += 1
            longest = max(longest, cur)
        else:
            op += 1
    n = ps + fs + op
    print(f"  PASS {label:<16} days={n:<3} pass={ps:<3} fail={fs:<3} open={op:<3} "
          f"rate={100*ps/max(1,n):.0f}% longest_fail_run={longest}")
    return 100 * ps / max(1, n)


full = pass_test(trades, "4 weeks")
half = len(trades) // 2
second = pass_test(trades[half:], "2nd half")
print(f"\nfull {full:.0f}%  held-back half {second:.0f}%")
