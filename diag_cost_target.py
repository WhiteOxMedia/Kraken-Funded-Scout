"""diag_cost_target.py — real cost and targets against it (Dec 11).

Kraken Funded states in writing: "no trading commissions during the challenge
or in the funded state ... Prices do include a 0.04% spread on each side."
So the round trip is 0.08% of the position, and that is what this charges.

Anthony's $1,000 tier rule: ONE position, the whole $1,000, no split.
Stop $10 (1% of the start). Time stop 120 minutes.
Targets: 0.5%, 0.75%, 1.0%, 1.5% of the position, each with a 0.3% trail option.
"""
import sqlite3
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE = 1000.0
COST_FRAC = 0.0008          # 0.04% each side, stated by Kraken Funded
THRUST = 0.005
STOP_USD = 10.0
START, PASS, FAIL = 1000.0, 1120.0, 970.0
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()
STOP_PX_FRAC = (STOP_USD + SIZE * COST_FRAC) / SIZE
COST = SIZE * COST_FRAC

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]
setups = []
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

print(f"setups: {len(setups)}  size ${SIZE:,.0f}  cost ${COST:.2f} round trip (0.08%)")


def day_end(rows, k):
    d = datetime.fromtimestamp(rows[k][0], MST).date()
    j = k
    while j + 1 < len(rows) and datetime.fromtimestamp(rows[j + 1][0], MST).date() == d:
        j += 1
    return j


def rule(target_pct, trail_pct=None, minutes=120):
    def _r(rows, entry, k):
        stop = entry - STOP_PX_FRAC
        target = entry * (1 + target_pct / 100.0) if target_pct else None
        peak = entry
        end = min(k + minutes, day_end(rows, k))
        for j in range(k + 1, end + 1):
            hi, lo = rows[j][2], rows[j][3]
            peak = max(peak, hi)
            if lo <= stop:
                return stop, "stop", j
            if target and hi >= target:
                return target, "target", j
            if trail_pct:
                lvl = peak * (1 - trail_pct / 100.0)
                if lo <= lvl:
                    return lvl, "trail", j
        return rows[end][4], "clock", end
    return _r


def run(name, fn):
    nets, why, holds, marks = [], defaultdict(int), [], []
    for p, entry, k, wick, rows in setups:
        px, cause, j = fn(rows, entry, k)
        net = max((px / entry - 1.0) * SIZE - COST, -STOP_USD)
        nets.append(net)
        why[cause] += 1
        holds.append(rows[j][0] - rows[k][0])
        marks.append((rows[j][0], net))
    s = sorted(nets)
    total = sum(nets)
    out = {"name": name, "n": len(nets),
           "win": round(100 * sum(1 for x in nets if x > 0) / len(nets), 1),
           "mean": round(mean(nets), 2), "median": round(median(s), 2),
           "total": round(total, 2), "worst": round(s[0], 2),
           "hold": round(mean(holds) / 60.0, 1), "why": dict(why),
           "marks": marks}
    print(f"{name:<24} n={out['n']:<4} win={out['win']:>5}% mean=${out['mean']:>7.2f} "
          f"med=${out['median']:>7.2f} total=${out['total']:>9.2f} worst=${out['worst']:>7.2f} "
          f"hold={out['hold']}m {dict(why)}")
    return out


res = []
for pct in (0.5, 0.75, 1.0, 1.5):
    res.append(run(f"target {pct}%", rule(pct)))
    res.append(run(f"target {pct}% + trail 0.3%", rule(pct, 0.3)))
# the free trail with no fixed target
res.append(run("trail 0.3% only", rule(None, 0.3)))

best_mean = max(res, key=lambda r: r["mean"])
best_total = max(res, key=lambda r: r["total"])
print(f"\nmost money per trade: {best_mean['name']} ${best_mean['mean']}  "
      f"best total: {best_total['name']} ${best_total['total']}")

# ── pass test on the best per trade, one day one contest ──────────────────
byday = defaultdict(list)
for t, net in best_mean["marks"]:
    byday[datetime.fromtimestamp(t, MST).date()].append(net)
ps = fs = op = 0
longest = cur = 0
for d in sorted(byday):
    bal, r = START, "open"
    for net in byday[d]:
        bal += net
        if bal >= PASS:
            r = "pass"
            break
        if bal <= FAIL:
            r = "fail"
            break
    if r == "pass":
        ps += 1
        cur = 0
    elif r == "fail":
        fs += 1
        cur += 1
        longest = max(longest, cur)
    else:
        op += 1
days = ps + fs + op
print(f"PASS {best_mean['name']}: days={days} pass={ps} fail={fs} open={op} "
      f"rate={100*ps/max(1,days):.0f}% longest_fail_run={longest}")

half = sorted(byday)[len(byday) // 2:]
ps2 = fs2 = op2 = 0
for d in half:
    bal, r = START, "open"
    for net in byday[d]:
        bal += net
        if bal >= PASS:
            r = "pass"
            break
        if bal <= FAIL:
            r = "fail"
            break
    if r == "pass":
        ps2 += 1
    elif r == "fail":
        fs2 += 1
    else:
        op2 += 1
print(f"PASS 2nd half: days={len(half)} pass={ps2} fail={fs2} open={op2} "
      f"rate={100*ps2/max(1,len(half)):.0f}%")

if best_mean["mean"] > 0:
    need = 120.0 / best_mean["mean"]
    perday = best_mean["n"] / len(byday)
    print(f"\n$120 needs {need:.1f} trades at ${best_mean['mean']:.2f}; "
          f"the tape gives {perday:.1f} setups a day, so {need/perday:.1f} days")
else:
    print(f"\nno positive mean: ${best_mean['mean']:.2f} a trade; "
          f"$120 would need {120/abs(best_mean['mean']):.0f} trades to break even, and it never adds up")

# ── X1 and X3 at the real cost, for the record ────────────────────────────
print("\nX1 and X3 at the real cost (0.08%):")


def x1(rows, entry, k):
    stop = entry - STOP_PX_FRAC
    take = entry + (1.0 + COST) / SIZE
    wick = setups_wick[(entry, k)] if False else None
    end = min(k + 10, day_end(rows, k))
    for j in range(k + 1, end + 1):
        if rows[j][3] <= stop:
            return stop, "stop", j
    return rows[end][4], "clock", end


# X3: trail 0.2% behind the high, no time stop
def x3(rows, entry, k):
    stop = entry - STOP_PX_FRAC
    peak = entry
    end = day_end(rows, k)
    for j in range(k + 1, end + 1):
        peak = max(peak, rows[j][2])
        lvl = max(stop, peak * 0.998)
        if rows[j][3] <= lvl:
            return lvl, "trail", j
    return rows[end][4], "day", end


for nm, fn in (("X3 trail 0.2%", x3),):
    nets = []
    for p, entry, k, wick, rows in setups:
        px, _c, _j = fn(rows, entry, k)
        nets.append(max((px / entry - 1.0) * SIZE - COST, -STOP_USD))
    print(f"  {nm:<18} mean=${mean(nets):.2f} median=${median(sorted(nets)):.2f} "
          f"total=${sum(nets):.2f} worst=${min(nets):.2f}")
