"""Search simple subsets for positive net after actual fees on both unseen halves."""
from __future__ import annotations

import itertools
import numpy as np

import bot_cherry_sim as s

ROOT = s.ROOT
tape = s.Tape(ROOT / "race_bars_back.npz")
T_END = 224 * 1440
HALF = 112 * 1440
FEE = 0.008
COINS = s.COINS
ev = [e for e in s.build_events(tape, 0.025, "completed") if e["t"] < T_END]
rows = []
for e in ev:
    c, t = e["coin"], e["t"]
    out = s.outcome(tape, c, t, 0.0125, 0.015, 180, "close")
    if out is None:
        continue
    net = s.net_factor(out["gross"], tape.spread[c], FEE) * 100
    C = tape.C[c]
    r5 = (C[t] / C[t - 5] - 1) * 100 if t >= 5 else np.nan
    v = tape.V[c]
    vr = float(v[t] / (np.mean(v[t - 20:t]) + 1e-9)) if t >= 20 else np.nan
    rows.append(dict(coin=c, t=t, half=1 if t < HALF else 2,
                     hour=(t % 1440) // 60, move=e["move"] * 100,
                     n_cand=e["n_cand"], r5=r5, vr=vr,
                     spread=tape.spread[c] * 100, net=net,
                     gross=out["gross"] * 100))
print("rows", len(rows))


def stats(sel):
    a = [r for r in sel if r["half"] == 1]
    b = [r for r in sel if r["half"] == 2]
    if len(a) < 20 or len(b) < 20:
        return None
    return (len(a), np.mean([r["net"] for r in a]), np.mean([r["gross"] for r in a]),
            len(b), np.mean([r["net"] for r in b]), np.mean([r["gross"] for r in b]))


def scan(name, keyfn, min_n=20):
    groups = {}
    for r in rows:
        k = keyfn(r)
        if k is None:
            continue
        groups.setdefault(k, []).append(r)
    hits = []
    for k, sel in groups.items():
        st = stats(sel)
        if st and st[1] > 0 and st[4] > 0:
            hits.append((min(st[1], st[4]), k, st))
    hits.sort(reverse=True)
    print(f"\n== {name}: {len(groups)} groups, positive-net both halves: {len(hits)} ==")
    for x in hits[:20]:
        k, st = x[1], x[2]
        print(f"{str(k):<28s} H1 n={st[0]:4d} net={st[1]:+.3f}% gross={st[2]:+.3f}% | H2 n={st[3]:4d} net={st[4]:+.3f}% gross={st[5]:+.3f}%")
    # also show top by min gross (even if net negative)
    gh = []
    for k, sel in groups.items():
        st = stats(sel)
        if st:
            gh.append((min(st[2], st[5]), k, st))
    gh.sort(reverse=True)
    print(f"-- top 10 by min-half GROSS ({name}) --")
    for x in gh[:10]:
        k, st = x[1], x[2]
        print(f"{str(k):<28s} H1 n={st[0]:4d} net={st[1]:+.3f}% gross={st[2]:+.3f}% | H2 n={st[3]:4d} net={st[4]:+.3f}% gross={st[5]:+.3f}%")


scan("coin x hour", lambda r: (r["coin"], r["hour"]))
scan("coin x move bucket", lambda r: (r["coin"], int(r["move"] // 1)))
scan("coin x r5 bucket", lambda r: (r["coin"], None if np.isnan(r["r5"]) else int(np.floor(r["r5"]))))
scan("coin x volratio bucket", lambda r: (r["coin"], None if np.isnan(r["vr"]) else min(int(r["vr"]), 4)))
scan("hour x move bucket", lambda r: (r["hour"], int(r["move"] // 1)))
scan("hour x r5 bucket", lambda r: (r["hour"], None if np.isnan(r["r5"]) else int(np.floor(r["r5"]))))
scan("coin x n_cand", lambda r: (r["coin"], min(r["n_cand"], 3)))
scan("coin x spread bucket", lambda r: (r["coin"], round(r["spread"], 2)))

# Check top gross combos: coin x hour x move>=3 etc.
print("\n== coin x hour with move>=3% ==")
scan("coin x hour (move>=3)", lambda r: (r["coin"], r["hour"]) if r["move"] >= 3 else None)
print("\n== coin x hour with move>=4% ==")
scan("coin x hour (move>=4)", lambda r: (r["coin"], r["hour"]) if r["move"] >= 4 else None)
print("\n== coin x hour with r5>=1% ==")
scan("coin x hour (r5>=1)", lambda r: (r["coin"], r["hour"]) if r["r5"] >= 1 else None)
print("\n== coin x hour with vr>=2 ==")
scan("coin x hour (vr>=2)", lambda r: (r["coin"], r["hour"]) if r["vr"] >= 2 else None)
