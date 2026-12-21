"""diag_cooldown.py — Anthony's two-hour cooldown, tested cleanly (Dec 11).

His rule: after any entry, no new entry for 120 minutes, whatever happens to
the trade. This is a rule, not a bug, so it is measured as one.

Same tape, same rule, same cost: wick entry (thrust + pullback to the midpoint),
1.5% target, 0.3% stop, 120-minute clock, one position, $1,000 start, pass
+12%, fail -3%, each coin charged its real round-trip spread.

Runs: all 40 pairs, the 9 cost-gate pairs, with and without the cooldown, and
the held-back half of the month (15-30 Sep) with the cooldown.
"""
import sqlite3
from datetime import datetime

import spread_book as sb

THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
T0, T1 = 1789000000, 1791000000
HALF = 1790000000          # 15 Sep
SIZE = 1000.0

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()
ok, _bad = sb.gate(0.3)
passing = [p for p, _ in ok if p in spreads]


def setups(coins, t0, t1):
    out = []
    for p in coins:
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, t0, t1)).fetchall()
        i = 0
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op > 0 and (cl - op) / op >= THRUST:
                mid = (hi + lo) / 2
                for j in (i + 1, i + 2):
                    if j < len(rows) and rows[j][3] <= mid:
                        out.append((rows[j][0], p, mid))
                        i = j
                        break
            i += 1
    return sorted(out)


def run(coins, t0, t1, cooldown_min: int, label: str):
    alls = setups(coins, t0, t1)
    busy, busy_kind = 0, "exit"
    bal, trades, passes, fails = START, 0, 0, 0
    nets, pass_days = [], []
    cstart = None
    for ets, p, entry in alls:
        if ets < busy:
            continue
        target, stop = entry * (1 + TARGET), entry * (1 - STOP_PCT)
        rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                           "and ts>? order by ts limit 200", (p, ets)).fetchall()
        px = t2 = None
        cause = None
        for a, h, l, c in rows:
            if l <= stop:
                px, t2, cause = stop, a, "stop"
                break
            if h >= target:
                px, t2, cause = target, a, "target"
                break
            if a - ets >= CLOCK * 60:
                px, t2, cause = c, a, "clock"
                break
        if px is None:
            continue
        net = (px / entry - 1) * bal - bal * spreads[p] / 100.0
        bal += net
        trades += 1
        nets.append(net)
        if cstart is None:
            cstart = ets
        busy = max(t2, ets + cooldown_min * 60) if cooldown_min else t2
        if bal >= PASS:
            passes += 1
            pass_days.append((t2 - cstart) / 86400.0)
            bal, cstart = START, None
        elif bal <= FAIL:
            fails += 1
            bal, cstart = START, None
    nets.sort()
    n = len(nets)
    contests = passes + fails
    print(f"{label}: trades {trades}  contests {contests}  passes {passes}  "
          f"fails {fails}  pass rate {passes/contests*100 if contests else 0:.0f}%")
    if n:
        print(f"   mean ${sum(nets)/n:+.2f}  median ${nets[n//2]:+.2f}  "
              f"total ${sum(nets):+,.2f}  "
              f"mean days to pass {sum(pass_days)/len(pass_days):.1f}" if pass_days
              else f"   mean ${sum(nets)/n:+.2f}  median ${nets[n//2]:+.2f}  "
                   f"total ${sum(nets):+,.2f}  no passes")


print("=== FULL MONTH ===")
run(pairs, T0, T1, 0, "all 40, no cooldown  ")
run(pairs, T0, T1, 120, "all 40, 2h cooldown")
run(passing, T0, T1, 0, "9 gate, no cooldown ")
run(passing, T0, T1, 120, "9 gate, 2h cooldown")
print("\n=== HELD-BACK HALF (15-30 Sep) ===")
run(pairs, HALF, T1, 120, "all 40, 2h cooldown")
run(passing, HALF, T1, 120, "9 gate, 2h cooldown")
