"""The null for the best round-2 row: is the +$1.16 mean from the entry, or
from holding any coin for a week in a rising tape?

Benchmark A: same 168h slots, same ladder exit (goal +$2, trail 0.3%, cap 4%),
entry at the first print of the slot (no signal, no push).
Benchmark B: same slots, bought at the push of a random 5-minute bar
(second bar of each hour) instead of a 5-minute high break.
"""
from __future__ import annotations

import bisect

import numpy as np

import round2 as r2


def main():
    t0, t1 = r2.unix(r2.T0), r2.unix(r2.T1)
    coins = [r2.load_coin(p, t0, t1) for p in r2.PAIRS]
    goal, width, cap, T = 2.0, 0.003, 0.04, 168
    nets, drift = [], []
    for c in coins:
        stamps, px = c["stamps"], c["px"]
        s = max(t0, stamps[0])
        while s + T * 3600 <= t1:
            j = bisect.bisect_left(stamps, s)
            if j >= len(stamps) - 2:
                break
            k = int(np.searchsorted(stamps, stamps[j] + T * 3600, side="right"))
            if k <= j + 2:
                s += T * 3600
                continue
            p = px[j]
            e = dict(ts=np.asarray(stamps[j + 1:k], float),
                     r=np.asarray(px[j + 1:k], float) / p - 1.0)
            e["high"] = np.maximum.accumulate(e["r"])
            rx, _ = r2.exit_ladder(e, goal, width, cap)
            nets.append(rx * r2.STAKE - r2.FEE_USD)
            drift.append(e["r"][-1] * r2.STAKE)
            s += T * 3600
    nets = np.asarray(nets)
    drift = np.asarray(drift)
    print(f"Benchmark A (no signal, buy the slot): {len(nets)} trades, "
          f"mean {nets.mean():+.2f}, win {100*(nets>0).mean():.1f}%, "
          f"worst {nets.min():+.2f}, total {nets.sum():+.0f}")
    print(f"  buy and hold 168h, no exit rule: mean {drift.mean():+.2f} "
          f"per trade, share up {100*(drift>0).mean():.1f}%")


if __name__ == "__main__":
    main()
