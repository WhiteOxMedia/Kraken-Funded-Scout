"""diag_pushstamp.py — the cost of entering when the push fires (Dec 11).

Anthony enters when the Scout fires "Buy X now", not at the wick midpoint.
This puts both entries on the same setups and prints the difference in
dollars per trade.

  push_at   the stamp the signal fires (the pullback bar)
  fill      the first bar open at or after push_at
  midpoint  the wick midpoint, kept for comparison only

Clock, target and stop are measured from the fill, and the clock starts at
push_at. Cost is each coin's real round-trip spread. One position, all in,
two-hour cooldown after each entry.
"""
import sqlite3

import spread_book as sb

CLOCK, COOLDOWN = 120, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
T0, T1 = 1789000000, 1791000000
SIZE = 1000.0

SHAPES = {"A wick": (0.005, 0.015, 0.003), "B big": (0.02, 0.04, 0.005)}

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()


def setups(thrust):
    out = []
    for p in pairs:
        if p not in spreads:
            continue
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, T0, T1)).fetchall()
        i = 0
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op > 0 and (cl - op) / op >= thrust:
                mid = (hi + lo) / 2
                for j in (i + 1, i + 2):
                    if j < len(rows) and rows[j][3] <= mid:
                        push_at = rows[j][0]
                        fill = rows[j + 1][1] if j + 1 < len(rows) else rows[j][4]
                        out.append((push_at, p, float(fill), mid))
                        i = j
                        break
            i += 1
    return sorted(out)


def run(thrust, target, stop, label):
    alls = setups(thrust)
    for mode in ("push", "mid"):
        busy, bal, trades, wins, passes, fails = 0, START, 0, 0, 0, 0
        nets = []
        for push_at, p, fill, mid in alls:
            if push_at < busy:
                continue
            entry = fill if mode == "push" else mid
            target_px = entry * (1 + target)
            stop_px = entry * (1 - stop)
            rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                               "and ts>? order by ts limit 200", (p, push_at)).fetchall()
            px = t2 = None
            for a, h, l, c in rows:
                if l <= stop_px:
                    px, t2 = stop_px, a
                    break
                if h >= target_px:
                    px, t2 = target_px, a
                    break
                if a - push_at >= CLOCK * 60:
                    px, t2 = c, a
                    break
            if px is None:
                continue
            net = (px / entry - 1) * bal - bal * spreads[p] / 100.0
            bal += net
            trades += 1
            nets.append(net)
            wins += 1 if net > 0 else 0
            busy = max(t2, push_at + COOLDOWN * 60)
            if bal >= PASS:
                passes += 1
                bal = START
            elif bal <= FAIL:
                fails += 1
                bal = START
        nets.sort()
        n = len(nets)
        print(f"  {label} enter at {mode:<4}: trades {trades}  mean "
              f"${sum(nets)/n:+.2f}  win {wins/n*100:.0f}%  total ${sum(nets):+,.2f}  "
              f"contests {passes+fails} passes {passes}" if n else f"  {label} {mode}: no trades")


for label, (thrust, target, stop) in SHAPES.items():
    print(f"=== {label} ===")
    run(thrust, target, stop, label)

print("\n=== THE DELAY ITSELF, in dollars a trade ===")
for label, (thrust, _t, _s) in SHAPES.items():
    alls = setups(thrust)
    diffs = [(mid - fill) / mid * SIZE for _p_at, _p, fill, mid in alls if mid]
    if not diffs:
        print(f"  {label}: no setups")
        continue
    diffs.sort()
    n = len(diffs)
    print(f"  {label}: setups {n}  the push price is ${sum(diffs)/n:+.2f} a trade "
          f"away from the midpoint (median ${diffs[n//2]:+.2f})")
