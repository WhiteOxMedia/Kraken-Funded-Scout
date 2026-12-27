"""Round 6 - the shape of the trade: can any goal/stop/trail shape pay?

Every push on the 13-coin print tape (the ladder's push rule: 5-minute
rolling-high break signal, push entry at signal * (1 + 0.25/1000 + 0.0007)
within 60 min, one slot per coin at a time). Prints only, Funded cost
0.08% round trip ($0.80 per $1,000), no slip cushion. Exits fill at the
print that goes through the level.

  1  delivered win-rate matrix: goal 1..5% vs stop 1..5%, time stop 24h
     (also repeated at 72h and 168h) against the break-even win rate
  2  inverted shapes: 4/2, 6/2, 6/3, 8/3, 10/4, 12/5 at 24/72/168h
  3  trail without a goal: stop 2%, trail 0.5/1.0/1.5/2.0% from the high,
     time stop 24/72/168h; top-10% share of the net
  4  trades needed to reach +12% at 1% risk sizing (size = 1% / stop)

Writes shape_results.json. Reads prints.db only.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import harmony as hy
import round2 as r2

OUT = Path(__file__).resolve().parent
STAKE = hy.STAKE
FEE_USD = hy.FEE * STAKE            # $0.80 round trip, Funded, no slip
T0, T1, MID = hy.START, hy.END, hy.MID
TS = (24, 72, 168)
GOALS = (1, 2, 3, 4, 5)
STOPS = (1, 2, 3, 4, 5)
INVERTED = ((4, 2), (6, 2), (6, 3), (8, 3), (10, 4), (12, 5))
TRAILS = (0.5, 1.0, 1.5, 2.0)
TARGET_USD = 0.12 * STAKE           # +$120 to pass the challenge


def load_entries(Ts=TS, db=None, t0=T0, t1=T1):
    """Ladder push entries for each slot length T, built coin by coin."""
    out = {T: [] for T in Ts}
    for p in hy.PAIRS:
        ts, px = hy.load_arrays(p, t0, t1, db=db)
        if len(ts) < 10:
            continue
        sigs = hy.rolling_high_idx(ts, px, 300)
        for T in Ts:
            for e in hy.ladder_entries(ts, px, sigs, T, t0, t1):
                out[T].append(dict(pair=p, ts0=e["ts0"], r=e["r"]))
        del ts, px, sigs
    for T in Ts:
        out[T].sort(key=lambda e: e["ts0"])
    return out


def net_of(r, i):
    return float(r[i]) * STAKE - FEE_USD


def eval_goal(entries, goal, stop):
    """Goal/stop shape: first print at/above goal or at/below -stop, time exit."""
    g = goal / 100.0
    s = stop / 100.0
    nets = []
    tss = []
    kinds = []
    for e in entries:
        r = e["r"]
        if len(r) == 0:
            continue
        hit = (r >= g) | (r <= -s)
        if hit.any():
            i = int(np.argmax(hit))
            rx = float(r[i])
            kind = "goal" if r[i] >= g else "stop"
        else:
            rx = float(r[-1])
            kind = "time"
        nets.append(rx * STAKE - FEE_USD)
        tss.append(e["ts0"])
        kinds.append(kind)
    return np.asarray(nets), np.asarray(tss), kinds


def eval_trail(entries, stop, trail):
    """Stop at -stop; trailing stop at trail below the running high (ratchet,
    never lower than the -stop); no goal; time exit at the end of the slot.

    The running high starts at the entry price (high return 0), so the trail
    stop starts at -trail; for trail < stop the trail is the binding stop
    from the first print; for trail == stop the two start equal.
    """
    nets = []
    tss = []
    kinds = []
    for e in entries:
        r = e["r"]
        if len(r) == 0:
            continue
        prev_hi = np.maximum.accumulate(
            np.concatenate(([0.0], r[:-1])))
        trail_lvl = (1.0 + prev_hi) * (1.0 - trail) - 1.0
        lvl = np.maximum(-stop, trail_lvl)
        hit = np.nonzero(r <= lvl)[0]
        if len(hit):
            i = int(hit[0])
            rx = float(r[i])
            kind = "trail"
        else:
            rx = float(r[-1])
            kind = "time"
        nets.append(rx * STAKE - FEE_USD)
        tss.append(e["ts0"])
        kinds.append(kind)
    return np.asarray(nets), np.asarray(tss), kinds


def breakeven(goal, stop, fee=hy.FEE):
    win = goal / 100.0 - fee
    loss = stop / 100.0 + fee
    return 100.0 * loss / (win + loss)


def summary(nets, tss, stop_pct):
    if len(nets) == 0:
        return None
    h1 = nets[tss < MID]
    h2 = nets[tss >= MID]
    f = min(1.0, 0.01 / (stop_pct / 100.0))     # 1% risk sizing share
    m = float(nets.mean())
    size = STAKE * f
    trades_to_pass = (math.ceil(TARGET_USD / (m * f)) if m > 0 else None)
    n = len(nets)
    srt = np.sort(nets)[::-1]
    k = max(1, int(round(0.10 * n)))
    total = float(nets.sum())
    top_sum = float(srt[:k].sum())
    return dict(
        n=n, win=round(100.0 * float((nets > 0).mean()), 1),
        mean=round(m, 2), med=round(float(np.median(nets)), 2),
        total=round(total, 2),
        h1_n=int(len(h1)), h1_mean=round(float(h1.mean()), 2) if len(h1) else None,
        h2_n=int(len(h2)), h2_mean=round(float(h2.mean()), 2) if len(h2) else None,
        worst=round(float(nets.min()), 2), best=round(float(nets.max()), 2),
        risk_frac=round(f, 3),
        mean_1pct=round(m * f, 2),
        trades_to_pass=trades_to_pass,
        top10_n=k, top10_share=round(100.0 * top_sum / total, 1) if total != 0 else None,
        top10_sum=round(top_sum, 2),
    )


def main():
    t0 = time.time()
    ent = load_entries()
    print("entries built in %.0fs: " % (time.time() - t0)
          + "  ".join(f"T={T}h {len(ent[T])}" for T in TS), flush=True)
    res = {"entries": {str(T): len(ent[T]) for T in TS}, "time_stop": {}}

    # 1  delivered win-rate matrix at each time stop
    for T in TS:
        mat = {}
        clear_mark = 0
        clear_mean = 0
        for g in GOALS:
            for s in STOPS:
                nets, tss, kinds = eval_goal(ent[T], g, s)
                st = summary(nets, tss, s)
                st["be"] = round(breakeven(g, s), 1)
                st["above_be"] = bool(st["win"] > st["be"])
                st["mean_pos"] = bool(st["mean"] > 0)
                if st["above_be"]:
                    clear_mark += 1
                if st["mean_pos"]:
                    clear_mean += 1
                mat[f"{g}/{s}"] = st
        res["time_stop"][str(T)] = dict(
            n_above_be=clear_mark, n_mean_pos=clear_mean,
            best3=sorted(mat.items(), key=lambda kv: -kv[1]["mean"])[:3],
            mat=mat)
        print(f"\n=== 1. delivered matrix, T={T}h: {len(ent[T])} pushes ===")
        print(f"  pairs above break-even win rate: {clear_mark} of 25; "
              f"pairs with mean > 0: {clear_mean} of 25")
        print("  win% / mean$ / n / BE% (goal rows, stop cols 1..5%)")
        for g in GOALS:
            row = []
            for s in STOPS:
                x = mat[f"{g}/{s}"]
                mark = "*" if x["above_be"] else " "
                row.append(f"{x['win']:5.1f}/{x['mean']:+6.2f}"
                           f"(BE{x['be']:.0f}){mark}")
            print(f"   goal {g}%: " + " | ".join(row))
        print("  best 3 by mean:")
        for k, x in res["time_stop"][str(T)]["best3"]:
            print(f"    goal/stop {k}%: n {x['n']} win {x['win']}% BE {x['be']}% "
                  f"mean {x['mean']:+.2f} med {x['med']:+.2f} "
                  f"h1 {x['h1_mean']:+.2f} ({x['h1_n']}) "
                  f"h2 {x['h2_mean']:+.2f} ({x['h2_n']}) "
                  f"worst {x['worst']:+.2f} trades_to_pass {x['trades_to_pass']}")
        print("  full table (win% BE% mean$ med$ n h1 h2 worst trades_to_pass):")
        for g in GOALS:
            for s in STOPS:
                x = mat[f"{g}/{s}"]
                print(f"    {g}/{s}%: win {x['win']:5.1f} BE {x['be']:5.1f} "
                      f"mean {x['mean']:+6.2f} med {x['med']:+6.2f} n {x['n']:>4} "
                      f"h1 {x['h1_mean']:+6.2f} ({x['h1_n']}) "
                      f"h2 {x['h2_mean']:+6.2f} ({x['h2_n']}) "
                      f"worst {x['worst']:+7.2f} pass {x['trades_to_pass']}")
        if T == 24:
            res["matrix24"] = mat

    # 2  inverted shapes
    print("\n=== 2. inverted shapes (goal >= 2x stop) ===")
    inv = {}
    for T in TS:
        for g, s in INVERTED:
            nets, tss, kinds = eval_goal(ent[T], g, s)
            st = summary(nets, tss, s)
            st["be"] = round(breakeven(g, s), 1)
            st["above_be"] = bool(st["win"] > st["be"])
            inv[f"T{T}_{g}/{s}"] = st
            print(f"  T={T:>3}h goal {g}% stop {s}%: n {st['n']:>4} "
                  f"win {st['win']:5.1f}% BE {st['be']:5.1f}% "
                  f"mean {st['mean']:+6.2f} med {st['med']:+6.2f} "
                  f"h1 {st['h1_mean']:+6.2f} ({st['h1_n']}) "
                  f"h2 {st['h2_mean']:+6.2f} ({st['h2_n']}) "
                  f"worst {st['worst']:+7.2f} best {st['best']:+7.2f} "
                  f"top10% {st['top10_share']}% pass {st['trades_to_pass']}")
    res["inverted"] = inv

    # 3  trail without a goal
    print("\n=== 3. trail without a goal (stop 2%) ===")
    trail_out = {}
    for T in TS:
        for w in TRAILS:
            nets, tss, kinds = eval_trail(ent[T], 0.02, w / 100.0)
            st = summary(nets, tss, 2)
            st["trail_pct"] = w
            kc = {}
            for kd in kinds:
                kc[kd] = kc.get(kd, 0) + 1
            st["causes"] = kc
            trail_out[f"T{T}_w{w}"] = st
            print(f"  T={T:>3}h trail {w:.1f}%: n {st['n']:>4} win {st['win']:5.1f}% "
                  f"mean {st['mean']:+6.2f} med {st['med']:+6.2f} "
                  f"h1 {st['h1_mean']:+6.2f} ({st['h1_n']}) "
                  f"h2 {st['h2_mean']:+6.2f} ({st['h2_n']}) "
                  f"worst {st['worst']:+7.2f} best {st['best']:+7.2f} "
                  f"top10% share {st['top10_share']}% (sum {st['top10_sum']:+.0f} "
                  f"of {st['total']:+.0f}) causes {kc} pass {st['trades_to_pass']}")
    res["trail"] = trail_out

    (OUT / "shape_results.json").write_text(json.dumps(res, indent=1))
    print("\nwrote shape_results.json")


if __name__ == "__main__":
    main()
