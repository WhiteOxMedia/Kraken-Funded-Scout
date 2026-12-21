"""diag_books_sim.py — books A, B and C over every stored minute (Dec 11).

Each book has its own $1,000, all in, one position, two-hour cooldown, entry
at the push price (first bar open after the signal stamp), and each coin's own
real round-trip spread. The record is printed for the whole stored range and
for each half of it.

A wick : 0.5% thrust, pullback to the midpoint, 1.5% target, 0.3% stop.
B big  : 2% thrust, pullback to the midpoint, 4% target, 0.5% stop.
C break: 0.5% thrust that closes above the highest high of 30 minutes, the
         level holds, target max(5x spread, 1.5%), stop 0.3%.
All: 120-minute clock, two-hour cooldown.
"""
import sqlite3

import spread_book as sb

START, PASS, FAIL = 1000.0, 1120.0, 970.0
CLOCK, COOLDOWN = 120, 120

BOOKS = {
    "A wick": {"thrust": 0.005, "target": 0.015, "stop": 0.003},
    "B big": {"thrust": 0.02, "target": 0.04, "stop": 0.005},
    "C break": {"thrust": 0.005, "target": 0.015, "stop": 0.003, "breakout": True},
}

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()
T0, T1 = con.execute("select min(ts), max(ts) from ohlcv1m").fetchone()


def setups(cfg, t0, t1):
    out = []
    for p in pairs:
        if p not in spreads:
            continue
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, t0, t1)).fetchall()
        i = 30
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op <= 0 or (cl - op) / op < cfg["thrust"]:
                i += 1
                continue
            level = None
            if cfg.get("breakout"):
                level = max(r[2] for r in rows[i - 30:i])
                if cl <= level:
                    i += 1
                    continue
            mid = (hi + lo) / 2
            for j in (i + 1, i + 2):
                if level is not None and (rows[j][3] < level or rows[j][4] < level):
                    continue
                if j < len(rows) and rows[j][3] <= mid:
                    push_at = rows[j][0]
                    fill = float(rows[j + 1][1]) if j + 1 < len(rows) else float(rows[j][4])
                    out.append((push_at, p, fill))
                    i = j
                    break
            i += 1
    return sorted(out)


def run(cfg, t0, t1, label):
    alls = setups(cfg, t0, t1)
    busy, bal, trades, wins, passes, fails = 0, START, 0, 0, 0, 0
    nets, pass_days, cstart = [], [], None
    for push_at, p, fill in alls:
        if push_at < busy:
            continue
        need = max(5.0 * spreads[p] / 100.0, cfg["target"]) if cfg.get("breakout") else cfg["target"]
        target, stop = fill * (1 + need), fill * (1 - cfg["stop"])
        rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                           "and ts>? order by ts limit 200", (p, push_at)).fetchall()
        px = t2 = None
        for a, h, l, c in rows:
            if l <= stop:
                px, t2 = stop, a
                break
            if h >= target:
                px, t2 = target, a
                break
            if a - push_at >= CLOCK * 60:
                px, t2 = c, a
                break
        if px is None:
            continue
        net = (px / fill - 1) * bal - bal * spreads[p] / 100.0
        bal += net
        trades += 1
        nets.append(net)
        wins += 1 if net > 0 else 0
        if cstart is None:
            cstart = push_at
        busy = max(t2, push_at + COOLDOWN * 60)
        if bal >= PASS:
            passes += 1
            pass_days.append((t2 - cstart) / 86400.0)
            bal, cstart = START, None
        elif bal <= FAIL:
            fails += 1
            bal, cstart = START, None
    nets.sort()
    n = len(nets)
    days = (t1 - t0) / 86400.0
    contests = passes + fails
    md = f"{sum(pass_days)/len(pass_days):.1f}" if pass_days else "none"
    print(f"{label}: trades {trades}  {trades/days:.2f}/day  wins {wins}  "
          f"losses {n-wins}  mean ${sum(nets)/n:+.2f}  median ${nets[n//2]:+.2f}  "
          f"total ${sum(nets):+,.2f}" if n else f"{label}: no trades")
    if n:
        print(f"    contests {contests}  passes {passes}  fails {fails}  "
              f"pass rate {passes/contests*100 if contests else 0:.0f}%  "
              f"mean days to pass {md}")


mid = T0 + (T1 - T0) // 2
print(f"stored range: {T0} -> {T1}  ({(T1-T0)/86400:.1f} days), {len(pairs)} pairs\n")
for label, cfg in BOOKS.items():
    run(cfg, T0, T1, f"{label}, whole stored range")
    run(cfg, T0, mid, f"{label}, first half")
    run(cfg, mid, T1, f"{label}, second half")
    print()
