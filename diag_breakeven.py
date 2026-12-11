"""diag_breakeven.py — what would have to be true? No fitting (Dec 11).

On the 9 coins that pass the cost gate, with each coin's real round-trip
spread, this prints:
  - the mean net of the average trade and the win rate at the current rule
    (1.5% target, 0.3% stop, 120-minute clock);
  - the target that a 1.5%-target trade would need for the mean to clear zero
    at the measured win rate;
  - a grid of targets and stops, so the answer is "does anything on this tape
    get there", not "which one do I like".

Reads only. Sends nothing.
"""
import sqlite3

import spread_book as sb

THRUST, CLOCK = 0.005, 120
T0, T1 = 1789000000, 1791000000
SIZE = 1000.0

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
spreads = sb.last_hour()
ok, _bad = sb.gate(0.3)
coins = {p: spreads[p] / 100.0 for p, _s in ok if p in spreads}


def setups(p: str):
    rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                       "and ts between ? and ? order by ts", (p, T0, T1)).fetchall()
    out = []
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
    return out


all_setups = sorted(s for p in coins for s in setups(p))


def run(target_pct: float, stop_pct: float):
    busy, nets = 0, []
    for ets, p, entry in all_setups:
        if ets < busy:
            continue
        target, stop = entry * (1 + target_pct / 100), entry * (1 - stop_pct / 100)
        rows = con.execute("select ts,high,low,close from ohlcv1m where pair=? "
                           "and ts>? order by ts limit 200", (p, ets)).fetchall()
        px = None
        for t2, h2, l2, c2 in rows:
            if l2 <= stop:
                px = stop
                break
            if h2 >= target:
                px = target
                break
            if t2 - ets >= CLOCK * 60:
                px = c2
                break
        if px is None:
            continue
        busy = t2
        nets.append((px / entry - 1) * SIZE - SIZE * coins[p])
    n = len(nets)
    if not n:
        return None
    wins = sum(1 for x in nets if x > 0)
    return {"n": n, "mean": sum(nets) / n, "win": wins / n,
            "total": sum(nets)}


print(f"coins {len(coins)}  setups {len(all_setups)}")
r = run(1.5, 0.3)
print(f"\nCURRENT RULE (1.5% target, 0.3% stop):")
print(f"  trades {r['n']}  mean ${r['mean']:+.2f}  win rate {r['win']*100:.1f}%  "
      f"total ${r['total']:+,.2f}")

cost = sum(coins[p] for p in coins) / len(coins) * SIZE
p = r["win"]
need = ((1 - p) * 0.3 * SIZE + cost) / (p * SIZE) * 100 if p else float("inf")
print(f"\n  average spread cost ${cost:.2f} a trade")
print(f"  at a win rate of {p*100:.1f}% and a 0.3% stop, the target would need to be "
      f"{need:.2f}% for the mean to reach zero")

print("\nGRID (mean $ per trade; blank = no trades):")
stops = [0.3, 0.5, 0.75, 1.0, 1.5, 2.0]
targets = [1.0, 1.5, 2.0, 3.0, 4.0, 5.0]
print("        " + "".join(f"{t:>8.1f}%" for t in targets))
best = None
for s in stops:
    row = []
    for t in targets:
        g = run(t, s)
        if g is None:
            row.append("     —  ")
            continue
        row.append(f"{g['mean']:+8.2f}")
        if best is None or g["mean"] > best[0]:
            best = (g["mean"], t, s, g["win"], g["n"])
    print(f"stop {s:>4.2f}%" + "".join(row))
if best:
    print(f"\nbest on the grid: ${best[0]:+.2f} a trade at a {best[1]}% target, "
          f"{best[2]}% stop, win rate {best[3]*100:.1f}%, {best[4]} trades")
