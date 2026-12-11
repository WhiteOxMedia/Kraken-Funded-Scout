"""diag_thrust_filter.py — which thrusts carry a move (Dec 11).

Same 865 setups, same exit: 1.5% target, $10 stop, 120-minute clock, $1,000 in
one position, 0.08% round trip. For every setup this records what was true at
the fill, then measures each condition's n, win rate and mean net.

Fit on the first half only, test on the held-back half.
"""
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

SIZE = 1000.0
COST = SIZE * 0.0008
THRUST = 0.005
STOP_USD = 10.0
START, PASS, FAIL = 1000.0, 1120.0, 970.0
TARGET = 0.015
MINUTES = 120
MST = ZoneInfo("America/Denver")
FROM = datetime(2026, 9, 3, tzinfo=MST).timestamp()
TO = datetime(2026, 10, 1, tzinfo=MST).timestamp()
STOP_PX = (STOP_USD + COST) / SIZE

SPREAD = {"FARTCOINUSD": 0.1264, "PUMPUSD": 0.1302, "FILUSD": 0.0763,
          "WIFUSD": 0.1750, "SOLUSD": 0.0177, "XPLUSD": 0.1322,
          "GRASSUSD": 0.2418, "NEARUSD": 0.0430}

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]

setups = []
minute_count = Counter()
for p in pairs:
    rows = con.execute("select ts, open, high, low, close, volume from ohlcv1m "
                       "where pair=? and ts>=? and ts<? order by ts",
                       (p, FROM, TO)).fetchall()
    if len(rows) < 200:
        continue
    vols = [r[5] or 0.0 for r in rows]
    i, n = 0, len(rows)
    while i < n - 3:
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
        # the exit: 1.5% target, $10 stop, 120-minute clock
        stop = entry - STOP_PX
        target = entry * (1 + TARGET)
        d = datetime.fromtimestamp(rows[k][0], MST).date()
        end = k
        while end + 1 < n and datetime.fromtimestamp(rows[end + 1][0], MST).date() == d:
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
        net = max((px / entry - 1.0) * SIZE - COST, -STOP_USD)
        # what was true at the fill
        look30 = [r[4] for r in rows[max(0, i - 30):i]]
        look120 = [r[4] for r in rows[max(0, i - 120):i]]
        setup = {
            "pair": p, "ts": rows[k][0], "thrust": (c - o) / o * 100,
            "net": net, "cause": cause,
            "hour": datetime.fromtimestamp(rows[k][0], MST).hour,
            "spread": SPREAD.get(p, 0.15),
            "vol_ratio": (vols[i] / (sum(vols[max(0, i - 120):i]) / max(1, len(vols[max(0, i - 120):i])))
                          if sum(vols[max(0, i - 120):i]) > 0 else 1.0),
            "above30": bool(look30) and entry > sum(look30) / len(look30),
            "above120": bool(look120) and entry > sum(look120) / len(look120),
            "pullback": (h - entry) / h * 100 if h else 0.0,
        }
        setups.append(setup)
        minute_count[rows[k][0] // 60] += 1
        i = k + 1

for s in setups:
    s["crowd"] = minute_count[s["ts"] // 60]
setups.sort(key=lambda s: s["ts"])
print(f"setups {len(setups)}  cost ${COST:.2f}  spread table is a fixed estimate per pair")


def table(label, keyfn):
    buckets = defaultdict(list)
    for s in setups:
        buckets[keyfn(s)].append(s["net"])
    print(f"\n{label}")
    rows = []
    for k in buckets:
        v = buckets[k]
        rows.append((k, len(v), 100 * sum(1 for x in v if x > 0) / len(v), mean(v)))
    for k, n, w, m in sorted(rows, key=lambda r: str(r[0])):
        print(f"  {str(k):<22} n={n:<4} win={w:>5.1f}% mean=${m:>7.2f}")
    return rows


def thrust_bucket(s):
    t = s["thrust"]
    if t < 0.75:
        return "0.5-0.75%"
    if t < 1.0:
        return "0.75-1%"
    if t < 2.0:
        return "1-2%"
    return "over 2%"


table("THRUST SIZE", thrust_bucket)
table("PAIR", lambda s: s["pair"])
table("SPREAD", lambda s: "under 0.1%" if s["spread"] < 0.1 else ("0.1-0.15%" if s["spread"] < 0.15 else "over 0.15%"))
table("HOUR (Denver)", lambda s: f"{s['hour']:02d}")
table("VOLUME vs its 120-min average", lambda s: "under 1x" if s["vol_ratio"] < 1 else ("1-2x" if s["vol_ratio"] < 2 else ("2-5x" if s["vol_ratio"] < 5 else "over 5x")))
table("ABOVE 30-min average", lambda s: "above" if s["above30"] else "below")
table("ABOVE 120-min average", lambda s: "above" if s["above120"] else "below")
table("PULLBACK DEPTH", lambda s: "under 0.25%" if s["pullback"] < 0.25 else ("0.25-0.5%" if s["pullback"] < 0.5 else "over 0.5%"))
table("THRUSTS IN THE SAME MINUTE", lambda s: "1" if s["crowd"] <= 1 else ("2-3" if s["crowd"] <= 3 else "4+"))

# ── fit on the first half, test on the second ────────────────────────────
half = len(setups) // 2
fit, test = setups[:half], setups[half:]
print(f"\nsplit at {datetime.fromtimestamp(test[0]['ts'], MST)}")


def stats(rows):
    if not rows:
        return (0, 0.0, 0.0)
    v = [r["net"] for r in rows]
    return (len(v), 100 * sum(1 for x in v if x > 0) / len(v), mean(v))


def show(name, rows):
    n, w, m = stats(rows)
    print(f"  {name:<34} n={n:<4} win={w:>5.1f}% mean=${m:>7.2f} "
          f"total=${sum(r['net'] for r in rows):>9.2f} med=${median([r['net'] for r in rows]) if rows else 0:>7.2f}")
    return n, w, m


def is_1to2(s):
    return 1.0 <= s["thrust"] < 2.0


def is_2plus(s):
    return s["thrust"] >= 2.0


def crowd_1(s):
    return s["crowd"] <= 1


def above30(s):
    return s["above30"]


combos = [
    ("thrust 1-2%", is_1to2),
    ("thrust over 2%", is_2plus),
    ("one thrust that minute", crowd_1),
    ("above 30-min average", above30),
    ("thrust over 2% + above 30", lambda s: is_2plus(s) and above30(s)),
    ("thrust 1-2% + one-only", lambda s: is_1to2(s) and crowd_1(s)),
    ("over 2% + one-only", lambda s: is_2plus(s) and crowd_1(s)),
    ("over 2% + one-only + above30",
     lambda s: is_2plus(s) and crowd_1(s) and above30(s)),
]
print("\nCONDITIONS — fit half, then the held-back half")
for name, fn in combos:
    show(name + " [fit]", [s for s in fit if fn(s)])
    show(name + " [TEST]", [s for s in test if fn(s)])

# ── the pair filter, fitted on the first half only ───────────────────────
print("\nPAIR FILTER — chosen on the fit half, tested on the held-back half")
kept = []
for p in sorted({s["pair"] for s in setups}):
    n, w, m = stats([s for s in fit if s["pair"] == p])
    if n >= 20 and m > 0:
        kept.append(p)
    print(f"  {p:<12} fit n={n:<4} mean=${m:>7.2f}  {'KEEP' if p in kept else 'drop'}")
print("  kept:", kept)
show("kept pairs [fit]", [s for s in fit if s["pair"] in kept])
show("kept pairs [TEST]", [s for s in test if s["pair"] in kept])
show("kept pairs + thrust 1-2% [TEST]",
     [s for s in test if s["pair"] in kept and 1.0 <= s["thrust"] < 2.0])
show("kept pairs + thrust >=0.75% [TEST]",
     [s for s in test if s["pair"] in kept and s["thrust"] >= 0.75])

best = None
for name, fn in combos:
    n, w, m = stats([s for s in fit if fn(s)])
    if n >= 30 and (best is None or m > best[2]):
        best = (name, fn, m)
name, fn, m = best
print(f"\nchosen on the fit half: {name} (mean ${m:.2f})")

days_all = {(s["ts"] // 86400) for s in setups}
sel = [s for s in setups if fn(s)]
print(f"filtered: {len(sel)} trades over {len(days_all)} days = {len(sel)/len(days_all):.1f} a day")
show("filtered, all four weeks", sel)
show("filtered, held-back half only", [s for s in test if fn(s)])

byday = defaultdict(list)
for s in sel:
    byday[datetime.fromtimestamp(s["ts"], MST).date()].append(s["net"])
for label, dd in (("four weeks", byday),
                  ("held-back half", {d: v for d, v in byday.items()
                                      if d >= datetime.fromtimestamp(test[0]["ts"], MST).date()})):
    ps = fs = op = 0
    for d in sorted(dd):
        bal, r = START, "open"
        for net in dd[d]:
            bal += net
            if bal >= PASS:
                r = "pass"
                break
            if bal <= FAIL:
                r = "fail"
                break
        if r == "pass":
            ps += 1
        elif r == "fail":
            fs += 1
        else:
            op += 1
    n = ps + fs + op
    print(f"  PASS {label:<16} days={n:<3} pass={ps:<3} fail={fs:<3} open={op:<3} "
          f"rate={100*ps/max(1,n):.0f}%")

v = [s["net"] for s in sel]
if v:
    m = mean(v)
    print(f"\nat ${m:.2f} a trade and {len(sel)/len(days_all):.1f} a day, a day earns "
          f"${m*len(sel)/len(days_all):.2f}; $120 needs {120/m:.0f} trades"
          if m > 0 else f"\nnegative mean ${m:.2f}: a $120 day is out of reach")
