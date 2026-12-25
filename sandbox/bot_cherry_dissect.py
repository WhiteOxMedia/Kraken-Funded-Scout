"""Dissect baseline live bot cherry-picker signals on the unseen back tape."""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

import bot_cherry_sim as s

ROOT = s.ROOT
tape = s.Tape(ROOT / "race_bars_back.npz")
T = tape.T
UNSEEN = 224
T_END = UNSEEN * 1440
COINS = s.COINS

# All baseline signal minutes in unseen window
events = [e for e in s.build_events(tape, 0.025, "completed") if e["t"] < T_END]
print("baseline events unseen", len(events))

# Precompute outcomes and features
rows = []
for e in events:
    c, t = e["coin"], e["t"]
    out = s.outcome(tape, c, t, 0.0125, 0.015, 180, "close")
    if out is None:
        continue
    gross = out["gross"]
    spread = tape.spread[c]
    fee_side = 0.008
    net = s.net_factor(gross, spread, fee_side) * 100.0  # pct of spend
    # MFE/MAE over hold window
    C = tape.C[c]; H = tape.H[c]; L = tape.L[c]
    t1 = min(t + 181, T)
    px = C[t]
    hi = float(np.max(H[t + 1:t1])) / px - 1.0 if t1 > t + 1 else 0.0
    lo = float(np.min(L[t + 1:t1])) / px - 1.0 if t1 > t + 1 else 0.0
    # recent 5m and prior 19m move
    r5 = (C[t] / C[t - 5] - 1.0) * 100.0 if t >= 5 else np.nan
    r19 = (C[t - 5] / C[t - 24] - 1.0) * 100.0 if t >= 24 else np.nan
    # volume ratio: current volume / average last 20m
    v = tape.V[c]
    vr = float(v[t] / (np.mean(v[t - 20:t]) + 1e-9)) if t >= 20 else np.nan
    rows.append(dict(
        coin=c, t=t, hour=(t % 1440) // 60, move=e["move"] * 100.0,
        n_cand=e["n_cand"], r5=r5, r19=r19, vol_ratio=vr,
        reason=out["reason"], hold=out["hold"], gross=gross * 100.0,
        net_pct=net, net_pnl=net / 100.0 * 100.0, spread=spread * 100.0,
        mfe=hi * 100.0, mae=lo * 100.0,
    ))

print("total signals", len(rows))
print("\n== PER COIN (all signals, fixed $100 notional, actual fee 0.8%/side + spread) ==")
print(f"{'coin':7s} {'n':>5s} {'avg_move':>8s} {'win%':>6s} {'mean_net':>8s} {'med_net':>8s} "
      f"{'stop%':>6s} {'goal%':>6s} {'time%':>6s} {'avg_hold':>8s} {'spread%':>7s}")
for c in COINS:
    cr = [r for r in rows if r["coin"] == c]
    if not cr:
        print(f"{c:7s} {0:5d}  never reaches +2.5% with BTC gate up")
        continue
    n = len(cr)
    win = sum(1 for r in cr if r["net_pct"] > 0) / n * 100
    reasons = Counter(r["reason"] for r in cr)
    print(f"{c:7s} {n:5d} {np.mean([r['move'] for r in cr]):8.2f} {win:6.1f} "
          f"{np.mean([r['net_pct'] for r in cr]):8.3f} {statistics.median([r['net_pct'] for r in cr]):8.3f} "
          f"{reasons['stop']/n*100:6.1f} {reasons['goal']/n*100:6.1f} {reasons['time']/n*100:6.1f} "
          f"{np.mean([r['hold'] for r in cr]):8.1f} {np.mean([r['spread'] for r in cr]):7.3f}")

print("\n== ALL SIGNALS: EXIT REASONS AND NET ==")
reasons = Counter(r["reason"] for r in rows)
for reason, n in reasons.items():
    rr = [r for r in rows if r["reason"] == reason]
    print(f"{reason:5s} n={n:5d} ({n/len(rows)*100:5.1f}%) "
          f"avg_gross={np.mean([r['gross'] for r in rr]):+.3f}% "
          f"avg_net={np.mean([r['net_pct'] for r in rr]):+.3f}% "
          f"net_win%={100*sum(1 for r in rr if r['net_pct']>0)/len(rr):5.1f} "
          f"avg_hold={np.mean([r['hold'] for r in rr]):.1f}m")
print("mean net all", np.mean([r["net_pct"] for r in rows]),
      "median net all", statistics.median([r["net_pct"] for r in rows]))

print("\n== BY MOVE SIZE AT ENTRY ==")
bins = [(2.5, 3.0), (3.0, 4.0), (4.0, 5.0), (5.0, 7.0), (7.0, 100.0)]
for lo, hi in bins:
    rr = [r for r in rows if lo <= r["move"] < hi]
    if not rr:
        continue
    print(f"move {lo:4.1f}-{hi:5.1f}% n={len(rr):5d} win%={100*sum(1 for r in rr if r['net_pct']>0)/len(rr):5.1f} "
          f"mean_net={np.mean([r['net_pct'] for r in rr]):+.3f}% "
          f"goal%={100*sum(1 for r in rr if r['reason']=='goal')/len(rr):5.1f} "
          f"avg_mfe={np.mean([r['mfe'] for r in rr]):.2f}%")

print("\n== BY HOUR OF DAY (UTC) ==")
for h in range(24):
    rr = [r for r in rows if r["hour"] == h]
    if not rr:
        continue
    print(f"h={h:02d} n={len(rr):4d} win%={100*sum(1 for r in rr if r['net_pct']>0)/len(rr):5.1f} "
          f"mean_net={np.mean([r['net_pct'] for r in rr]):+.3f}%")

print("\n== BY RECENT 5m SPEED (r5) ==")
for lo, hi in [(-100, 0), (0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 100)]:
    rr = [r for r in rows if lo <= r["r5"] < hi]
    if not rr:
        continue
    print(f"r5 {lo:6.1f}..{hi:5.1f}% n={len(rr):5d} win%={100*sum(1 for r in rr if r['net_pct']>0)/len(rr):5.1f} "
          f"mean_net={np.mean([r['net_pct'] for r in rr]):+.3f}%")

print("\n== BY VOLUME RATIO (current 1m volume / 20m mean) ==")
for lo, hi in [(0, 1), (1, 2), (2, 4), (4, 8), (8, 1e9)]:
    rr = [r for r in rows if lo <= r["vol_ratio"] < hi]
    if not rr:
        continue
    print(f"volratio {lo:4.1f}..{hi:6.1f} n={len(rr):5d} win%={100*sum(1 for r in rr if r['net_pct']>0)/len(rr):5.1f} "
          f"mean_net={np.mean([r['net_pct'] for r in rr]):+.3f}%")

print("\n== MFE / MAE ==")
print("MFE median", statistics.median([r["mfe"] for r in rows]),
      "mean", np.mean([r["mfe"] for r in rows]),
      "P(MFE>=1.5%)", np.mean([r["mfe"] >= 1.5 for r in rows]),
      "P(MFE>=3%)", np.mean([r["mfe"] >= 3.0 for r in rows]))
print("MAE median", statistics.median([r["mae"] for r in rows]),
      "mean", np.mean([r["mae"] for r in rows]),
      "P(MAE<=-1.25%)", np.mean([r["mae"] <= -1.25 for r in rows]))

# Portfolio-level picks using fixed $100 notional, one position at a time, actual fee
print("\n== PORTFOLIO PICKS (one position, fixed $100 notional, actual fee) ==")
# simulate continuous over unseen with fixed ticket 100, but bypass min cash by high start
# use start_bal 1e9 fixed ticket 100? trade_pct all cash would huge; use ticket_mode fixed.
events_t = [e["t"] for e in events]
res = s.simulate_run(tape, events, 0, T_END, start_bal=100000.0,
                     fee_side=0.008, exit_mode="close", ticket_mode="fixed",
                     fixed_ticket=100.0, event_times=events_t, outcome_cache={})
tr = res["trades"]
print("portfolio picks", len(tr), "net_win%", 100 * sum(1 for x in tr if x["net_pnl"] > 0) / len(tr),
      "total_net", sum(x["net_pnl"] for x in tr))
pc = Counter(x["coin"] for x in tr)
for c in COINS:
    cr = [x for x in tr if x["coin"] == c]
    if not cr:
        print(f"{c:7s} picked=0")
        continue
    print(f"{c:7s} picked={len(cr):4d} ({len(cr)/len(tr)*100:5.1f}%) "
          f"win%={100*sum(1 for x in cr if x['net_pnl']>0)/len(cr):5.1f} "
          f"net=${sum(x['net_pnl'] for x in cr):+8.2f} "
          f"mean_net={np.mean([x['net_pnl']/100*100 for x in cr]):+.3f}%")

print("\n== EXIT MODE HL vs CLOSE / HOLD TIME ==")
for hold in (60, 120, 180, 240, 360, 720):
    for mode in ("close", "hl"):
        vals = []
        for e in events:
            out = s.outcome(tape, e["coin"], e["t"], 0.0125, 0.015, hold, mode)
            if out is None:
                continue
            vals.append(s.net_factor(out["gross"], tape.spread[e["coin"]], 0.008) * 100)
        print(f"hold={hold:4d} mode={mode:5s} n={len(vals):5d} win%={100*sum(1 for v in vals if v>0)/len(vals):5.1f} "
              f"mean_net={np.mean(vals):+.3f}%")
