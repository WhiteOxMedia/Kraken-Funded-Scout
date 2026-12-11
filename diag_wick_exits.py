"""diag_wick_exits.py — the same wick entries, different exits (Dec 11).

Entry is fixed: a +0.5% thrust inside one 1-minute bar, then a buy at the
pullback into that bar's midpoint within two minutes. Size $90, cost 0.08%
round trip, stop $10 (the 1% floor) on every rule.

X1 current: wick top, +$1.00, $10 stop, 10-minute time stop.
X2 breakeven: at +0.3% move the stop to entry, then use the wick top.
X3 trail 0.2% behind the high, no time stop.
X4 trail 0.5% behind the high, no time stop.
X5 fixed take $2.00 and $3.00, $10 stop, 60-minute time stop.
X6 hold to the end of the day, $10 stop.
X7 the best parts combined.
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
START, PASS, FAIL = 1000.0, 1120.0, 970.0
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()
STOP_PX_FRAC = (STOP_USD + SIZE * COST_FRAC) / SIZE

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]

setups = []       # (pair, entry, k, wick_top, rows)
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
        mid = (h + l) / 2.0
        entry = k = None
        for j in (i + 1, i + 2):
            if j < n and rows[j][3] <= mid:
                entry, k = mid, j
                break
        if entry is None:
            i += 1
            continue
        setups.append((p, entry, k, h, rows))
        i = k + 1

print(f"setups: {len(setups)}")


def day_end_idx(rows, k):
    d = datetime.fromtimestamp(rows[k][0], MST).date()
    j = k
    while j + 1 < len(rows) and datetime.fromtimestamp(rows[j + 1][0], MST).date() == d:
        j += 1
    return j


def run(name, fn, collect=None):
    nets, why, holds = [], defaultdict(int), []
    for p, entry, k, wick_top, rows in setups:
        stop = entry - STOP_PX_FRAC
        res = fn(rows, entry, stop, wick_top, k)
        px, cause, j = res
        net = max((px / entry - 1.0) * SIZE - SIZE * COST_FRAC, -STOP_USD)
        nets.append(net)
        why[cause] += 1
        holds.append(rows[j][0] - rows[k][0])
        if collect is not None:
            collect.append((rows[j][0], net, cause, rows, j))
    s = sorted(nets)
    total = sum(nets)
    out = {"name": name, "n": len(nets),
           "win": round(100 * sum(1 for x in nets if x > 0) / len(nets), 1),
           "mean": round(mean(nets), 2), "median": round(median(s), 2),
           "total": round(total, 2), "worst": round(s[0], 2),
           "hold_min": round(mean(holds) / 60.0, 1), "why": dict(why)}
    print(f"{name:<26} n={out['n']:<4} win={out['win']:>5}% mean=${out['mean']:>6.2f} "
          f"med=${out['median']:>6.2f} total=${out['total']:>8.2f} worst=${out['worst']:>6.2f} "
          f"hold={out['hold_min']}m {dict(why)}")
    return out


def x1(rows, entry, stop, wick_top, k):
    take = entry + (1.0 + SIZE * COST_FRAC) / SIZE
    end = day_end_idx(rows, k)
    for j in range(k + 1, min(k + 1 + 10, end + 1)):
        lo, hi = rows[j][3], rows[j][2]
        if lo <= stop:
            return stop, "stop", j
        if hi >= min(take, wick_top):
            return min(take, wick_top), ("take" if take <= wick_top else "wick"), j
    j = min(k + 10, end)
    return rows[j][4], "time", j


def breakeven(rows, entry, stop, wick_top, k):
    end = day_end_idx(rows, k)
    moved = False
    for j in range(k + 1, end + 1):
        hi, lo = rows[j][2], rows[j][3]
        if hi >= entry * 1.003:
            moved = True
        if lo <= (entry if moved else stop):
            return (entry if moved else stop), ("be_stop" if moved else "stop"), j
        if hi >= wick_top:
            return wick_top, "wick", j
    return rows[end][4], "day", end


x3_trail = None


def trail(pct):
    def _r(rows, entry, stop, wick_top, k):
        peak = entry
        end = day_end_idx(rows, k)
        for j in range(k + 1, end + 1):
            peak = max(peak, rows[j][2])
            lvl = max(stop, peak * (1 - pct / 100.0))
            if rows[j][3] <= lvl:
                return lvl, "trail", j
        return rows[end][4], "day", end
    return _r


def take(take_usd, minutes):
    def _r(rows, entry, stop, wick_top, k):
        target = entry + (take_usd + SIZE * COST_FRAC) / SIZE
        end = day_end_idx(rows, k)
        for j in range(k + 1, min(k + 1 + minutes, end + 1)):
            if rows[j][3] <= stop:
                return stop, "stop", j
            if rows[j][2] >= target:
                return target, f"take${take_usd:.0f}", j
        j = min(k + minutes, end)
        return rows[j][4], "time", j
    return _r


def hold_day(rows, entry, stop, wick_top, k):
    end = day_end_idx(rows, k)
    for j in range(k + 1, end + 1):
        if rows[j][3] <= stop:
            return stop, "stop", j
    return rows[end][4], "day", end


def x7(rows, entry, stop, wick_top, k):
    """The best parts: a 0.5% trail once the trade has paid, the $10 floor
    before that, and no wick-top cap."""
    peak = entry
    moved = False
    end = day_end_idx(rows, k)
    for j in range(k + 1, end + 1):
        peak = max(peak, rows[j][2])
        if peak >= entry * 1.003:
            moved = True
        lvl = max(entry if moved else stop, peak * 0.995)
        if rows[j][3] <= lvl:
            return lvl, ("be" if moved and lvl <= entry else "trail"), j
    return rows[end][4], "day", end


res = []
collected = []
res.append(run("X1 current", x1, collect=collected))
res.append(run("X2 breakeven", breakeven))
x3_trail = trail(0.2)
res.append(run("X3 trail 0.2%", x3_trail))
res.append(run("X4 trail 0.5%", trail(0.5)))
res.append(run("X5 take $2 / 60m", take(2.0, 60)))
res.append(run("X5b take $3 / 60m", take(3.0, 60)))
res.append(run("X6 hold day", hold_day))
res.append(run("X7 combined", x7))

# ── what the 10-minute time-stop trades did after minute 10 ───────────────
print("\nTHE 275 TIME-STOP TRADES — what they did after minute 10:")
up = flat = down = 0
deltas = []
for t1, net, cause, rows, j in collected:
    if cause != "time":
        continue
    lvl = rows[j][4]
    later = [rows[x][4] for x in range(j + 1, min(j + 31, len(rows)))]
    if not later:
        continue
    d = (later[-1] / lvl - 1.0) * 100
    deltas.append(d)
    if d > 0.1:
        up += 1
    elif d < -0.1:
        down += 1
    else:
        flat += 1
print(f"  n={len(deltas)} up={up} flat={flat} down={down} "
      f"mean 30-min move after the cut={mean(deltas):+.2f}%")

best = max([r for r in res if r["name"] != "X1 current"], key=lambda r: r["mean"])
print(f"\nbest by mean: {best['name']} ${best['mean']} mean, ${best['total']} total")

# the pass test on the best exit, one day one contest
for label, fn in ((best["name"], None),):
    pass
nets_by_day = defaultdict(list)
for p, entry, k, wick_top, rows in setups:
    px, cause, j = x3_trail(rows, entry, entry - STOP_PX_FRAC, wick_top, k)
    net = max((px / entry - 1.0) * SIZE - SIZE * COST_FRAC, -STOP_USD)
    nets_by_day[datetime.fromtimestamp(rows[j][0], MST).date()].append(net)


def pass_test(by_day):
    ps = fs = op = 0
    longest = cur = 0
    for d in sorted(by_day):
        bal, res = START, "open"
        for net in by_day[d]:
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
    return n, ps, fs, op, longest


n, ps, fs, op, longest = pass_test(nets_by_day)
print(f"PASS TEST {best['name']}: days={n} pass={ps} fail={fs} open={op} "
      f"rate={100*ps/max(1,n):.0f}% longest_fail_run={longest}")
half = sorted(nets_by_day)[len(nets_by_day) // 2:]
n2, ps2, fs2, op2, l2 = pass_test({d: nets_by_day[d] for d in half})
print(f"PASS TEST 2nd half: days={n2} pass={ps2} fail={fs2} open={op2} "
      f"rate={100*ps2/max(1,n2):.0f}%")
