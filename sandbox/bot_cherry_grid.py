"""Fast signal-level exit grid for the live bot cherry-picker on unseen back tape."""
from __future__ import annotations

import numpy as np

import bot_cherry_sim as s

ROOT = s.ROOT
tape = s.Tape(ROOT / "race_bars_back.npz")
T_END = 224 * 1440
HALF = 112 * 1440
events = [e for e in s.build_events(tape, 0.025, "completed") if e["t"] < T_END]
N = len(events)
MAXH = 720
print("events", N, flush=True)

# Precompute future returns for each event (entry at close[t]).
R_close = np.full((N, MAXH), np.nan, dtype=np.float32)
R_high = np.full((N, MAXH), np.nan, dtype=np.float32)
R_low = np.full((N, MAXH), np.nan, dtype=np.float32)
R_open = np.full((N, MAXH), np.nan, dtype=np.float32)
spreads = np.array([tape.spread[e["coin"]] for e in events], dtype=np.float64)
times = np.array([e["t"] for e in events], dtype=np.int64)
for i, e in enumerate(events):
    c, t = e["coin"], e["t"]
    px = tape.C[c][t]
    R_close[i] = (tape.C[c][t + 1:t + 1 + MAXH] / px - 1.0).astype(np.float32)
    R_high[i] = (tape.H[c][t + 1:t + 1 + MAXH] / px - 1.0).astype(np.float32)
    R_low[i] = (tape.L[c][t + 1:t + 1 + MAXH] / px - 1.0).astype(np.float32)
    R_open[i] = (tape.O[c][t + 1:t + 1 + MAXH] / px - 1.0).astype(np.float32)

mask1 = times < HALF
mask2 = ~mask1


def eval_exit(stop, goal, hold, mode="close", fee_side=0.008):
    h = int(hold)
    if mode == "close":
        R = R_close[:, :h]
        hit_s = R <= -stop
        hit_g = R >= goal
        si = np.argmax(hit_s, axis=1)
        gi = np.argmax(hit_g, axis=1)
        has_s = hit_s.any(axis=1)
        has_g = hit_g.any(axis=1)
        # stop wins ties (checked first)
        use_s = has_s & (~has_g | (si <= gi))
        use_g = has_g & ~use_s
        idx = np.where(use_s, si, np.where(use_g, gi, h - 1))
        gross = R[np.arange(N), idx].astype(np.float64)
        reason = np.where(use_s, "stop", np.where(use_g, "goal", "time"))
    else:
        H = R_high[:, :h]; L = R_low[:, :h]; O = R_open[:, :h]
        hit_s = L <= -stop
        hit_g = H >= goal
        si = np.argmax(hit_s, axis=1)
        gi = np.argmax(hit_g, axis=1)
        has_s = hit_s.any(axis=1)
        has_g = hit_g.any(axis=1)
        use_s = has_s & (~has_g | (si <= gi))
        use_g = has_g & ~use_s
        idx = np.where(use_s, si, np.where(use_g, gi, h - 1))
        rows = np.arange(N)
        fill_s = np.minimum(O[rows, si], -stop)
        fill_g = np.maximum(O[rows, gi], goal)
        gross = np.where(use_s, fill_s, np.where(use_g, fill_g,
                        R_close[rows, h - 1])).astype(np.float64)
        reason = np.where(use_s, "stop", np.where(use_g, "goal", "time"))
    net = ((1.0 + gross) * (1.0 - spreads) * (1.0 - fee_side)
           - (1.0 + fee_side)) * 100.0
    def agg(m):
        x = net[m]
        return (int(m.sum()), float(np.mean(x)), float(np.mean(gross[m] * 100)),
                float(100 * np.mean(x > 0)))
    return agg(mask1), agg(mask2), net, gross, reason


rows = []
for stop in (0.0125, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
    for goal in (0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05, 0.06, 0.08):
        for hold in (60, 120, 180, 240, 360, 720):
            a, b, net, gross, reason = eval_exit(stop, goal, hold, "close")
            rows.append(dict(stop=stop, goal=goal, hold=hold,
                             n1=a[0], net1=a[1], gross1=a[2], win1=a[3],
                             n2=b[0], net2=b[1], gross2=b[2], win2=b[3]))
rows.sort(key=lambda r: min(r["net1"], r["net2"]), reverse=True)
print("TOP 30 by min-half mean net (close mode, actual fee):")
for r in rows[:30]:
    print(f"stop={r['stop']*100:4.2f} goal={r['goal']*100:4.2f} hold={r['hold']:3d} "
          f"half1 net={r['net1']:+.3f}% win={r['win1']:4.1f}% gross={r['gross1']:+.3f}% | "
          f"half2 net={r['net2']:+.3f}% win={r['win2']:4.1f}% gross={r['gross2']:+.3f}%")

print("\nBaseline row:")
for r in rows:
    if r["stop"] == 0.0125 and r["goal"] == 0.015 and r["hold"] == 180:
        print(r)

print("\nPositive mean net both halves:",
      sum(1 for r in rows if r["net1"] > 0 and r["net2"] > 0))

# HL mode top 15
rows_hl = []
for stop in (0.0125, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
    for goal in (0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05, 0.06, 0.08):
        for hold in (60, 120, 180, 240, 360, 720):
            a, b, net, gross, reason = eval_exit(stop, goal, hold, "hl")
            rows_hl.append((min(a[1], b[1]), stop, goal, hold, a[1], b[1], a[2], b[2]))
rows_hl.sort(reverse=True)
print("\nTOP 15 HL mode by min-half mean net (actual fee):")
for x in rows_hl[:15]:
    print(f"stop={x[1]*100:4.2f} goal={x[2]*100:4.2f} hold={x[3]:3d} "
          f"half1 net={x[4]:+.3f}% gross={x[6]:+.3f}% | half2 net={x[5]:+.3f}% gross={x[7]:+.3f}%")

# Zero fee top 15
rows_g = []
for stop in (0.0125, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
    for goal in (0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05, 0.06, 0.08):
        for hold in (60, 120, 180, 240, 360, 720):
            a, b, net, gross, reason = eval_exit(stop, goal, hold, "close", fee_side=0.0)
            rows_g.append((min(a[1], b[1]), stop, goal, hold, a[1], b[1], a[2], b[2]))
rows_g.sort(reverse=True)
print("\nTOP 15 by min-half mean net with ZERO fee (spread only):")
for x in rows_g[:15]:
    print(f"stop={x[1]*100:4.2f} goal={x[2]*100:4.2f} hold={x[3]:3d} "
          f"half1 net={x[4]:+.3f}% gross={x[6]:+.3f}% | half2 net={x[5]:+.3f}% gross={x[7]:+.3f}%")
