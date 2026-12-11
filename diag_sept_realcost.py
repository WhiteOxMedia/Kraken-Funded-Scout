"""diag_sept_realcost.py — September with each coin's REAL spread (Dec 11).

Same setups, same rule, same one-position book. The only change: each coin is
charged its own round-trip spread measured from the live book, not 0.08%.
Two runs: every coin, and only the coins that pass the cost gate.
"""
import json
import sqlite3

import spread_book as sb

THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
T0, T1 = 1789000000, 1791000000      # September 2026

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()
ok, bad = sb.gate()
passing = {p for p, _ in ok}


def run(coins: dict[str, float], label: str):
    setups = []
    for p, cost in coins.items():
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, T0, T1)).fetchall()
        i = 0
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op > 0 and (cl - op) / op >= THRUST:
                mid = (hi + lo) / 2
                for j in (i + 1, i + 2):
                    if j < len(rows) and rows[j][3] <= mid:
                        setups.append((rows[j][0], p, mid, cost))
                        i = j
                        break
            i += 1
    setups.sort()
    bal, trades, passes, fails, nets = START, 0, 0, 0, []
    busy_until = 0
    for ets, p, entry, cost in setups:
        if ets < busy_until:
            continue
        stop, target = entry * (1 - STOP_PCT), entry * (1 + TARGET)
        rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                           "and ts>? order by ts limit 200", (p, ets)).fetchall()
        cause = px = None
        for t2, h2, l2, c2 in rows:
            if l2 <= stop:
                cause, px = "stop", stop
                break
            if h2 >= target:
                cause, px = "target", target
                break
            if t2 - ets >= CLOCK * 60:
                cause, px = "clock", c2
                break
        if not cause:
            continue
        busy_until = t2
        net = (px / entry - 1) * bal - bal * cost / 100.0
        bal += net
        trades += 1
        nets.append(net)
        if bal >= PASS:
            passes += 1
            bal = START
        elif bal <= FAIL:
            fails += 1
            bal = START
    nets.sort()
    n = len(nets)
    print(f"{label}: coins {len(coins)}  trades {trades}  contests {passes+fails}  "
          f"passes {passes}  fails {fails}  "
          f"pass rate {passes/(passes+fails)*100 if passes+fails else 0:.0f}%")
    if n:
        print(f"   mean ${sum(nets)/n:+.2f}  median ${nets[n//2]:+.2f}  "
              f"total ${sum(nets):+,.2f}")


all_coins = {p: spreads.get(p, 0.08) for p in pairs}
run(all_coins, "ALL 40, real spread")
run({p: spreads[p] for p in passing if p in spreads}, "GATE PASSERS only, real spread")
run({p: 0.08 for p in pairs}, "ALL 40, the old 0.08% (for comparison)")
