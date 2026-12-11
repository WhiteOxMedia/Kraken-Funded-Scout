"""diag_bigmove.py — fewer trades, bigger moves (Dec 11).

Anthony's words: "the answer is never more trades it better fewer trades is
how to increase." The small wick is out. This tests big moves only.

Entry: a thrust of 1% (or 2%) inside one 1-minute bar, then the pullback into
       that bar's wick (its midpoint). Nothing smaller.
Target: five times the coin's real round-trip spread, never less than 3%
        (4% in the 2% run). Skip the trade when the wick's own high is closer
        than the target — the move is not there.
Stop: 0.5% of the position. One position. Two-hour cooldown after each buy.
Cost: the coin's own real spread, every trade.

Two runs: 1% thrust / 3% floor and 2% thrust / 4% floor. Full month and the
held-back half (15-30 Sep). This is a test of a shape, not a search; if it
fails, it fails.
"""
import sqlite3

import spread_book as sb

CLOCK, STOP_PCT, COOLDOWN = 120, 0.5, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0
T0, T1, HALF = 1789000000, 1791000000, 1790000000
SIZE = 1000.0

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()


def setups(coins, t0, t1, thrust, floor, keep_far=False):
    out, skipped_far = [], 0
    for p in coins:
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, t0, t1)).fetchall()
        if p not in spreads:
            continue
        need = max(5.0 * spreads[p], floor) / 100.0
        i = 0
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op > 0 and (cl - op) / op >= thrust:
                mid = (hi + lo) / 2
                target = mid * (1 + need)
                if hi < target and not keep_far:   # the wick cannot reach the target
                    skipped_far += 1
                    i += 1
                    continue
                for j in (i + 1, i + 2):
                    if j < len(rows) and rows[j][3] <= mid:
                        out.append((rows[j][0], p, mid, need))
                        i = j
                        break
            i += 1
    return sorted(out), skipped_far


def run(coins, t0, t1, thrust, floor, label, keep_far=False):
    alls, far = setups(coins, t0, t1, thrust, floor, keep_far)
    busy, bal, trades, wins, passes, fails = 0, START, 0, 0, 0, 0
    nets, pass_days, cstart = [], [], None
    for ets, p, entry, need in alls:
        if ets < busy:
            continue
        target, stop = entry * (1 + need), entry * (1 - STOP_PCT / 100)
        rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                           "and ts>? order by ts limit 200", (p, ets)).fetchall()
        px = t2 = None
        for a, h, l, c in rows:
            if l <= stop:
                px, t2 = stop, a
                break
            if h >= target:
                px, t2 = target, a
                break
            if a - ets >= CLOCK * 60:
                px, t2 = c, a
                break
        if px is None:
            continue
        net = (px / entry - 1) * bal - bal * spreads[p] / 100.0
        bal += net
        trades += 1
        nets.append(net)
        wins += 1 if net > 0 else 0
        if cstart is None:
            cstart = ets
        busy = max(t2, ets + COOLDOWN * 60)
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
    print(f"{label}: setups {len(alls)} (skipped: wick too far {far})  trades {trades}  "
          f"{trades/days:.1f}/day  contests {contests}  passes {passes}  fails {fails}")
    if n:
        md = f"{sum(pass_days)/len(pass_days):.1f}" if pass_days else "none"
        print(f"   mean ${sum(nets)/n:+.2f}  median ${nets[n//2]:+.2f}  "
              f"total ${sum(nets):+,.2f}  win rate {wins/n*100:.1f}%  "
              f"mean days to pass {md}")


print("=== 1% THRUST, TARGET max(5x spread, 3%), STOP 0.5%, 2H COOLDOWN ===")
run(pairs, T0, T1, 0.01, 3.0, "all 40, full month")
run(pairs, HALF, T1, 0.01, 3.0, "all 40, held-back half")
print("\n=== 2% THRUST, TARGET max(5x spread, 4%), STOP 0.5%, 2H COOLDOWN ===")
run(pairs, T0, T1, 0.02, 4.0, "all 40, full month")
run(pairs, HALF, T1, 0.02, 4.0, "all 40, held-back half")

print()
print("=== SENSITIVITY: the same rule with the wick-too-far skip REMOVED ===")
run(pairs, T0, T1, 0.01, 3.0, "1% thrust, 3% floor, full month", True)
run(pairs, HALF, T1, 0.01, 3.0, "1% thrust, 3% floor, held-back", True)
run(pairs, T0, T1, 0.02, 4.0, "2% thrust, 4% floor, full month", True)
run(pairs, HALF, T1, 0.02, 4.0, "2% thrust, 4% floor, held-back", True)
