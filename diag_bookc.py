"""diag_bookc.py — Book C: wait for the real breakout (Dec 11).

Anthony: "sometimes we have to wait for the expected breakout this helps time
it better with the real breakout and not be fooled by the false breakouts."

A setup is ACCEPTED when:
  - the thrust bar (+0.5% in one minute) closes ABOVE the highest high of the
    previous 30 minutes (the broken level), and
  - the pullback bar holds at or above that level, and
  - no bar before the fill closes below it.
Everything else is REJECTED, and the rejected trades are still priced at the
same exit, so the filter's saving or cost shows in dollars.

Entry at the push price (first bar open at or after the signal stamp), target
max(5x the coin's real spread, 1.5%), stop 0.3%, 120-minute clock, two-hour
cooldown, all in, one position, 40 coins.
"""
import sqlite3

import spread_book as sb

THRUST, CLOCK, COOLDOWN = 0.005, 120, 120
TARGET_FLOOR, STOP_PCT = 0.015, 0.003
T0, T1, HALF = 1789000000, 1791000000, 1790000000
START, PASS, FAIL = 1000.0, 1120.0, 970.0

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = sb.pairs()
spreads = sb.last_hour()


def setups(t0, t1):
    out = []
    for p in pairs:
        if p not in spreads:
            continue
        rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                           "and ts between ? and ? order by ts", (p, t0, t1)).fetchall()
        i = 30
        while i < len(rows) - 2:
            ts, op, hi, lo, cl = rows[i]
            if op <= 0 or (cl - op) / op < THRUST:
                i += 1
                continue
            level = max(r[2] for r in rows[i - 30:i])
            broke = cl > level
            mid = (hi + lo) / 2
            for j in (i + 1, i + 2):
                if j < len(rows) and rows[j][3] <= mid:
                    held = rows[j][3] >= level and rows[j][4] >= level
                    push_at = rows[j][0]
                    fill = rows[j + 1][1] if j + 1 < len(rows) else rows[j][4]
                    out.append((push_at, p, float(fill), broke and held, level))
                    i = j
                    break
            i += 1
    return sorted(out)


def run(t0, t1, label):
    alls = setups(t0, t1)
    res = {}
    for want in (True, False):
        busy, bal, trades, wins = 0, START, 0, 0
        nets, passes, fails = [], 0, 0
        for push_at, p, fill, ok, level in alls:
            if ok != want or push_at < busy:
                continue
            need = max(5.0 * spreads[p] / 100.0, TARGET_FLOOR)
            target, stop = fill * (1 + need), fill * (1 - STOP_PCT)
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
            busy = max(t2, push_at + COOLDOWN * 60)
            if bal >= PASS:
                passes += 1
                bal = START
            elif bal <= FAIL:
                fails += 1
                bal = START
        nets.sort()
        n = len(nets)
        res[want] = (trades, (sum(nets) / n if n else 0.0), sum(nets),
                     (wins / n * 100 if n else 0.0), passes, fails)
    a = res[True]
    r = res[False]
    print(f"{label}")
    print(f"  accepted: thrusts {a[0]}  mean ${a[1]:+.2f}  total ${a[2]:+,.2f}  "
          f"win {a[3]:.0f}%  contests {a[4]+a[5]} passes {a[4]}")
    print(f"  rejected: thrusts {r[0]}  mean ${r[1]:+.2f}  total ${r[2]:+,.2f}  "
          f"win {r[3]:.0f}%  contests {r[4]+r[5]} passes {r[4]}")
    print(f"  the filter {'SAVED' if a[1] > r[1] else 'COST'} "
          f"${abs(a[1]-r[1]):.2f} a trade")


print("=== BOOK C, FULL MONTH ===")
run(T0, T1, "September")
print("\n=== BOOK C, HELD-BACK HALF (15-30 Sep) ===")
run(HALF, T1, "held-back")
