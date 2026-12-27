"""Signal-level filter scan for the live bot cherry-picker (actual fee)."""
from __future__ import annotations

import numpy as np

import bot_cherry_sim as s

ROOT = s.ROOT
tape = s.Tape(ROOT / "race_bars_back.npz")
T_END = 224 * 1440
HALF = 112 * 1440
COINS = s.COINS
FEE = 0.008


def baseline_rows(threshold=0.025, gate_mode="completed", require_ok=False,
                  entry_mode="close"):
    ev = [e for e in s.build_events(tape, threshold, gate_mode,
                                    require_ok=require_ok) if e["t"] < T_END]
    rows = []
    for e in ev:
        c, t = e["coin"], e["t"]
        if entry_mode == "next_open":
            if t + 1 >= tape.T:
                continue
            px = tape.O[c][t + 1]
            out = s.outcome(tape, c, t + 1, 0.0125, 0.015, 180, "close",
                            entry_price=px)
        else:
            out = s.outcome(tape, c, t, 0.0125, 0.015, 180, "close")
        if out is None:
            continue
        net = s.net_factor(out["gross"], tape.spread[c], FEE) * 100
        C = tape.C[c]
        r5 = (C[t] / C[t - 5] - 1) * 100 if t >= 5 else np.nan
        r19 = (C[t - 5] / C[t - 24] - 1) * 100 if t >= 24 else np.nan
        v = tape.V[c]
        vr = float(v[t] / (np.mean(v[t - 20:t]) + 1e-9)) if t >= 20 else np.nan
        rows.append(dict(coin=c, t=t, half=1 if t < HALF else 2,
                         hour=(t % 1440) // 60, move=e["move"] * 100,
                         n_cand=e["n_cand"], r5=r5, r19=r19, vr=vr,
                         spread=tape.spread[c] * 100, net=net,
                         gross=out["gross"] * 100, reason=out["reason"],
                         ok=bool(tape.OK[c][t] and tape.OK[c][t - 24])))
    return rows


def show(label, rows, min_n=20):
    if len(rows) < min_n:
        return
    a = [r for r in rows if r["half"] == 1]
    b = [r for r in rows if r["half"] == 2]
    def m(x):
        return (len(x), np.mean([r["net"] for r in x]) if x else 0,
                np.mean([r["gross"] for r in x]) if x else 0,
                100 * sum(1 for r in x if r["net"] > 0) / len(x) if x else 0)
    ma, mb = m(a), m(b)
    print(f"{label:<38s} n={len(rows):5d} | H1 n={ma[0]:4d} net={ma[1]:+.3f}% gross={ma[2]:+.3f}% win={ma[3]:4.1f}% | "
          f"H2 n={mb[0]:4d} net={mb[1]:+.3f}% gross={mb[2]:+.3f}% win={mb[3]:4.1f}%")


rows = baseline_rows()
print("BASELINE events", len(rows))
show("ALL", rows)

print("\n-- threshold --")
for th in (0.020, 0.025, 0.030, 0.035, 0.040, 0.050, 0.060, 0.080):
    rr = baseline_rows(th)
    show(f"move >= {th*100:.1f}%", rr)

print("\n-- gate mode / OK / entry --")
for gm in ("completed", "in_progress"):
    show(f"gate={gm}", baseline_rows(gate_mode=gm))
show("require OK at t and t-24", baseline_rows(require_ok=True))
show("entry next open", baseline_rows(entry_mode="next_open"))
# gate off: build with gate_mode completed then ignore gate? use custom
ev_all = []
mv = tape.moves()
for i, c in enumerate(COINS):
    ts = np.flatnonzero(mv[i, 24:T_END] >= 0.025) + 24
    for t in ts:
        ev_all.append(dict(t=int(t), coin=c, move=float(mv[i, t]), n_cand=0))
# evaluate gate off
rows_off = []
for e in ev_all:
    c, t = e["coin"], e["t"]
    out = s.outcome(tape, c, t, 0.0125, 0.015, 180, "close")
    if out is None:
        continue
    net = s.net_factor(out["gross"], tape.spread[c], FEE) * 100
    rows_off.append(dict(coin=c, t=t, half=1 if t < HALF else 2, net=net,
                         gross=out["gross"] * 100, reason=out["reason"]))
show("gate OFF", rows_off)

print("\n-- coins --")
for c in COINS:
    show(c, [r for r in rows if r["coin"] == c], min_n=1)
show("exclude SOL", [r for r in rows if r["coin"] != "SOLUSD"])
show("exclude ZEC", [r for r in rows if r["coin"] != "ZECUSD"])
show("exclude NEAR", [r for r in rows if r["coin"] != "NEARUSD"])
show("exclude ZEC+NEAR+UNI+SOL", [r for r in rows if r["coin"] not in ("ZECUSD", "NEARUSD", "UNIUSD", "SOLUSD")])
show("only AVAX+ETH+SUI", [r for r in rows if r["coin"] in ("AVAXUSD", "ETHUSD", "SUIUSD")])
show("only AVAX+ETH+SUI+TAO+ZEC", [r for r in rows if r["coin"] in ("AVAXUSD", "ETHUSD", "SUIUSD", "TAOUSD", "ZECUSD")])

print("\n-- spread --")
med_sp = float(np.median([r["spread"] for r in rows]))
show(f"spread <= median ({med_sp:.3f}%)", [r for r in rows if r["spread"] <= med_sp])
show("spread <= 0.03%", [r for r in rows if r["spread"] <= 0.03])
show("spread > 0.03%", [r for r in rows if r["spread"] > 0.03])

print("\n-- candidate count / rank --")
for n in (1, 2, 3, 4):
    show(f"n_cand == {n}", [r for r in rows if r["n_cand"] == n])
show("n_cand >= 2", [r for r in rows if r["n_cand"] >= 2])
show("n_cand >= 3", [r for r in rows if r["n_cand"] >= 3])

print("\n-- recent 5m speed --")
for lo, hi in [(-100, 0), (0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 100)]:
    show(f"r5 {lo}..{hi}%", [r for r in rows if lo <= r["r5"] < hi])

print("\n-- volume ratio --")
for lo, hi in [(0, 1), (1, 2), (2, 4), (4, 8), (8, 1e9)]:
    show(f"volratio {lo}..{hi}", [r for r in rows if lo <= r["vr"] < hi])

print("\n-- hour groups --")
for h in range(24):
    show(f"hour {h:02d}", [r for r in rows if r["hour"] == h], min_n=10)
show("hours 01,07,15,18,20", [r for r in rows if r["hour"] in (1, 7, 15, 18, 20)])
show("hours 00,03,06,12,13,16,22", [r for r in rows if r["hour"] in (0, 3, 6, 12, 13, 16, 22)])

print("\n-- move size --")
for lo, hi in [(2.5, 3), (3, 4), (4, 5), (5, 7), (7, 100)]:
    show(f"move {lo}..{hi}%", [r for r in rows if lo <= r["move"] < hi])
