"""diag_wick1m.py — rule F on REAL 1-minute bars (Dec 11).

Anthony's rule: a thrust up 0.5% inside one 1-minute bar, buy the pullback
into that wick, exit at the top of the wick or at +$1.00 net, whichever comes
first. Hard stop $10, time stop 10 minutes.

This runs on the 1-minute series itself (every thrust is an opportunity), not
on the stored 1-hour trades. Size $90 (9% of the $1,000 start), cost 0.08%
round trip. No add, no margin: one position at a time per pair.
"""
import sqlite3
from statistics import mean, median

import contest_account as ca

SIZE = 90.0
COST_FRAC = 0.0008
THRUST = 0.005
STOP_USD = 10.0
TAKE_USD = 1.00
TIME_STOP = 10          # minutes

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
pairs = [r[0] for r in con.execute("select distinct pair from ohlcv1m")]
nets, reasons = [], {"wick_top": 0, "take_$1": 0, "stop": 0, "time": 0}
skipped_no_pullback = 0
for p in pairs:
    rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                       "where pair=? order by ts", (p,)).fetchall()
    i, n = 0, len(rows)
    while i < n - 2:
        o, h, l, c = rows[i][1], rows[i][2], rows[i][3], rows[i][4]
        if o <= 0 or (c - o) / o < THRUST:
            i += 1
            continue
        wick_top = h
        midpoint = (h + l) / 2.0
        entry = None
        # the pullback: the next two minutes must trade down to the midpoint
        for j in (i + 1, i + 2):
            if j < n and rows[j][3] <= midpoint:
                entry, k = midpoint, j
                break
        if entry is None:
            skipped_no_pullback += 1
            i += 1
            continue
        stop = entry - (STOP_USD + SIZE * COST_FRAC) / SIZE
        take = entry + (TAKE_USD + SIZE * COST_FRAC) / SIZE
        exit_px, why = None, None
        for j in range(k + 1, min(k + 1 + TIME_STOP, n)):
            lo, hi, cl = rows[j][3], rows[j][2], rows[j][4]
            if lo <= stop:
                exit_px, why = stop, "stop"
                break
            if hi >= min(take, wick_top):
                exit_px = min(take, wick_top)
                why = "take_$1" if take <= wick_top else "wick_top"
                break
            if j - k >= TIME_STOP:
                exit_px, why = cl, "time"
                break
        if exit_px is None:
            j = min(k + TIME_STOP, n - 1)
            exit_px, why = rows[j][4], "time"
        net = (exit_px / entry - 1.0) * SIZE - SIZE * COST_FRAC
        net = max(net, -STOP_USD)
        nets.append(net)
        reasons[why] += 1
        i = j + 1

n = len(nets)
if not n:
    print("F: no thrust-and-pullback setup in the stored 1-minute window")
else:
    s = sorted(nets)
    total = sum(nets)
    print(f"F on 1-minute bars: closes={n} win={100*sum(1 for x in nets if x>0)/n:.1f}% "
          f"mean=${mean(nets):.2f} median=${median(s):.2f} total=${total:.2f} "
          f"worst=${s[0]:.2f} top5_share={100*sum(s[-5:])/total if total else 0:.1f}%")
    print("exits:", reasons, "thrusts skipped (no pullback):", skipped_no_pullback)
    print(f"bars: {sum(1 for _ in con.execute('select 1 from ohlcv1m'))} over {len(pairs)} pairs")
